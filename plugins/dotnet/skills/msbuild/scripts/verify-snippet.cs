// verify-snippet.cs - compile a C# snippet against a language version and a target framework.
//
// Answers "does this compile with C# N on netX.0?" without touching the host repository: the snippet is copied into a
// temporary class library with its own empty Directory.Build.props, Directory.Build.targets and Directory.Packages.props,
// and the library is built through the build gate (dotnet-gate.cs, next to this file).
// A plain file-based C# app (SDK 10 or later), no NuGet packages.
//
// Usage:  dotnet run --file verify-snippet.cs -- <file.cs> [--lang N] [--tfm netX.0]
// Defaults: --tfm net10.0; --lang is the SDK default for the target framework (net8.0 12, net9.0 13, net10.0 14,
// net11.0 15). Output: the compiler's error and warning lines, then one summary line. When the language version or the
// target framework needs a newer SDK than the highest one installed, the script says so and does not build.
// Exit codes: 0 compiled; 1 errors or SDK too old; 64 usage.

#:property PublishAot=false

using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.RegularExpressions;

return SnippetVerifier.Run(args);

/// <summary>Builds the snippet in a temporary project and prints the compiler diagnostics.</summary>
static class SnippetVerifier
{
	const string USAGE = "usage: verify-snippet.cs <file.cs> [--lang N] [--tfm netX.0]";
	const int SDK_TO_LANG_OFFSET = 4; // SDK 8 ships C# 12, SDK 9 C# 13, SDK 10 C# 14, SDK 11 C# 15.
	static readonly Regex s_diagnostic = new(@"(?<kind>error|warning) [A-Za-z]+\d+:");
	static readonly Regex s_projectSuffix = new(@"\s*\[[^\]]*Snippet\.csproj\]\s*$");
	static readonly Regex s_tfm = new(@"^net(?<major>\d+)\.0$");

	public static int Run(string[] args)
	{
		string? file = null;
		string? lang = null;
		string tfm = "net10.0";
		for (int i = 0; i < args.Length; i++)
		{
			if (args[i] == "--lang" && i + 1 < args.Length)
			{
				lang = args[++i];
			}
			else if (args[i] == "--tfm" && i + 1 < args.Length)
			{
				tfm = args[++i];
			}
			else if (!args[i].StartsWith("--", StringComparison.Ordinal) && file is null)
			{
				file = args[i];
			}
			else
			{
				return Usage($"unexpected argument: {args[i]}");
			}
		}

		Match tfmMatch = s_tfm.Match(tfm);
		if (file is null || !File.Exists(file) || !tfmMatch.Success || (lang is not null && !int.TryParse(lang, out _)))
		{
			return Usage(file is not null && !File.Exists(file) ? $"no such file: {file}" : "need an existing .cs file, --lang N and --tfm netX.0");
		}

		int tfmMajor = int.Parse(tfmMatch.Groups["major"].Value);
		int langNumber = lang is null ? tfmMajor + SDK_TO_LANG_OFFSET : int.Parse(lang);
		int neededSdk = Math.Max(tfmMajor, langNumber - SDK_TO_LANG_OFFSET);
		string installed = HighestInstalledSdk();
		if (installed.Length == 0 || int.Parse(installed[..installed.IndexOf('.')]) < neededSdk)
		{
			Console.Error.WriteLine($"C# {langNumber} / {tfm} needs .NET SDK {neededSdk}.0.100+; installed: {(installed.Length == 0 ? "none" : installed)}");
			return 1;
		}

		return Build(file, lang, tfm, langNumber);
	}

	static int Usage(string message)
	{
		Console.Error.WriteLine($"verify-snippet: {message}\n{USAGE}");
		return 64;
	}

