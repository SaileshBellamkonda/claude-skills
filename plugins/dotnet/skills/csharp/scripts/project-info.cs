// project-info.cs - reports the effective C# version, target frameworks and style configuration of a .NET project.
//
// Evaluation only: runs `dotnet --version` and one `dotnet msbuild -getProperty:...` (no targets, no restore, no build),
// then walks up the directory tree for .editorconfig files. A plain file-based C# app (SDK 10 or later), no NuGet
// packages.
//
// Usage:  dotnet run --file project-info.cs -- [project-dir-or-csproj]
// The argument defaults to the current directory; a directory must contain exactly one .csproj. Both dotnet commands run
// in the project's folder, so the project's global.json decides which SDK evaluates it.
// Exit codes: 0 ok; 1 project not found or evaluation failed; 64 usage.

#:property PublishAot=false

using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

return ProjectInfo.Run(args);

/// <summary>Resolves the project, evaluates its properties and prints the report.</summary>
static class ProjectInfo
{
	const string USAGE = "usage: dotnet run --file project-info.cs -- [project-dir-or-csproj]";
	static readonly string[] s_settings =
	[
		"Nullable", "ImplicitUsings", "AnalysisLevel", "AnalysisMode", "EnforceCodeStyleInBuild", "TreatWarningsAsErrors",
		"IsAotCompatible", "PublishAot", "IsTrimmable", "ManagePackageVersionsCentrally",
	];
	static readonly string[] s_properties =
	[
		"TargetFramework", "TargetFrameworks", "LangVersion", "UsingMicrosoftNETSdkWeb", "UsingMicrosoftNETSdkRazor",
		"UsingMicrosoftNETSdkBlazorWebAssembly", .. s_settings,
	];

	public static int Run(string[] args)
	{
		if (args.Length > 1 || (args.Length == 1 && args[0].StartsWith('-')))
		{
			Console.Error.WriteLine(USAGE);
			return 64;
		}

		string? project = FindProject(args.Length == 1 ? args[0] : Directory.GetCurrentDirectory());
		if (project is null)
		{
			return 1;
		}

		string projectDir = Path.GetDirectoryName(project) ?? Directory.GetCurrentDirectory();
		(int sdkCode, string sdkOutput, string sdkError) = Dotnet(projectDir, "--version");
		(int code, string output, string error) = Dotnet(projectDir, ["msbuild", project, .. s_properties.Select(p => "-getProperty:" + p)]);
		string sdk = sdkOutput.Trim();
		Dictionary<string, string>? props = sdkCode == 0 && code == 0 ? ParseProperties(output) : null;
		if (props is null || !int.TryParse(sdk.Split('.')[0], CultureInfo.InvariantCulture, out int sdkMajor))
		{
			return Fail("dotnet evaluation failed", sdkError + error + output);
		}

		string tfmText = props.GetValueOrDefault("TargetFrameworks", "") is { Length: > 0 } list ? list : props.GetValueOrDefault("TargetFramework", "");
		string[] tfms = tfmText.Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
		if (tfms.Length == 0)
		{
			return Fail("the project sets no TargetFramework", "");
		}

		string[] flavors = [.. new[] { "Web", "Razor", "BlazorWebAssembly" }.Where(f => props.GetValueOrDefault("UsingMicrosoftNETSdk" + f) == "true")];
		Console.WriteLine($"project:   {project}");
		Console.WriteLine($"sdk:       {sdk} (flavor: {(flavors.Length > 0 ? string.Join(" + ", flavors) : "Microsoft.NET.Sdk")})");
		Console.WriteLine($"targets:   {string.Join(", ", tfms)}");
		PrintLanguage(props.GetValueOrDefault("LangVersion", ""), tfms, sdkMajor);
		foreach (string name in s_settings)
		{
			Console.WriteLine($"{name + ":",-32}{(props.GetValueOrDefault(name) is { Length: > 0 } value ? value : "(unset)")}");
		}

		List<string> chain = EditorConfigChain(projectDir);
		Console.WriteLine("editorconfig chain (nearest first):" + (chain.Count > 0 ? "\n  " + string.Join("\n  ", chain) : " none"));
		return 0;
	}

	/// <summary>Reads the {"Properties":{...}} object that dotnet msbuild -getProperty prints; null when it is not that.</summary>
	static Dictionary<string, string>? ParseProperties(string output)
	{
		try
		{
			using JsonDocument json = JsonDocument.Parse(output);
			return json.RootElement.GetProperty("Properties").EnumerateObject().ToDictionary(p => p.Name, p => p.Value.GetString() ?? "");
		}
		catch (Exception ex) when (ex is JsonException or KeyNotFoundException or InvalidOperationException)
		{
			return null;
		}
	}

