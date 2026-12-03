// project-info.cs - reports how a Razor project is built: SDK flavor, target framework, hosting model and render modes.
//
// Evaluation and file scan only: runs `dotnet --version` and one `dotnet msbuild -getProperty:...` (no targets, no
// restore, no build), then scans the project's .cs, .razor and .cshtml files with regular expressions (bin, obj,
// node_modules and dot-folders are skipped). A plain file-based C# app (SDK 10 or later), no NuGet packages.
//
// Usage:  dotnet run --file project-info.cs -- [project-dir-or-csproj]
// The argument defaults to the current directory; a directory must contain exactly one .csproj. Both dotnet commands run
// in the project's folder, so the project's global.json decides which SDK evaluates it.
// The scan sees only this project: a render mode registered in a host project and used in a client project is reported
// as unregistered here, so run it on both. Exit codes: 0 ok; 1 project not found or evaluation failed; 64 usage.

#:property PublishAot=false

using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;

return ProjectInfo.Run(args);

/// <summary>Resolves the project, evaluates its properties, scans its sources and prints the report.</summary>
static class ProjectInfo
{
	const string USAGE = "usage: dotnet run --file project-info.cs -- [project-dir-or-csproj]";
	const string PRERENDER_OFF = "prerender: false";
	static readonly string[] s_properties =
	[
		"TargetFramework", "TargetFrameworks", "RazorLangVersion", "UsingMicrosoftNETSdkWeb", "UsingMicrosoftNETSdkRazor",
		"UsingMicrosoftNETSdkBlazorWebAssembly", "RunAOTCompilation", "PublishTrimmed", "InvariantGlobalization",
	];
	static readonly string[] s_markers =
	[
		"AddRazorPages", "MapRazorPages", "AddControllersWithViews", "AddMvc", "MapControllerRoute", "AddRazorComponents",
		"AddInteractiveServerComponents", "AddInteractiveWebAssemblyComponents", "MapRazorComponents",
		"AddInteractiveServerRenderMode", "AddInteractiveWebAssemblyRenderMode", "AddServerSideBlazor", "MapBlazorHub",
		"WebAssemblyHostBuilder",
	];
	static readonly string[] s_modes = ["InteractiveServer", "InteractiveWebAssembly", "InteractiveAuto"];
	static readonly Regex s_marker = new($@"\b({string.Join("|", s_markers)})\b");
	static readonly Regex s_renderMode = new($@"@rendermode\s*=?\s*""?@?\(?\s*(?:new\s+)?(?:RenderMode\.)?({string.Join("|", s_modes)})");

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
		Dictionary<string, string>? props = sdkCode == 0 && code == 0 ? ParseProperties(output) : null;
		if (props is null)
		{
			return Fail("dotnet evaluation failed", sdkError + error + output);
		}

