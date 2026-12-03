// dotnet-gate.cs - machine-wide gate for dotnet build and test commands.
//
// Several agents or terminals on one machine start builds and test runs at once and starve each other of CPU and
// memory. The gate caps how many run in parallel and delays a start until the machine has spare CPU and memory.
// A plain file-based C# app (SDK 10 or later), no NuGet packages.
//
// Usage:  dotnet run --file dotnet-gate.cs -- run [options] -- <command> [args...]
//         dotnet run --file dotnet-gate.cs -- status [options]
// Options (each takes a value): --build-slots 5  --test-slots 20  --build-cpu-max 30  --test-cpu-max 75
//   --min-free-mem-gib 2  --max-wait-minutes 120  --settle-seconds 5  --class build|test|none  --lock-dir <dir>
// Lock dir: --lock-dir, else env DOTNET_GATE_DIR, else /tmp/dotnet-gate (Windows: %TEMP%\dotnet-gate).
//
// A slot is an exclusive FileStream lock (flock on Unix, a sharing lock on Windows) that the OS releases when the
// process dies, so a killed gate never leaks a slot. With a slot held, the gate waits for CPU under the limit and
// memory over the minimum, then takes start.lock, re-checks, spawns the child and holds start.lock for the settle
// period so the next command sees the load this one causes.
// Classification: dotnet build|publish|pack|restore|msbuild|run|clean is build, dotnet test is test, else none (runs
// at once). Exit codes: the child's; 75 admission timed out; 64 usage; 70 cannot start; 130/143 signal.
// The gate does not edit the command: pass -nodeReuse:false -p:UseSharedCompilation=false to dotnet build yourself.

#:property AllowUnsafeBlocks=true
#:property PublishAot=false

using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;

try
{
	return await Gate.RunAsync(args);
}
catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
{
	Console.Error.WriteLine($"dotnet-gate: {ex.Message}");
	return 70;
}

/// <summary>Parses the command line, waits for admission and runs the wrapped command.</summary>
static class Gate
{
	const string USAGE = "usage: dotnet-gate run [options] -- <command> [args...] | status [options]\n"
		+ "options: --build-slots N --test-slots N --build-cpu-max PCT --test-cpu-max PCT --min-free-mem-gib G "
		+ "--max-wait-minutes M --settle-seconds S --class build|test|none --lock-dir DIR";
	const double GIB = 1024.0 * 1024.0 * 1024.0;
	static readonly Stopwatch s_clock = Stopwatch.StartNew();
	static long s_lastNote = -1;
	static string s_reason = "";

	public static async Task<int> RunAsync(string[] args)
	{
		Dictionary<string, double> n = new()
		{
			["build-slots"] = 5, ["test-slots"] = 20, ["build-cpu-max"] = 30, ["test-cpu-max"] = 75,
			["min-free-mem-gib"] = 2, ["max-wait-minutes"] = 120, ["settle-seconds"] = 5,
		};
		string? lockDir = Environment.GetEnvironmentVariable("DOTNET_GATE_DIR");
		string? classOverride = null;
		string[] command = [];
		string mode = args.Length > 0 ? args[0] : "";
		try
		{
			if (mode is "--help" or "-h")
			{
				Console.WriteLine(USAGE);
				return 0;
			}

			if (mode is not ("run" or "status"))
			{
				throw new ArgumentException("expected run, status or --help");
			}

			int sep = Array.IndexOf(args, "--");
			int end = sep < 0 ? args.Length : sep;
			command = sep < 0 ? [] : args[(sep + 1)..];
			for (int i = 1; i < end; i += 2)
			{
				string option = args[i];
				string value = i + 1 < end ? args[i + 1] : throw new ArgumentException($"{option} needs a value");
				string name = option.StartsWith("--", StringComparison.Ordinal) ? option[2..] : "";
				switch (name)
				{
					case "lock-dir":
						lockDir = value;
						break;
					case "class" when value is "build" or "test" or "none":
						classOverride = value;
						break;
					case not ("class" or "lock-dir") when n.ContainsKey(name) && double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out double number) && number >= 0:
						n[name] = number;
						break;
					default:
						throw new ArgumentException($"unknown option or bad value: {option} {value}");
				}
			}

			if (mode == "run" && command.Length == 0)
			{
				throw new ArgumentException("run needs a command after --");
			}
		}
		catch (ArgumentException ex)
		{
			Console.Error.WriteLine($"dotnet-gate: {ex.Message}\n{USAGE}");
			return 64;
		}

