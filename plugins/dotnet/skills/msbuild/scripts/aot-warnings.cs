// aot-warnings.cs - collect trim, Native AOT and single-file analyzer warnings and group them by code.
//
// Builds the project through the build gate (dotnet-gate.cs, next to this file) with the trim, AOT and single-file
// analyzers switched on and --no-incremental, so every warning is reported again. The build output goes to the
// project's normal bin and obj folders. A plain file-based C# app (SDK 10 or later), no NuGet packages.
//
// Usage:  dotnet run --file aot-warnings.cs -- <project.csproj>
// Output: a table of warning code, count and the first three locations; duplicates (same file, line and code) are
// counted once. It never publishes, so ILLink and ILC warnings that only a publish produces are not included.
// Exit codes: 0 no IL warnings; 1 IL warnings found; 2 the build failed; 64 usage.

#:property PublishAot=false

using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.RegularExpressions;

return AotWarnings.Run(args);

/// <summary>Runs the analyzer build and prints the IL warnings grouped by code.</summary>
static class AotWarnings
{
	const string USAGE = "usage: aot-warnings.cs <project.csproj>";
	const string DETAILS = "Details: references/publish-aot-trimming.md";
	const int LOCATIONS_SHOWN = 3;
	const int ERROR_LINES_SHOWN = 20;
	static readonly Regex s_warning = new(@"^(?:(?<file>[^()]+)\((?<line>\d+)[^)]*\)\s*:\s*)?.*?warning (?<code>IL\d{4}):");
	static readonly Regex s_error = new(@"\berror [A-Za-z]+\d+:");

	public static int Run(string[] args)
	{
		if (args.Length != 1 || !File.Exists(args[0]))
		{
			Console.Error.WriteLine($"aot-warnings: need an existing project file\n{USAGE}");
			return 64;
		}

		string gate = Path.Combine(ScriptDir(), "dotnet-gate.cs");
		string[] gateArgs =
		[
			"run", "--file", gate, "--", "run", "--", "dotnet", "build", Path.GetFullPath(args[0]), "--no-incremental",
			"-p:IsAotCompatible=true", "-p:EnableTrimAnalyzer=true", "-p:EnableAotAnalyzer=true", "-p:EnableSingleFileAnalyzer=true",
			"-nologo", "-clp:NoSummary", "-nodeReuse:false", "-p:UseSharedCompilation=false",
		];
		string output = Capture("dotnet", gateArgs, out int exitCode);
		string[] lines = output.Split('\n', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries);

		if (exitCode != 0)
		{
			Console.Error.WriteLine($"aot-warnings: the build failed with exit code {exitCode}");
			foreach (string error in lines.Where(l => s_error.IsMatch(l)).Distinct().Take(ERROR_LINES_SHOWN))
			{
				Console.Error.WriteLine(error);
			}

			return 2;
		}

		SortedDictionary<string, List<(string File, int Line)>> byCode = new(StringComparer.Ordinal);
		HashSet<string> seen = new(StringComparer.Ordinal);
		foreach (string line in lines)
		{
			Match m = s_warning.Match(line);
			if (!m.Success)
			{
				continue;
			}

			string code = m.Groups["code"].Value;
			string file = m.Groups["file"].Success ? Path.GetRelativePath(Environment.CurrentDirectory, m.Groups["file"].Value) : "(no source location)";
			int sourceLine = m.Groups["line"].Success ? int.Parse(m.Groups["line"].Value) : 0;
			if (seen.Add(m.Groups["file"].Success ? $"{file}:{sourceLine}:{code}" : line))
			{
				if (!byCode.TryGetValue(code, out List<(string File, int Line)>? locations))
				{
					locations = [];
					byCode[code] = locations;
				}

				locations.Add((file, sourceLine));
			}
		}

		if (byCode.Count == 0)
		{
			Console.WriteLine("No trim, AOT or single-file warnings (IL codes).");
			return 0;
		}

		// The build reports warnings in parallel, so sort the locations to keep the output stable.
		Console.WriteLine($"{"code",-8}{"count",6}  first locations");
		foreach ((string code, List<(string File, int Line)> locations) in byCode)
		{
			IEnumerable<string> first = locations.Order().Take(LOCATIONS_SHOWN).Select(l => l.Line == 0 ? l.File : $"{l.File}:{l.Line}");
			Console.WriteLine($"{code,-8}{locations.Count,6}  {string.Join(", ", first)}{(locations.Count > LOCATIONS_SHOWN ? ", ..." : "")}");
		}

		Console.WriteLine($"{seen.Count} warning(s) in {byCode.Count} code(s). {DETAILS}");
		return 1;
	}

	/// <summary>Directory of this script, taken from the compile-time path of the source file.</summary>
	static string ScriptDir([CallerFilePath] string path = "")
	{
		return Path.GetDirectoryName(path)!;
	}

	/// <summary>Runs a process and returns stdout plus stderr; gate status lines are also shown on stderr at once.</summary>
	static string Capture(string file, string[] arguments, out int exitCode)
	{
		ProcessStartInfo psi = new(file, arguments) { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true };
		StringBuilder text = new();
		using Process process = Process.Start(psi) ?? throw new InvalidOperationException($"cannot start {file}");
		DataReceivedEventHandler onLine = (_, e) =>
		{
			if (e.Data is not null)
			{
				lock (text)
				{
					text.AppendLine(e.Data);
				}

				if (e.Data.StartsWith("dotnet-gate:", StringComparison.Ordinal))
				{
					Console.Error.WriteLine(e.Data);
				}
			}
		};
		process.OutputDataReceived += onLine;
		process.ErrorDataReceived += onLine;
		process.BeginOutputReadLine();
		process.BeginErrorReadLine();
		process.WaitForExit();
		exitCode = process.ExitCode;
		return text.ToString();
	}
}