	/// <summary>Returns the highest installed SDK version (for example 10.0.401), or an empty string when none is found.</summary>
	static string HighestInstalledSdk()
	{
		string listing = Capture("dotnet", ["--list-sdks"], Environment.CurrentDirectory, null, out _);
		Version? highest = null;
		string text = "";
		foreach (Match m in Regex.Matches(listing, @"^(?<v>\d+\.\d+\.\d+)", RegexOptions.Multiline))
		{
			Version version = Version.Parse(m.Groups["v"].Value);
			if (highest is null || version > highest)
			{
				highest = version;
				text = m.Groups["v"].Value;
			}
		}

		return text;
	}

	static int Build(string file, string? lang, string tfm, int langNumber)
	{
		DirectoryInfo temp = Directory.CreateTempSubdirectory("verify-snippet-");
		try
		{
			foreach (string name in new[] { "Directory.Build.props", "Directory.Build.targets", "Directory.Packages.props" })
			{
				File.WriteAllText(Path.Combine(temp.FullName, name), "<Project />\n");
			}

			string langLine = lang is null ? "" : $"\n\t\t<LangVersion>{lang}</LangVersion>";
			string csproj = $"""
				<Project Sdk="Microsoft.NET.Sdk">
					<PropertyGroup>
						<OutputType>Library</OutputType>
						<TargetFramework>{tfm}</TargetFramework>
						<Nullable>enable</Nullable>
						<ImplicitUsings>enable</ImplicitUsings>{langLine}
					</PropertyGroup>
				</Project>
				""";
			string projectPath = Path.Combine(temp.FullName, "Snippet.csproj");
			File.WriteAllText(projectPath, csproj);
			File.Copy(file, Path.Combine(temp.FullName, "Snippet.cs"));

			string gate = Path.Combine(ScriptDir(), "dotnet-gate.cs");
			// --file keeps dotnet run from treating the script as an argument of a project in the working directory.
			string[] gateArgs = ["run", "--file", gate, "--", "run", "--", "dotnet", "build", projectPath, "-nologo", "-v:q", "-clp:NoSummary", "-nodeReuse:false", "-p:UseSharedCompilation=false"];
			string output = Capture("dotnet", gateArgs, temp.FullName, line => line.StartsWith("dotnet-gate:", StringComparison.Ordinal), out int exitCode);

			string snippetName = Path.GetFileName(file);
			string prefix = temp.FullName + Path.DirectorySeparatorChar;
			SortedSet<string> shown = new(StringComparer.Ordinal);
			int errors = 0;
			int warnings = 0;
			foreach (string raw in output.Split('\n'))
			{
				Match m = s_diagnostic.Match(raw);
				string line = s_projectSuffix.Replace(raw.TrimEnd(), "").Replace(Path.Combine(temp.FullName, "Snippet.cs"), snippetName).Replace(prefix, "");
				if (m.Success && shown.Add(line))
				{
					Console.WriteLine(line);
					if (m.Groups["kind"].Value == "error")
					{
						errors++;
					}
					else
					{
						warnings++;
					}
				}
			}

			if (exitCode != 0 && errors == 0)
			{
				Console.Error.WriteLine($"verify-snippet: the build failed with exit code {exitCode}:\n{output.Replace(prefix, "")}");
			}

			Console.WriteLine($"{snippetName}: {errors} error(s), {warnings} warning(s) (C# {langNumber}, {tfm})");
			return exitCode != 0 || errors > 0 ? 1 : 0;
		}
		finally
		{
			temp.Delete(recursive: true);
		}
	}

	/// <summary>Directory of this script, taken from the compile-time path of the source file.</summary>
	static string ScriptDir([CallerFilePath] string path = "")
	{
		return Path.GetDirectoryName(path)!;
	}

	/// <summary>Runs a process and returns stdout plus stderr; lines that match <paramref name="echo"/> are also shown on stderr at once.</summary>
	static string Capture(string file, string[] arguments, string workingDirectory, Func<string, bool>? echo, out int exitCode)
	{
		ProcessStartInfo psi = new(file, arguments)
		{
			UseShellExecute = false,
			RedirectStandardOutput = true,
			RedirectStandardError = true,
			WorkingDirectory = workingDirectory,
		};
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

				if (echo?.Invoke(e.Data) == true)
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
