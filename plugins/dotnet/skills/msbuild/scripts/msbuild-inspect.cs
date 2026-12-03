// msbuild-inspect.cs - answer "where does this value come from" and "what is imported" for one project.
//
// Evaluation only, it never builds: every query is a "dotnet msbuild <project>" call with -getProperty, -getItem or
// -pp (preprocess). A plain file-based C# app (SDK 10 or later), no NuGet packages.
//
// Usage:  dotnet run --file msbuild-inspect.cs -- <project.csproj> imports
//         dotnet run --file msbuild-inspect.cs -- <project.csproj> origin <Property>
//         dotnet run --file msbuild-inspect.cs -- <project.csproj> props <A,B,...>
//         dotnet run --file msbuild-inspect.cs -- <project.csproj> items <ItemType>
// imports: every file the evaluation imported, in order, indented by import depth.
// origin:  every assignment of the property, in evaluation order, with file, line, Condition and value; then the final
//          value. Lines come from the source files, so a property set by a generated or edited file may show "?".
// props:   "Name = value" for each property.  items: each item's Identity, custom metadata count and defining file.
// Exit codes: 0 ok; 1 MSBuild failed; 64 usage.

#:property PublishAot=false

using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Xml.Linq;

return Inspector.Run(args);

/// <summary>Runs the evaluation queries and formats their results.</summary>
static class Inspector
{
	const string USAGE = "usage: msbuild-inspect.cs <project.csproj> imports | origin <Property> | props <A,B,...> | items <ItemType>";
	static readonly string[] s_builtInMetadata =
	[
		"Identity", "FullPath", "RootDir", "Filename", "Extension", "RelativeDir", "Directory", "RecursiveDir", "ModifiedTime",
		"CreatedTime", "AccessedTime", "DefiningProjectFullPath", "DefiningProjectDirectory", "DefiningProjectName", "DefiningProjectExtension",
	];