		lockDir ??= OperatingSystem.IsWindows() ? Path.Combine(Path.GetTempPath(), "dotnet-gate") : "/tmp/dotnet-gate";
		Directory.CreateDirectory(lockDir);
		return mode == "status"
			? await StatusAsync(lockDir, (int)n["build-slots"], (int)n["test-slots"])
			: await RunCommandAsync(command, classOverride ?? Classify(command), lockDir, n);
	}

	static void Kill(Process process)
	{
		try
		{
			process.Kill(entireProcessTree: true);
		}
		catch (Exception ex) when (ex is InvalidOperationException or Win32Exception)
		{
			// Already gone.
		}
	}

	static string Classify(string[] command)
	{
		bool dotnet = Path.GetFileNameWithoutExtension(command[0].Replace('\\', '/')).Equals("dotnet", StringComparison.OrdinalIgnoreCase);
		return !dotnet || command.Length < 2 ? "none" : command[1] switch
		{
			"test" => "test",
			"build" or "publish" or "pack" or "restore" or "msbuild" or "run" or "clean" => "build",
			_ => "none",
		};
	}

	static async Task<int> RunCommandAsync(string[] command, string cls, string lockDir, Dictionary<string, double> n)
	{
		int signal = 0;
		using CancellationTokenSource stop = new();
		using PosixSignalRegistration onInt = PosixSignalRegistration.Create(PosixSignal.SIGINT, c => { c.Cancel = true; signal = 130; stop.Cancel(); });
		using PosixSignalRegistration onTerm = PosixSignalRegistration.Create(PosixSignal.SIGTERM, c => { c.Cancel = true; signal = 143; stop.Cancel(); });
		double cpuMax = cls == "test" ? n["test-cpu-max"] : n["build-cpu-max"];
		FileStream? slot = null;
		FileStream? start = null;
		try
		{
			if (cls != "none")
			{
				using CancellationTokenSource admission = CancellationTokenSource.CreateLinkedTokenSource(stop.Token);
				admission.CancelAfter(TimeSpan.FromMinutes(n["max-wait-minutes"]));
				string[] slots = [.. Enumerable.Range(1, Math.Max(1, (int)n[cls + "-slots"])).Select(i => Path.Combine(lockDir, $"{cls}-{i}.lock"))];
				slot = await AcquireAsync(slots, $"all {slots.Length} {cls} slots are busy", 1000, admission.Token);
				while (true)
				{
					string? busy = await BusyAsync(cpuMax, n["min-free-mem-gib"], admission.Token);
					if (busy is null)
					{
						start = await AcquireAsync([Path.Combine(lockDir, "start.lock")], "another command is starting", 250, admission.Token);
						busy = await BusyAsync(cpuMax, n["min-free-mem-gib"], admission.Token);
						if (busy is null)
						{
							break;
						}

						start.Dispose();
						start = null;
					}

					Note(busy);
					await Task.Delay(1000, admission.Token);
				}
			}

			int code = await SpawnAsync(command, start, n["settle-seconds"], stop.Token);
			return signal != 0 ? signal : code;
		}
		catch (OperationCanceledException) when (signal != 0)
		{
			return signal;
		}
		catch (OperationCanceledException)
		{
			Console.Error.WriteLine($"dotnet-gate: timed out after {n["max-wait-minutes"]} min waiting for: {s_reason}; the command was not run");
			return 75;
		}
		finally
		{
			start?.Dispose();
			slot?.Dispose();
		}
	}

	/// <summary>Spawns the child, holds the start lock through the settle period, and returns the child's exit code.</summary>
	static async Task<int> SpawnAsync(string[] command, FileStream? start, double settleSeconds, CancellationToken stop)
	{
		ProcessStartInfo psi = new(command[0], command.Skip(1)) { UseShellExecute = false };
		Process child;
		try
		{
			child = Process.Start(psi) ?? throw new InvalidOperationException("the process did not start");
		}
		catch (Exception ex) when (ex is Win32Exception or InvalidOperationException)
		{
			Console.Error.WriteLine($"dotnet-gate: cannot start '{command[0]}': {ex.Message}");
			return 70;
		}

		using (child)
		using (stop.Register(() => Kill(child)))
		{
			Task exited = child.WaitForExitAsync();
			if (start is not null)
			{
				await Task.WhenAny(Task.Delay(TimeSpan.FromSeconds(settleSeconds), stop), exited);
				start.Dispose();
			}

			await exited;
			return child.ExitCode;
		}
	}

	/// <summary>Returns why the machine is too busy to start now, or null when CPU and memory are within limits.</summary>
	static async Task<string?> BusyAsync(double cpuMax, double minFreeGib, CancellationToken ct)
	{
		// A limit of 100 percent means no CPU limit, so skip the sampling delay.
		double cpu = cpuMax >= 100 ? 0 : await Metrics.CpuPercentAsync(2, ct);
		long free = await Metrics.AvailableBytesAsync(ct);
		if (cpu >= cpuMax)
		{
			return $"cpu {cpu:0.0}% is not under {cpuMax}%";
		}

		return free >= 0 && free < minFreeGib * GIB ? $"available memory {free / GIB:0.0} GiB is below {minFreeGib} GiB" : null;
	}

	/// <summary>Takes the first free lock among the paths, polling until one is free.</summary>
	static async Task<FileStream> AcquireAsync(string[] paths, string reason, int pollMs, CancellationToken ct)
	{
		while (true)
		{
			foreach (string path in paths)
			{
				FileStream? held = TryLock(path);
				if (held is not null)
				{
					return held;
				}
			}

			Note(reason);
			await Task.Delay(pollMs, ct);
		}
	}

	/// <summary>Opens the lock file exclusively (FileShare.None); null when another process holds it.</summary>
	static FileStream? TryLock(string path)
	{
		try
		{
			return new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
		}
		catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
		{
			return null;
		}
	}

	/// <summary>Prints what the gate is waiting for, at most every 30 seconds.</summary>
	static void Note(string reason)
	{
		s_reason = reason;
		if (s_lastNote < 0 || s_clock.ElapsedMilliseconds - s_lastNote >= 30_000)
		{
			s_lastNote = s_clock.ElapsedMilliseconds;
			Console.Error.WriteLine($"dotnet-gate: waiting ({s_clock.ElapsedMilliseconds / 1000}s): {reason}");
		}
	}

	static async Task<int> StatusAsync(string lockDir, int buildSlots, int testSlots)
	{
		Console.WriteLine($"lock dir: {lockDir}");
		List<string> names = [.. Enumerable.Range(1, buildSlots).Select(i => $"build-{i}"), .. Enumerable.Range(1, testSlots).Select(i => $"test-{i}"), "start"];
		foreach (string name in names)
		{
			using FileStream? probe = TryLock(Path.Combine(lockDir, name + ".lock"));
			Console.WriteLine($"  {name,-9} {(probe is null ? "held" : "free")}");
		}

		double cpu = await Metrics.CpuPercentAsync(1, CancellationToken.None);
		long free = await Metrics.AvailableBytesAsync(CancellationToken.None);
		Console.WriteLine($"cpu:    {(double.IsNaN(cpu) ? "unavailable" : $"{cpu:0.0}%")}");
		Console.WriteLine($"memory: {(free < 0 ? "unavailable" : $"{free / GIB:0.0} GiB available")}");
		return 0;
	}
}