		Row("project", project);
		Row("sdk", sdkOutput.Trim());
		Report(props, projectDir);
		return 0;
	}

	/// <summary>Scans the project and prints the SDK flavor, hosting model, render modes, notes and which reference folders apply.</summary>
	static void Report(Dictionary<string, string> props, string projectDir)
	{
		Dictionary<string, int> counts = Scan(projectDir);
		bool Has(params string[] names) => names.Any(name => counts[name] > 0);

		string[] flavors = [.. new[] { "Web", "Razor", "BlazorWebAssembly" }.Where(f => props.GetValueOrDefault("UsingMicrosoftNETSdk" + f) == "true")];
		bool wasm = flavors.Contains("BlazorWebAssembly");
		bool webApp = Has("AddRazorComponents", "MapRazorComponents");
		bool pages = Has("AddRazorPages", "MapRazorPages");
		bool mvc = Has("AddControllersWithViews", "AddMvc", "MapControllerRoute");
		bool legacy = Has("AddServerSideBlazor", "MapBlazorHub");
		bool client = wasm || Has("WebAssemblyHostBuilder");
		bool serverOn = Has("AddInteractiveServerComponents", "AddInteractiveServerRenderMode");
		bool wasmOn = Has("AddInteractiveWebAssemblyComponents", "AddInteractiveWebAssemblyRenderMode");
		string[] used = [.. s_modes.Where(mode => counts[mode] > 0)];
		bool unregistered = webApp && ((used.Contains("InteractiveServer") && !serverOn) || (used.Contains("InteractiveWebAssembly") && !wasmOn) || (used.Contains("InteractiveAuto") && !(serverOn && wasmOn)));

		List<string> hosting = Pick(
			(flavors.Contains("Razor") && !flavors.Contains("Web") && !wasm, "Razor class library"),
			(webApp, "Blazor Web App"),
			(legacy, "legacy Blazor Server (_Host.cshtml model)"),
			(pages, "Razor Pages"),
			(mvc, "MVC views"),
			(client, File.Exists(Path.Combine(projectDir, "wwwroot", "index.html")) ? "standalone Blazor WebAssembly" : "Blazor WebAssembly client of a Blazor Web App"));
		List<string> notes = Pick(
			(webApp && used.Length == 0, "no @rendermode in this project: pages render as static SSR, where @onclick and JS interop never run"),
			(unregistered, "a @rendermode is used without its Add...Components / Add...RenderMode registration in this project"),
			(used.Length > 0 || serverOn || wasmOn, counts[PRERENDER_OFF] > 0 ? $"{PRERENDER_OFF} appears {counts[PRERENDER_OFF]} time(s); other interactive components still prerender" : "interactive components prerender by default: OnInitializedAsync can run twice, call JS interop only from OnAfterRenderAsync"),
			(props.GetValueOrDefault("RunAOTCompilation") == "true", wasm ? "WebAssembly AOT is on: bigger download, slow publish" : "RunAOTCompilation only applies to a Blazor WebAssembly project"),
			(props.GetValueOrDefault("InvariantGlobalization") == "true", "InvariantGlobalization is on: culture-specific formatting and localization use the invariant culture"));
		List<string> load = Pick(
			(true, "references/syntax/"),
			(pages || mvc || counts[".cshtml"] > 0, "references/pages-and-views/"),
			(counts[".razor"] > 0 || webApp || legacy || client, "references/components/"));

		string[] build = ["RunAOTCompilation", "PublishTrimmed", "InvariantGlobalization"];
		Row("flavor", flavors.Length > 0 ? string.Join(" + ", flavors) : "Microsoft.NET.Sdk");
		Row("targets", props.GetValueOrDefault("TargetFrameworks", "") is { Length: > 0 } list ? list : props.GetValueOrDefault("TargetFramework", ""));
		Row("razor lang", props.GetValueOrDefault("RazorLangVersion", ""));
		Row("hosting", hosting.Count > 0 ? string.Join(" + ", hosting) : "none found here (Razor may come from referenced projects)");
		Row("files", $"{counts[".razor"]} .razor, {counts[".cshtml"]} .cshtml");
		Row("registrations", string.Join(", ", s_markers.Where(marker => counts[marker] > 0).Select(marker => $"{marker} ({counts[marker]})")));
		Row("modes enabled", string.Join(", ", Pick((serverOn, "InteractiveServer"), (wasmOn, "InteractiveWebAssembly"))));
		Row("modes used", string.Join(", ", used.Select(mode => $"{mode} ({counts[mode]})")));
		Row("build settings", string.Join(", ", build.Where(p => props.GetValueOrDefault(p, "") != "").Select(p => $"{p}={props[p]}")));
		notes.ForEach(note => Row("note", note));
		Console.WriteLine($"Load: {string.Join(", ", load)} (pick files from the SKILL routing tables)");
	}

	/// <summary>Counts each marker and render mode, plus the .razor and .cshtml files and prerender: false, in the project's sources.</summary>
	static Dictionary<string, int> Scan(string projectDir)
	{
		Dictionary<string, int> counts = s_markers.Concat(s_modes).Concat([".razor", ".cshtml", PRERENDER_OFF]).ToDictionary(key => key, _ => 0);
		foreach (string file in SourceFiles(projectDir))
		{
			string extension = Path.GetExtension(file).ToLowerInvariant();
			if (extension is not (".cs" or ".razor" or ".cshtml"))
			{
				continue;
			}

			string text = File.ReadAllText(file);
			counts[PRERENDER_OFF] += Regex.Count(text, @"prerender\s*:\s*false");
			foreach (Match match in s_marker.Matches(text).Concat(s_renderMode.Matches(text)))
			{
				counts[match.Groups[1].Value]++;
			}

			if (extension != ".cs")
			{
				counts[extension]++;
			}
		}

		return counts;
	}

	/// <summary>Every file below the folder except under bin, obj, node_modules and dot-folders.</summary>
	static IEnumerable<string> SourceFiles(string dir)
	{
		IEnumerable<string> subfolders = Directory.EnumerateDirectories(dir).Where(sub => Path.GetFileName(sub) is not ("bin" or "obj" or "node_modules") && !Path.GetFileName(sub).StartsWith('.'));
		return Directory.EnumerateFiles(dir).Concat(subfolders.SelectMany(SourceFiles));
	}

	/// <summary>The texts whose condition is true, in order.</summary>
	static List<string> Pick(params (bool Condition, string Text)[] choices)
	{
		return [.. choices.Where(choice => choice.Condition).Select(choice => choice.Text)];
	}

	/// <summary>Prints one report line; an empty value shows as (none).</summary>
	static void Row(string label, string value)
	{
		Console.WriteLine($"{label + ":",-16}{(value.Length > 0 ? value : "(none)")}");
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
