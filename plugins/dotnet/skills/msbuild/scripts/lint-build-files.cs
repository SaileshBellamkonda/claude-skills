// lint-build-files.cs - check a few build-file conventions and solution sync, without building.
//
// Walks a directory tree (skipping bin, obj, node_modules and every directory whose name starts with a dot), parses
// .csproj, .props, .targets, .slnx and .slnf files and reports findings as "relative/path:line rule message".
// A plain file-based C# app (SDK 10 or later), no NuGet packages.
//
// Usage:  dotnet run --file lint-build-files.cs -- [root]      (root defaults to the current directory)
// Rules:
//   package-version-in-csproj    central package management is on (the nearest Directory.Packages.props above the
//                                project sets ManagePackageVersionsCentrally to true) and a PackageReference has a Version
//   central-property-in-csproj   a csproj sets LangVersion, Nullable, TargetFramework, TargetFrameworks or RootNamespace
//   missing-xml-declaration      a .csproj, .props or .targets file does not start with <?xml
//   project-not-in-solution      (only when a .slnx exists under the root) a csproj that no .slnx lists
//   missing-solution-path        a .slnx Project Path or .slnf projects entry that does not exist, or a .slnf solution path that does not
//   filter-entry-not-in-solution a .slnf entry that its .slnx solution does not list
// Output is sorted and ends with a count line. Exit codes: 0 no findings; 1 findings; 64 usage.

#:property PublishAot=false

using System.Text.Json;
using System.Xml;
using System.Xml.Linq;

return BuildFileLinter.Run(args);

/// <summary>One lint result: a file, a line, a rule id and a message.</summary>
sealed record Finding(string Path, int Line, string Rule, string Message);

/// <summary>Collects the files under a root and applies the six rules.</summary>
static class BuildFileLinter
{
	static readonly string[] s_centralProperties = ["LangVersion", "Nullable", "TargetFramework", "TargetFrameworks", "RootNamespace"];
	static readonly Dictionary<string, bool> s_centralByPackagesFile = [];
	static readonly Dictionary<string, List<(string Raw, string Full, int Line)>> s_solutionProjects = [];

	public static int Run(string[] args)
	{
		string root = Path.GetFullPath(args.Length == 1 ? args[0] : ".");
		if (args.Length > 1 || !Directory.Exists(root))
		{
			Console.Error.WriteLine("usage: lint-build-files.cs [root]  (root must be an existing directory)");
			return 64;
		}

		string[] files = [.. EnumerateFiles(root)];
		string[] csprojs = [.. files.Where(f => Has(f, ".csproj"))];
		string[] slnxFiles = [.. files.Where(f => Has(f, ".slnx"))];
		List<Finding> findings = [];

		foreach (string file in files.Where(f => Has(f, ".csproj", ".props", ".targets")))
		{
			if (!File.ReadAllText(file).StartsWith("<?xml", StringComparison.Ordinal))
			{
				findings.Add(new(file, 1, "missing-xml-declaration", "the file does not start with <?xml version=\"1.0\" encoding=\"utf-8\"?>"));
			}
		}

		foreach (string csproj in csprojs)
		{
			CheckProject(csproj, findings);
		}

		HashSet<string> listed = [];
		foreach (string slnx in slnxFiles)
		{
			foreach ((string raw, string full, int line) in SolutionProjects(slnx))
			{
				listed.Add(full);
				if (!File.Exists(full))
				{
					findings.Add(new(slnx, line, "missing-solution-path", $"Project Path '{raw}' does not exist"));
				}
			}
		}

		if (slnxFiles.Length > 0)
		{
			findings.AddRange(csprojs.Where(p => !listed.Contains(p)).Select(p => new Finding(p, 1, "project-not-in-solution", "the project is not listed in any .slnx under the root")));
		}

		foreach (string slnf in files.Where(f => Has(f, ".slnf")))
		{
			CheckFilter(slnf, findings);
		}

		foreach (Finding finding in findings.OrderBy(f => f.Path, StringComparer.Ordinal).ThenBy(f => f.Line).ThenBy(f => f.Rule, StringComparer.Ordinal))
		{
			Console.WriteLine($"{Path.GetRelativePath(root, finding.Path).Replace('\\', '/')}:{finding.Line} {finding.Rule} {finding.Message}");
		}

		Console.WriteLine($"{findings.Count} finding(s) in {findings.Select(f => f.Path).Distinct().Count()} file(s)");
		return findings.Count == 0 ? 0 : 1;
	}

	static bool Has(string file, params string[] extensions)
	{
		return extensions.Any(e => file.EndsWith(e, StringComparison.OrdinalIgnoreCase));
	}

	static void CheckProject(string csproj, List<Finding> findings)
	{
		XDocument? doc = LoadXml(csproj);
		bool central = doc is not null && UsesCentralPackageVersions(Path.GetDirectoryName(csproj)!);
		foreach (XElement element in doc?.Descendants() ?? [])
		{
			string name = element.Name.LocalName;
			int line = ((IXmlLineInfo)element).LineNumber;
			if (s_centralProperties.Contains(name) && element.Parent?.Name.LocalName == "PropertyGroup")
			{
				findings.Add(new(csproj, line, "central-property-in-csproj", $"{name} is set in the project file; set it in a Directory.Build.props or build/*.props"));
			}
			else if (central && name == "PackageReference" && (element.Attribute("Version") is not null || element.Elements().Any(e => e.Name.LocalName == "Version")))
			{
				string package = element.Attribute("Include")?.Value ?? element.Attribute("Update")?.Value ?? "?";
				findings.Add(new(csproj, line, "package-version-in-csproj", $"PackageReference '{package}' has a Version; keep versions in Directory.Packages.props"));
			}
		}
	}