/// <summary>System-wide CPU and available memory: /proc on Linux, top and vm_stat on macOS, kernel32 on Windows.</summary>
static partial class Metrics
{
	/// <summary>Percent of CPU busy over the window, system-wide; NaN when it cannot be measured.</summary>
	public static async Task<double> CpuPercentAsync(int seconds, CancellationToken ct)
	{
		try
		{
			if (OperatingSystem.IsMacOS())
			{
				// top prints two samples; the last "CPU usage: ... 92.0% idle" line covers the window.
				string line = (await CaptureAsync("top", ["-l", "2", "-n", "0", "-s", seconds.ToString(CultureInfo.InvariantCulture)], ct))
					.Split('\n').Last(l => l.Contains("% idle", StringComparison.Ordinal));
				int end = line.IndexOf("% idle", StringComparison.Ordinal);
				return 100.0 - double.Parse(line[(line.LastIndexOf(' ', end - 1) + 1)..end], CultureInfo.InvariantCulture);
			}

			(long idle, long total) before = CpuTimes();
			await Task.Delay(TimeSpan.FromSeconds(seconds), ct);
			(long idle, long total) after = CpuTimes();
			long delta = after.total - before.total;
			return delta <= 0 ? double.NaN : Math.Clamp(100.0 * (1.0 - ((double)(after.idle - before.idle) / delta)), 0, 100);
		}
		catch (Exception ex) when (ex is not OperationCanceledException)
		{
			return double.NaN; // Metrics are best effort: an unreadable counter must not block a build.
		}
	}