	public static int Run(string[] args)
	{
		if (args.Length < 2 || !File.Exists(args[0]))
		{
			Console.Error.WriteLine($"msbuild-inspect: need an existing project file and a command\n{USAGE}");
			return 64;
		}

		string project = args[0];
		string argument = args.Length == 3 ? args[2] : "";
		return (args[1], args.Length) switch
		{
			("imports", 2) => Imports(project),
			("origin", 3) => Origin(project, argument),
			("props", 3) => Props(project, argument.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)),
			("items", 3) => Items(project, argument),
			_ => Usage(),
		};
	}

	static int Usage()
	{
		Console.Error.WriteLine(USAGE);
		return 64;
	}

	static int Props(string project, string[] names)
	{
		if (names.Length == 0 || !Msbuild(project, names.Select(n => $"-getProperty:{n}"), out string output))
		{
			return names.Length == 0 ? Usage() : 1;
		}

		if (names.Length == 1)
		{
			Console.WriteLine($"{names[0]} = {output.Trim()}");
			return 0;
		}

		using JsonDocument json = JsonDocument.Parse(output[output.IndexOf('{')..]);
		foreach (JsonProperty property in json.RootElement.GetProperty("Properties").EnumerateObject())
		{
			Console.WriteLine($"{property.Name} = {property.Value.GetString()}");
		}

		return 0;
	}

	static int Items(string project, string itemType)
	{
		if (!Msbuild(project, [$"-getItem:{itemType}"], out string output))
		{
			return 1;
		}

		using JsonDocument json = JsonDocument.Parse(output[output.IndexOf('{')..]);
		if (!json.RootElement.GetProperty("Items").TryGetProperty(itemType, out JsonElement items))
		{
			Console.WriteLine($"no {itemType} items");
			return 0;
		}

		foreach (JsonElement item in items.EnumerateArray())
		{
			int custom = item.EnumerateObject().Count(p => !s_builtInMetadata.Contains(p.Name));
			string definedIn = item.TryGetProperty("DefiningProjectName", out JsonElement name) ? $"{name.GetString()}{item.GetProperty("DefiningProjectExtension").GetString()}" : "?";
			Console.WriteLine($"{item.GetProperty("Identity").GetString()}  ({custom} metadata, defined in {definedIn})");
		}

		return 0;
	}

	static int Imports(string project)
	{
		if (!Preprocess(project, out XDocument doc))
		{
			return 1;
		}

		Walk(doc, (path, depth) => Console.WriteLine($"{new string(' ', 2 * depth)}{Display(path)}"), (_, _) => { });
		return 0;
	}

	static int Origin(string project, string property)
	{
		if (!Preprocess(project, out XDocument doc))
		{
			return 1;
		}

		Dictionary<string, int> seenInFile = [];
		int assignments = 0;
		Walk(doc, (path, _) => seenInFile.Remove(path), (element, file) =>
		{
			if (element.Name.LocalName == property)
			{
				// Count every element of that name, so the Nth one in the preprocessed file is the Nth in the source file.
				seenInFile[file] = seenInFile.GetValueOrDefault(file) + 1;
				if (element.Parent?.Name.LocalName == "PropertyGroup")
				{
					string?[] conditions = [element.Parent.Attribute("Condition")?.Value, element.Attribute("Condition")?.Value];
					string condition = string.Join(" AND ", conditions.Where(c => c is not null));
					Console.WriteLine($"{Display(file)}:{LineOf(file, property, seenInFile[file])}");
					Console.WriteLine($"  Condition: {(condition.Length == 0 ? "(none)" : condition)}");
					Console.WriteLine($"  Value:     {element.Value}");
					assignments++;
				}
			}
		});

		Console.WriteLine(assignments == 0 ? $"No assignment of {property} in the imported files." : $"{assignments} assignment(s) in evaluation order; each Condition decides whether it applied.");
		if (!Msbuild(project, [$"-getProperty:{property}"], out string value))
		{
			return 1;
		}

		Console.WriteLine($"Final value: {property} = {value.Trim()}");
		return 0;
	}

	/// <summary>Line of the Nth "&lt;Name" element start in a file, ignoring comments; "?" when it cannot be found.</summary>
	static string LineOf(string file, string name, int occurrence)
	{
		// Blank each comment but keep its line breaks, so offsets still map to the right line.
		string text = Regex.Replace(File.ReadAllText(file), "<!--.*?-->", m => Regex.Replace(m.Value, "[^\n]", ""), RegexOptions.Singleline);
		MatchCollection starts = Regex.Matches(text, $@"<{Regex.Escape(name)}(?=[\s/>])");
		return occurrence <= starts.Count ? (text[..starts[occurrence - 1].Index].Count(c => c == '\n') + 1).ToString() : "?";
	}

	/// <summary>Writes the preprocessed project (dotnet msbuild -pp) to a temp file and loads it.</summary>
	static bool Preprocess(string project, out XDocument doc)
	{
		string temp = Path.GetTempFileName();
		try
		{
			bool ok = Msbuild(project, [$"-pp:{temp}"], out _);
			doc = ok ? XDocument.Load(temp) : new XDocument();
			return ok;
		}
		finally
		{
			File.Delete(temp);
		}
	}

	/// <summary>
	/// Walks the preprocessed project in document order. MSBuild marks the start of each imported file with a banner comment
	/// (a line of "=", the Import element, the file path, a line of "=") and its end with the same banner around "&lt;/Import&gt;",
	/// so a stack of banner paths names the file each element came from. The first banner is the project itself.
	/// </summary>
	static void Walk(XDocument doc, Action<string, int> onImport, Action<XElement, string> onElement)
	{
		Stack<string> files = [];
		foreach (XNode node in doc.DescendantNodes())
		{
			string[] lines = node is XComment comment ? comment.Value.Split('\n', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries) : [];
			if (lines.Length >= 3 && lines[0].StartsWith("====", StringComparison.Ordinal) && lines[^1].StartsWith("====", StringComparison.Ordinal) && File.Exists(lines[^2]))
			{
				if (lines[1] == "</Import>" && files.Count > 0)
				{
					files.Pop();
				}
				else
				{
					onImport(lines[^2], files.Count);
					files.Push(lines[^2]);
				}
			}
			else if (node is XElement element && files.Count > 0)
			{
				onElement(element, files.Peek());
			}
		}
	}

	/// <summary>The path relative to the current directory when it lies below it, else the full path.</summary>
	static string Display(string path)
	{
		string relative = Path.GetRelativePath(Environment.CurrentDirectory, path);
		return relative.StartsWith("..", StringComparison.Ordinal) ? path : relative;
	}

	/// <summary>Runs "dotnet msbuild &lt;project&gt; ..." and returns its stdout; failures print MSBuild's output and return false.</summary>
	static bool Msbuild(string project, IEnumerable<string> arguments, out string output)
	{
		ProcessStartInfo psi = new("dotnet", ["msbuild", project, "-nologo", "-nodeReuse:false", .. arguments])
		{
			UseShellExecute = false,
			RedirectStandardOutput = true,
			RedirectStandardError = true,
		};
		using Process process = Process.Start(psi) ?? throw new InvalidOperationException("cannot start dotnet");
		Task<string> error = process.StandardError.ReadToEndAsync();
		output = process.StandardOutput.ReadToEnd();
		process.WaitForExit();
		if (process.ExitCode != 0)
		{
			Console.Error.WriteLine($"msbuild-inspect: dotnet msbuild failed with exit code {process.ExitCode}\n{output}{error.Result}");
		}

		return process.ExitCode == 0;
	}
}