	static void CheckFilter(string slnf, List<Finding> findings)
	{
		string[] lines = File.ReadAllLines(slnf);
		using JsonDocument json = JsonDocument.Parse(string.Join('\n', lines));
		string dir = Path.GetDirectoryName(slnf)!;
		JsonElement solution = json.RootElement.GetProperty("solution");
		string solutionRaw = solution.GetProperty("path").GetString() ?? "";
		string solutionFull = Path.GetFullPath(Path.Combine(dir, solutionRaw.Replace('\\', '/')));
		if (!File.Exists(solutionFull))
		{
			findings.Add(new(slnf, LineOf(lines, solutionRaw), "missing-solution-path", $"solution path '{solutionRaw}' does not exist"));
			return;
		}

		HashSet<string>? members = solutionFull.EndsWith(".slnx", StringComparison.OrdinalIgnoreCase) ? [.. SolutionProjects(solutionFull).Select(p => p.Full)] : null;
		foreach (JsonElement entry in solution.GetProperty("projects").EnumerateArray())
		{
			string raw = entry.GetString() ?? "";
			string full = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(solutionFull)!, raw.Replace('\\', '/')));
			if (!File.Exists(full))
			{
				findings.Add(new(slnf, LineOf(lines, raw), "missing-solution-path", $"project entry '{raw}' does not exist"));
			}
			else if (members is not null && !members.Contains(full))
			{
				findings.Add(new(slnf, LineOf(lines, raw), "filter-entry-not-in-solution", $"'{raw}' is not listed in {Path.GetFileName(solutionFull)}"));
			}
		}
	}

	/// <summary>The Project Path entries of a .slnx file (raw text, full path, line), parsed once per file.</summary>
	static List<(string Raw, string Full, int Line)> SolutionProjects(string slnx)
	{
		if (!s_solutionProjects.TryGetValue(slnx, out List<(string Raw, string Full, int Line)>? projects))
		{
			projects = [];
			foreach (XElement project in LoadXml(slnx)?.Descendants().Where(e => e.Name.LocalName == "Project" && e.Attribute("Path") is not null) ?? [])
			{
				string raw = project.Attribute("Path")!.Value;
				projects.Add((raw, Path.GetFullPath(Path.Combine(Path.GetDirectoryName(slnx)!, raw.Replace('\\', '/'))), ((IXmlLineInfo)project).LineNumber));
			}

			s_solutionProjects[slnx] = projects;
		}

		return projects;
	}

	/// <summary>True when the nearest Directory.Packages.props above the directory sets ManagePackageVersionsCentrally to true.</summary>
	static bool UsesCentralPackageVersions(string directory)
	{
		for (string? dir = directory; dir is not null; dir = Path.GetDirectoryName(dir))
		{
			string packages = Path.Combine(dir, "Directory.Packages.props");
			if (File.Exists(packages))
			{
				if (!s_centralByPackagesFile.TryGetValue(packages, out bool central))
				{
					central = LoadXml(packages)?.Descendants().Any(e => e.Name.LocalName == "ManagePackageVersionsCentrally" && e.Value.Trim().Equals("true", StringComparison.OrdinalIgnoreCase)) == true;
					s_centralByPackagesFile[packages] = central;
				}

				return central;
			}
		}

		return false;
	}

	static XDocument? LoadXml(string path)
	{
		try
		{
			return XDocument.Load(path, LoadOptions.SetLineInfo);
		}
		catch (XmlException ex)
		{
			Console.Error.WriteLine($"lint-build-files: skipped {path}: {ex.Message}");
			return null;
		}
	}

	/// <summary>Line of the first JSON string equal to the value, or 1. JsonDocument keeps no positions, so the text is searched.</summary>
	static int LineOf(string[] lines, string value)
	{
		string quoted = $"\"{value.Replace("\\", "\\\\", StringComparison.Ordinal)}\"";
		int index = Array.FindIndex(lines, l => l.Contains(quoted, StringComparison.Ordinal));
		return index < 0 ? 1 : index + 1;
	}

	/// <summary>Every file below the directory, skipping bin, obj, node_modules, dot-directories and symbolic links to directories.</summary>
	static IEnumerable<string> EnumerateFiles(string directory)
	{
		foreach (string file in Directory.EnumerateFiles(directory))
		{
			yield return file;
		}

		foreach (string sub in Directory.EnumerateDirectories(directory))
		{
			string name = Path.GetFileName(sub);
			if (name is "bin" or "obj" or "node_modules" || name.StartsWith('.') || File.GetAttributes(sub).HasFlag(FileAttributes.ReparsePoint))
			{
				continue;
			}

			foreach (string file in EnumerateFiles(sub))
			{
				yield return file;
			}
		}
	}
}