	/// <summary>Available memory in bytes, or -1 when it cannot be measured.</summary>
	public static async Task<long> AvailableBytesAsync(CancellationToken ct)
	{
		try
		{
			if (OperatingSystem.IsWindows())
			{
				MemoryStatus status = new() { Length = (uint)Marshal.SizeOf<MemoryStatus>() };
				return GlobalMemoryStatusEx(ref status) ? (long)status.AvailablePhysical : -1;
			}

			if (OperatingSystem.IsMacOS())
			{
				// Free, inactive and speculative pages times the page size in the first line of vm_stat.
				string text = await CaptureAsync("vm_stat", [], ct);
				int at = text.IndexOf("page size of ", StringComparison.Ordinal) + "page size of ".Length;
				long pageSize = long.Parse(text[at..text.IndexOf(" bytes", at, StringComparison.Ordinal)], CultureInfo.InvariantCulture);
				string[] keys = ["Pages free:", "Pages inactive:", "Pages speculative:"];
				return text.Split('\n').Where(l => keys.Any(k => l.StartsWith(k, StringComparison.Ordinal)))
					.Sum(l => long.Parse(l[(l.IndexOf(':', StringComparison.Ordinal) + 1)..].Trim().TrimEnd('.'), CultureInfo.InvariantCulture)) * pageSize;
			}

			string line = File.ReadLines("/proc/meminfo").First(l => l.StartsWith("MemAvailable:", StringComparison.Ordinal));
			return long.Parse(line.Split(' ', StringSplitOptions.RemoveEmptyEntries)[1], CultureInfo.InvariantCulture) * 1024;
		}
		catch (Exception ex) when (ex is not OperationCanceledException)
		{
			return -1;
		}
	}

	static (long Idle, long Total) CpuTimes()
	{
		if (OperatingSystem.IsWindows())
		{
			return GetSystemTimes(out long idle, out long kernel, out long user) ? (idle, kernel + user) : throw new InvalidOperationException("GetSystemTimes failed");
		}

		// cpu user nice system idle iowait irq softirq steal: idle plus iowait is idle, the eight fields are the total.
		long[] f = [.. File.ReadLines("/proc/stat").First().Split(' ', StringSplitOptions.RemoveEmptyEntries).Skip(1).Take(8).Select(v => long.Parse(v, CultureInfo.InvariantCulture))];
		return (f[3] + f[4], f.Sum());
	}

	static async Task<string> CaptureAsync(string file, string[] arguments, CancellationToken ct)
	{
		ProcessStartInfo psi = new(file, arguments) { UseShellExecute = false, RedirectStandardOutput = true };
		using Process process = Process.Start(psi) ?? throw new InvalidOperationException($"cannot start {file}");
		string output = await process.StandardOutput.ReadToEndAsync(ct);
		await process.WaitForExitAsync(ct);
		return output;
	}

	[LibraryImport("kernel32.dll", SetLastError = true)]
	[return: MarshalAs(UnmanagedType.Bool)]
	private static partial bool GetSystemTimes(out long idleTime, out long kernelTime, out long userTime);

	[LibraryImport("kernel32.dll", SetLastError = true)]
	[return: MarshalAs(UnmanagedType.Bool)]
	private static partial bool GlobalMemoryStatusEx(ref MemoryStatus buffer);

	[StructLayout(LayoutKind.Sequential)]
	private struct MemoryStatus
	{
		public uint Length;
		public uint MemoryLoad;
		public ulong TotalPhysical;
		public ulong AvailablePhysical;
		public ulong TotalPageFile, AvailablePageFile, TotalVirtual, AvailableVirtual, AvailableExtendedVirtual;
	}
}
