# Trimming Annotations and Warnings

How trim and AOT analysis works, the IL2xxx and IL3xxx warning families, the annotation attributes, feature switches, ILLink configuration and a playbook for fixing each warning class.
Applies to: .NET 8–11 (trim analysis since .NET 6)

## Contents

- [How the analysis works](#how-the-analysis-works)
- [Warning families and common codes](#warning-families-and-common-codes)
- [Annotation attributes](#annotation-attributes)
- [DynamicallyAccessedMembers](#dynamicallyaccessedmembers)
- [RequiresUnreferencedCode, RequiresDynamicCode, RequiresAssemblyFiles](#requiresunreferencedcode-requiresdynamiccode-requiresassemblyfiles)
- [UnconditionalSuppressMessage](#unconditionalsuppressmessage)
- [DynamicDependency](#dynamicdependency)
- [Feature switches and guards](#feature-switches-and-guards)
- [Framework feature switches](#framework-feature-switches)
- [Trimmer configuration](#trimmer-configuration)
- [Fix each warning class](#fix-each-warning-class)
- [Performance notes](#performance-notes)
- [Sources](#sources)

Setup, properties and prerequisites: [overview-and-setup.md](overview-and-setup.md). Source-generator replacements for reflection: [aot-friendly-patterns.md](aot-friendly-patterns.md). Attribute syntax basics: [../language/attributes-and-compiler-features.md](../language/attributes-and-compiler-features.md).

## How the analysis works

- The trimmer (ILLink for `PublishTrimmed`) and the Native AOT compiler (ILC for `PublishAot`) do static reachability analysis from entry points such as `Main`, following direct calls, `typeof(X)`, `new T()` and generic instantiations. Anything not reached is removed (trimming) or never compiled (AOT).
- It cannot see code selected at run time: `Type.GetType(userInput)`, `obj.GetType().GetProperties()`, `Assembly.LoadFrom(path)`, `MakeGenericType` with unknown arguments. Those patterns produce warnings.
- Annotations turn reflection into a contract. `[DynamicallyAccessedMembers]` on a `Type` parameter, field, return value or generic parameter states which members reflection will touch; the analysis then keeps those members on every concrete type that flows into the location. Requirements flow backward from the reflection call to the origin of the `Type`.
- Two analyzers run: a Roslyn analyzer during build and editing (`EnableTrimAnalyzer`, `EnableAotAnalyzer`, `EnableSingleFileAnalyzer`; the trim one covers a subset) and the full analysis at publish, which includes NuGet dependencies. Dependencies that warn are collapsed to one warning per assembly (IL2104 for trim, IL3053 for AOT) unless `TrimmerSingleWarn` is `false`.
- Goal: an app that trims or compiles AOT has zero warnings. If warnings remain, test the trimmed output thoroughly; behavior can change or crash.
- Under `PublishTrimmed`, since .NET 7 (console apps) and .NET 8 (Web SDK) every assembly is trimmed by default (`TrimMode=full`), so app code that relied on reflection over its own types now needs annotations or source generators.

## Warning families and common codes

- `IL2xxx`: trim analysis (ILLink and ILC). `IL3xxx`: AOT (`IL305x`) and single-file (`IL300x`) analysis.
- Roslyn analyzer IDs match the publish-time IDs, so the same code appears in the editor and in `dotnet publish -p:PublishAot=true` output.

| Code | Meaning | Usual fix |
|---|---|---|
| IL2026 | Call to a member marked `[RequiresUnreferencedCode]`; may break when trimmed | Avoid the call, use the trim-safe alternative named in the message, or propagate the attribute |
| IL2046 | `[RequiresUnreferencedCode]` differs between a virtual or interface member and its override or implementation | Make both sides carry or omit the attribute |
| IL2057 | `Type.GetType(string)` with a name the trimmer cannot determine | Pass a constant name or avoid string lookup |
| IL2062 | Value passed to a `[DynamicallyAccessedMembers]` parameter cannot be determined statically | Annotate the source of the value |
| IL2063 | Value returned from a method with an annotated return cannot be determined statically | Annotate what is returned |
| IL2067 | Argument comes from a **parameter** lacking matching annotations | Annotate that parameter |
| IL2070 | The `this` argument of a call comes from a **parameter** lacking annotations | Annotate that parameter |
| IL2072 | Argument comes from a **method return value** lacking annotations | Annotate the return value |
| IL2075 | The `this` argument comes from a **method return value** lacking annotations | Annotate the return value |
| IL2077 | Argument comes from a **field** lacking annotations | Annotate the field |
| IL2087 | Argument comes from a **generic parameter** lacking annotations | Annotate the type parameter |
| IL2091 | **Generic argument** comes from a generic parameter lacking annotations | Annotate the source type parameter |
| IL2104 | Assembly produced trim warnings (collapsed; grouped per assembly) | Set `TrimmerSingleWarn` to `false`, then fix, upgrade or replace the library |
| IL2111 | A method with annotated parameters or return value is accessed through reflection | Avoid reflecting over annotated members |
| IL2121 | `[UnconditionalSuppressMessage]` that suppresses nothing | Remove the stale suppression |
| IL2122 | Type-name string is not assembly-qualified | Qualify the name or avoid the string |
| IL2125 | Referenced assembly lacks `IsTrimmable` metadata (`VerifyReferenceTrimCompatibility`, .NET 10) | Update the library or disable the check |
| IL3000 | `Assembly.Location` (or `CodeBase`) read in a single-file app returns empty | Use `AppContext.BaseDirectory` |
| IL3001 | `Assembly.GetFile(s)` on a single-file assembly throws | Use embedded resources and `GetManifestResourceStream` |
| IL3002 | Call to a member marked `[RequiresAssemblyFiles]` in a single-file app | Use the alternative from the message |
| IL3003 | `[RequiresAssemblyFiles]` differs between a virtual or interface member and its override | Align the attributes |
| IL3050 | Call to a member marked `[RequiresDynamicCode]`; may need code generated at run time | Replace the call, guard it, or propagate the attribute |
| IL3051 | `[RequiresDynamicCode]` differs between a virtual or interface member and its override | Align the attributes |
| IL3053 | Assembly produced AOT warnings (collapsed) | Set `TrimmerSingleWarn` to `false` to see them |
| IL3058 | Referenced assembly lacks `IsAotCompatible` metadata (`VerifyReferenceAotCompatibility`, .NET 10) | Update the library or disable the check |

The IL2067 to IL2091 group is a matrix: source (parameter, method return, field, generic parameter) by target (method argument, `this`, generic argument). Fix the source named in the message.

```csharp
public static class TypeDemo
{
    public static void Show(Type type)
    {
        // IL2070: 'this' argument does not satisfy PublicMethods; parameter 'type' has no annotation.
        foreach (System.Reflection.MethodInfo method in type.GetMethods())
        {
            Console.WriteLine(method.Name);
        }
    }
}
```

## Annotation attributes

| Attribute | Since | Placed on | Meaning |
|---|---|---|---|
| `[RequiresUnreferencedCode(msg)]` | .NET 5 | Method, constructor, class | Incompatible with trimming; callers warn (IL2026) |
| `[RequiresDynamicCode(msg)]` | .NET 7 | Method, constructor, class | Needs run-time code generation; callers warn (IL3050) |
| `[RequiresAssemblyFiles(msg)]` | .NET 6 | Method, constructor, property, event | Needs assembly files on disk (single-file); callers warn (IL3002) |
| `[DynamicallyAccessedMembers(types)]` | .NET 5 | Parameter, field, property, return value, generic parameter, method (`this`) | Members reflection will use |
| `[UnconditionalSuppressMessage]` | .NET 5 | Any code element | Suppression the trimmer and ILC can see |
| `[DynamicDependency]` | .NET 5 | Method, constructor, field, property | Keep other members when this one is kept |
| `[FeatureSwitchDefinition(name)]` | .NET 9 | Static bool property | Property value is replaced by an app-level feature switch |
| `[FeatureGuard(typeof(...))]` | .NET 9 | Static bool property | Property guards code that requires a feature |

- All three `Requires*` attributes take a message and an optional `Url`. Say what is incompatible and name the alternative; a message such as "uses reflection" helps nobody.
- Annotating a method with a `Requires*` attribute silences analysis warnings inside it and creates warnings at every call site, which bubbles the problem up to a public API.

## DynamicallyAccessedMembers

```csharp
public static object? CreateService(
    [DynamicallyAccessedMembers(DynamicallyAccessedMemberTypes.PublicParameterlessConstructor)] Type type)
{
    return Activator.CreateInstance(type);
}

public static void Print<[DynamicallyAccessedMembers(DynamicallyAccessedMemberTypes.PublicMethods)] T>()
{
    foreach (System.Reflection.MethodInfo method in typeof(T).GetMethods())
    {
        Console.WriteLine(method.Name);
    }
}

CreateService(typeof(MyService));   // typeof(X) satisfies the requirement automatically
Print<DateTime>();
```

| Reflection call | Minimum members |
|---|---|
| `Activator.CreateInstance(type)`, parameterless `GetConstructor` | `PublicParameterlessConstructor` |
| `GetConstructors()` | `PublicConstructors` |
| `GetMethod(s)` | `PublicMethods` |
| `GetField(s)` | `PublicFields` |
| `GetProperty` / `GetProperties()` (serialization) | `PublicProperties` |
| `GetEvent(s)` | `PublicEvents` |

- Other values exist (`NonPublic*` variants, `PublicNestedTypes`, `Interfaces`). Choose the narrowest set.
- `DynamicallyAccessedMemberTypes.All` keeps every member of the type and its nested types (not types reachable through property types). It inflates the output and makes preserved members reachable, so their own warnings become unfixable. Avoid it.
- Annotate the whole chain: reflection call, then parameter, then field, then generic parameter, up to the `typeof` or generic argument that supplies the concrete type. A warning that survives an annotation means the chain has a gap.
- Annotations on a field or property also check assignments: storing an unannotated `Type` warns.
- Do not annotate virtual or interface methods unless you must: every override then needs the same annotation.
- Avoid unanalyzable reflection in static constructors; the warning then attaches to every member of the class.
- Prefer a generic constraint over reflection: `T Create<T>() where T : new()` needs no annotation.

## RequiresUnreferencedCode, RequiresDynamicCode, RequiresAssemblyFiles

```csharp
public sealed class PluginLoader
{
    private const string PLUGIN_MESSAGE =
        "Loading plug-ins by name is not compatible with trimming. Register plug-ins at compile time instead.";

    [RequiresUnreferencedCode(PLUGIN_MESSAGE)]
    public object? LoadByName(string typeName)
    {
        Type? type = Type.GetType(typeName);
        return type is null ? null : Activator.CreateInstance(type);
    }

    [RequiresUnreferencedCode(PLUGIN_MESSAGE)]
    public object? Load(string name)
    {
        return LoadByName(name);   // no warning: this method carries the attribute too
    }
}
```

- Use `[RequiresUnreferencedCode]` for dynamic type loading by string, `Assembly.LoadFrom`, `System.Reflection.Emit`, `dynamic` and reflection too complex to annotate.
- Use `[RequiresDynamicCode]` for `MakeGenericType` over unknown types, Reflection.Emit and similar. Few workarounds exist: avoid the call under AOT, bubble the attribute up, or guard it (below).
- Share one message constant so propagated attributes stay consistent.
- A virtual or interface member and its overrides must agree on each attribute (IL2046, IL3051, IL3003).
- Some `[RequiresDynamicCode]` APIs do not warn in recognized patterns: [aot-friendly-patterns.md](aot-friendly-patterns.md#intrinsic-patterns-that-do-not-warn).

## UnconditionalSuppressMessage

```csharp
public sealed class TypeRegistry
{
    private readonly Type[] _types = [typeof(OrderHandler), typeof(PaymentHandler)];

    [UnconditionalSuppressMessage(
        "Trimming",
        "IL2026:RequiresUnreferencedCode",
        Justification = "Only types registered through the annotated registration method are stored.")]
    public object? Create(int index)
    {
        return Activator.CreateInstance(_types[index]);
    }
}
```

- `[UnconditionalSuppressMessage]` is persisted in IL and honored by ILLink and ILC. `[SuppressMessage]` and `#pragma warning disable` are source-only and have no effect on trim or AOT warnings.
- Categories seen in the documentation: `"Trimming"` and `"ReflectionAnalysis"` for IL2xxx, `"Aot"` for IL3xxx. Always add `Justification`.
- Suppress only with proof: annotations or code that guarantee the reflected-on members are preserved as visible reflection targets. "The app already calls that property" is not proof: members that are not visible reflection targets can be inlined, renamed or removed (Native AOT already removes them).
- Minimize scope: extract the single call into a local function and attach the attribute there, with the justification next to the call.
- IL2121 reports suppressions that no longer match a warning; delete them.
- Use a feature check (`RuntimeFeature.IsDynamicCodeSupported`) as the proof when the call is unreachable under AOT.

## DynamicDependency

```csharp
[DynamicDependency("Helper", typeof(ExternalHelper))]
public static void RunHelper()
{
    System.Reflection.MethodInfo? helper = typeof(ExternalHelper).GetMethod("Helper");
    helper?.Invoke(null, null);
}
```

- `[DynamicDependency]` keeps the named members whenever the annotated member is kept. It does not silence warnings; pair it with `[UnconditionalSuppressMessage]` when the warning is a false positive.
- Strings use the documentation-comment ID format without the member prefix (`"MyMethod(System.String)"`); omit the parameter list to keep every overload of that name. Overloads accept a `Type`, or type and assembly name strings, or `DynamicallyAccessedMemberTypes`.
- Last resort: prefer `[DynamicallyAccessedMembers]` or `[RequiresUnreferencedCode]`.

## Feature switches and guards

`.NET 9` adds two attributes for code that is only valid when a feature exists.

```csharp
public static class Report
{
    [FeatureGuard(typeof(RequiresDynamicCodeAttribute))]
    internal static bool IsDynamicSupported => RuntimeFeature.IsDynamicCodeSupported;

    [FeatureSwitchDefinition("MyApp.Features.Export")]
    internal static bool IsExportEnabled =>
        AppContext.TryGetSwitch("MyApp.Features.Export", out bool isEnabled) ? isEnabled : true;

    public static void Write()
    {
        if (IsDynamicSupported)
        {
            WriteWithEmit();   // no IL3050 here, and the code is removed from AOT output
        }

        if (IsExportEnabled)
        {
            Export();
        }
    }

    [RequiresDynamicCode("Uses run-time code generation.")]
    private static void WriteWithEmit()
    {
    }

    private static void Export()
    {
    }
}
```

```xml
<ItemGroup>
  <RuntimeHostConfigurationOption Include="MyApp.Features.Export" Value="false" Trim="true" />
</ItemGroup>
```

- `[FeatureGuard(typeof(RequiresDynamicCodeAttribute))]` tells analyzers that a call guarded by the property needs no IL3050; ILLink and ILC also remove the guarded branch when the feature is off. `[FeatureSwitchDefinition]` ties a property to a feature switch whose value comes from the app; trimming substitutes the value.
- `RuntimeFeature.IsDynamicCodeSupported` is `false` under Native AOT, which makes it the standard guard for code paths that need `Reflection.Emit` or `Expression.Compile`.
- Supported guard shapes: `if`/`else`, negation, comparison with `true` or `false`, `is true` patterns, short-circuit `&&` and `||`, ternary, early `return` or `throw`. Avoid feature checks inside `async` methods and iterators (state machines can prevent branch removal) and avoid mixing the check with other conditions in one `if`.
- Feature switch values are app-wide; a library cannot force them. Prefer APIs that trim naturally and reserve switches for features that must be removable.

## Framework feature switches

MSBuild properties that flow into `runtimeconfig.json` and let the trimmer drop framework code.

| Property | Effect when set as shown |
|---|---|
| `InvariantGlobalization` = `true` | Removes globalization code and data |
| `UseSystemResourceKeys` = `true` | Strips `System.*` exception messages to resource keys |
| `EventSourceSupport` = `false` | Removes EventSource code |
| `MetricsSupport` = `false` | Removes `System.Diagnostics.Metrics` instrumentation |
| `DebuggerSupport` = `false` | Removes debugger-enabling code and symbols |
| `StackTraceSupport` = `false` (.NET 8) | Removes stack-trace generation |
| `HttpActivityPropagationSupport` = `false` | Removes `System.Net.Http` diagnostics code |
| `Http3Support` = `false` (.NET 10) | Removes HTTP/3 code |
| `XmlResolverIsNetworkingEnabledByDefault` = `false` (.NET 8) | Only file-system URLs resolve in `System.Xml` |
| `EnableUnsafeBinaryFormatterSerialization` = `false` | Removes BinaryFormatter support |
| `EnableUnsafeUTF7Encoding` = `false` | Removes UTF-7 code |
| `MetadataUpdaterSupport` = `false` | Removes hot-reload logic |
| `UseSizeOptimizedLinq` = `true` (.NET 10) | Smaller LINQ; default with `PublishAot` |

- Trimming turns off features that need non-statically-referenced code by default: `BuiltInComInteropSupport`, `CustomResourceTypesSupport`, `EnableCppCLIHostActivation`, `StartupHookSupport`. Re-enabling them risks breaking trimmed apps.

## Trimmer configuration

```xml
<PropertyGroup>
  <PublishTrimmed>true</PublishTrimmed>
  <TrimMode>full</TrimMode>
  <TrimmerSingleWarn>false</TrimmerSingleWarn>
</PropertyGroup>

<ItemGroup>
  <TrimmerRootAssembly Include="MyLibrary" />
  <TrimmerRootDescriptor Include="Roots.xml" />
</ItemGroup>
```

```xml
<linker>
  <assembly fullname="MyLibrary">
    <type fullname="MyLibrary.Plugins.DefaultPlugin" preserve="all" />
  </assembly>
</linker>
```

- `TrimmerRootAssembly` roots a whole assembly so every code path from it is analyzed; it is the standard way to test a library with a trimming test app.
- `TrimmerRootDescriptor` points to an XML descriptor that preserves specific types or members (`preserve="all"`, `"fields"`, `"methods"`, `"nothing"`). A descriptor named `ILLink.Descriptors.xml` can instead be embedded as a resource with that logical name. Substitutions (`ILLink.Substitutions.xml`) and attribute injection (`ILLink.LinkAttributes.xml`) embed the same way.
- Descriptors and roots are a last resort; annotations travel with the code, descriptors do not.
- `TrimMode`: `full` (all assemblies) or `partial` (only trimmable assemblies; opt one in with `<TrimmableAssembly Include="Name" />`). `partial` is the pre-.NET 7 behavior; use it only as a temporary escape hatch.
- Suppress warning IDs with the normal `NoWarn`, `WarningsAsErrors`, `WarningsNotAsErrors`, `TreatWarningsAsErrors`; `ILLinkTreatWarningsAsErrors` controls trim warnings independently. `TrimmerRemoveSymbols` strips all symbols.

## Fix each warning class

Order of preference: eliminate reflection, annotate, mark incompatible, suppress with proof.

1. **IL2026 and IL3050 (call to an annotated API).** Replace with a source-generated or generic alternative; otherwise propagate the same `Requires*` attribute upward until a public API carries it; guard with `RuntimeFeature.IsDynamicCodeSupported` plus `[FeatureGuard]` for optional paths; suppress only when you can prove the code is unreachable or its targets are preserved.
2. **IL2062, IL2063, IL2067 to IL2091 (annotation flow).** Start at the reflection call, annotate the parameter, then every field, return value and generic parameter on the path back to the `typeof`. Use the narrowest `DynamicallyAccessedMemberTypes`.
3. **IL2057 and IL2122 (string type names).** Use `typeof(X)`, a generic parameter or a compile-time registry. If the name must stay dynamic, mark the method `[RequiresUnreferencedCode]`.
4. **IL2046, IL3003, IL3051 (virtual mismatch).** Put the same attribute on the base member, every override and every interface implementation, or remove it from all.
5. **IL2104 and IL3053 (third-party assembly).** Set `TrimmerSingleWarn` to `false` to see the underlying warnings, then upgrade, replace the package (for example Newtonsoft.Json with source-generated System.Text.Json), or remove the feature that uses it.
6. **IL3000 to IL3002 (single-file).** `AppContext.BaseDirectory` instead of `Assembly.Location`; embedded resources instead of loose files.
7. **IL2111 (reflecting over annotated members).** Reference the member directly or through a delegate instead of by name.
8. **IL2125, IL3058 (unannotated reference).** Update the dependency or disable `VerifyReference*Compatibility` once you have verified the dependency yourself.
9. **Plug-in and assembly-loading patterns** are fundamentally incompatible: replace with compile-time registration (source generators, explicit registrations).
10. Publish again after each fix: the Roslyn analyzer can be clean while publish still warns about dependencies.

## Performance notes

- Narrow annotations are a size lever: `All` keeps far more than `PublicMethods`, and every kept member can pull more code in.
- Feature switches (`InvariantGlobalization`, `EventSourceSupport`, `UseSystemResourceKeys`, `StackTraceSupport`) remove framework code and data; weigh the lost diagnostics.
- `TrimMode=full` produces the smallest output; `partial` leaves non-trimmable assemblies whole.
- `TrimmerRemoveSymbols=true` shrinks output but removes debuggability.
- Replacing reflection with generators moves work from startup to compile time; see the startup notes in [aot-friendly-patterns.md](aot-friendly-patterns.md).
- `[RequiresUnreferencedCode]` code paths stay in the output if reachable: keep them out of hot startup paths.
- Obsolete: do not plan around `BinaryFormatter`; it always throws in current .NET.

## Sources

- [Understanding trim analysis](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-concepts)
- [Fixing trim warnings](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/fixing-warnings)
- [Prepare .NET libraries for trimming](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/prepare-libraries-for-trimming)
- [Trimming options](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-options)
- [Known trimming incompatibilities](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/incompatibilities)
- [Introduction to AOT warnings](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/fixing-warnings)
- [IL3050](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/warnings/il3050), [IL3051](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/warnings/il3051), [IL3053](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/warnings/il3053), [IL3058](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/warnings/il3058)
- [IL3000 (single-file)](https://learn.microsoft.com/en-us/dotnet/core/deploying/single-file/warnings/il3000)
- [IL2104](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trim-warnings/il2104)
- [ILLink warning codes](https://github.com/dotnet/runtime/blob/main/docs/tools/illink/error-codes.md)
- [ILLink data formats (descriptors, substitutions)](https://github.com/dotnet/runtime/blob/main/docs/tools/illink/data-formats.md)
- [Feature checks design](https://github.com/dotnet/runtime/blob/main/docs/design/tools/illink/feature-checks.md)
- [FeatureGuardAttribute](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.codeanalysis.featureguardattribute)
- [FeatureSwitchDefinitionAttribute](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.codeanalysis.featureswitchdefinitionattribute)
- [RequiresDynamicCodeAttribute](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.codeanalysis.requiresdynamiccodeattribute)
- [RequiresAssemblyFilesAttribute](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.codeanalysis.requiresassemblyfilesattribute)
- [RuntimeFeature.IsDynamicCodeSupported](https://learn.microsoft.com/en-us/dotnet/api/system.runtime.compilerservices.runtimefeature.isdynamiccodesupported)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