	/// <summary>Prints the effective C# version per target framework and every warning about the combination.</summary>
	static void PrintLanguage(string langVersion, string[] tfms, int sdkMajor)
	{
		double sdkMax = sdkMajor + 4; // SDK 8 -> C# 12, 9 -> 13, 10 -> 14, 11 -> 15.
		List<string> warnings = [];
		(double Version, string Label) lowest = (double.MaxValue, "");
		foreach (string tfm in tfms)
		{
			double tfmDefault = TfmDefault(tfm);
			(double Version, string Label) effective = Effective(langVersion, tfmDefault, sdkMax);
			Console.WriteLine($"c#:        {tfm,-16} C# {effective.Label} ({(langVersion.Length > 0 ? "LangVersion=" + langVersion : "default for the target")})");
			if (effective.Version >= 15 && tfmDefault < 15)
			{
				warnings.Add($"C# 15 on {tfm} is unsupported; union types need UnionAttribute/IUnion polyfills");
			}
			else if (effective.Version > tfmDefault)
			{
				warnings.Add($"C# {effective.Label} is above the C# {Format(tfmDefault)} default of {tfm}; Microsoft supports only the default of a target framework");
			}

			lowest = effective.Version < lowest.Version ? effective : lowest;
		}

		if (tfms.Length > 1)
		{
			Console.WriteLine($"lowest:    C# {lowest.Label} - write code for this");
		}

		warnings.ForEach(warning => Console.WriteLine($"WARNING:   {warning}"));
	}

	/// <summary>Maps LangVersion to a C# version: empty is the target's default, latest/default/preview the SDK maximum.</summary>
	static (double Version, string Label) Effective(string langVersion, double tfmDefault, double sdkMax)
	{
		string lang = langVersion.Trim().ToLowerInvariant();
		return lang switch
		{
			"" => (tfmDefault, Format(tfmDefault)),
			"preview" => (sdkMax, "preview"),
			"latest" or "latestmajor" or "default" => (sdkMax, Format(sdkMax)),
			_ when double.TryParse(lang, NumberStyles.Float, CultureInfo.InvariantCulture, out double number) => (number, Format(number)),
			_ => (tfmDefault, $"{Format(tfmDefault)} (LangVersion '{langVersion}' not recognized)"),
		};
	}

	/// <summary>The C# version a target framework uses when LangVersion is not set.</summary>
	static double TfmDefault(string tfm)
	{
		Match modern = Regex.Match(tfm, @"^net(\d+)\.\d+");
		if (modern.Success)
		{
			return int.Parse(modern.Groups[1].Value, CultureInfo.InvariantCulture) + 4; // net5.0 -> 9 ... net11.0 -> 15.
		}

		return tfm.StartsWith("netcoreapp3", StringComparison.Ordinal) || tfm.StartsWith("netstandard2.1", StringComparison.Ordinal) ? 8 : 7.3;
	}

	static string Format(double version)
	{
		return version.ToString("0.#", CultureInfo.InvariantCulture);
	}

	/// <summary>Lists each .editorconfig from the project folder upward, stopping after the one with root = true.</summary>
	static List<string> EditorConfigChain(string projectDir)
	{
		List<string> chain = [];
		for (DirectoryInfo? dir = new(projectDir); dir is not null; dir = dir.Parent)
		{
			string path = Path.Combine(dir.FullName, ".editorconfig");
			if (!File.Exists(path))
			{
				continue;
			}

			bool isRoot = File.ReadLines(path).Any(line => Regex.IsMatch(line, @"^\s*root\s*=\s*true\s*$", RegexOptions.IgnoreCase));
			chain.Add(path + (isRoot ? " (root = true)" : ""));
			if (isRoot)
			{
				break;
			}
		}

		return chain;
	}

	/// <summary>Resolves a project file or a folder holding exactly one .csproj; prints the reason and returns null otherwise.</summary>
	static string? FindProject(string input)
	{
		string[] projects = Directory.Exists(input) ? Directory.GetFiles(Path.GetFullPath(input), "*.csproj") : [];
		if (File.Exists(input) || projects.Length == 1)
		{
			return File.Exists(input) ? Path.GetFullPath(input) : projects[0];
		}

		Console.Error.WriteLine(projects.Length == 0 ? $"project-info: no project found at {input}" : $"project-info: {input} holds {projects.Length} projects, pass one:\n  {string.Join("\n  ", projects)}");
		return null;
	}

	static int Fail(string message, string detail)
	{
		string[] lines = detail.Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
		Console.Error.WriteLine("project-info: " + string.Join("\n", lines.Take(10).Prepend(message)));
		return 1;
	}

	/// <summary>Runs dotnet in the folder and returns its exit code, standard output and standard error.</summary>
	static (int ExitCode, string Output, string Error) Dotnet(string workingDirectory, params string[] arguments)
	{
		ProcessStartInfo psi = new("dotnet", arguments)
		{
			WorkingDirectory = workingDirectory,
			RedirectStandardOutput = true,
			RedirectStandardError = true,
			UseShellExecute = false,
		};
		using Process process = Process.Start(psi) ?? throw new InvalidOperationException("cannot start dotnet");
		Task<string> error = process.StandardError.ReadToEndAsync();
		string output = process.StandardOutput.ReadToEnd();
		process.WaitForExit();
		return (process.ExitCode, output, error.Result);
	}
}
