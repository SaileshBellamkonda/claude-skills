# AOT-Friendly Patterns

Replacing reflection with source generators and static code, DI and enum patterns that stay trim and AOT safe, constructs to avoid, and how to test AOT compatibility.
Applies to: .NET 8–11 (generator items tagged where older)

## Contents

- [Replacement table](#replacement-table)
- [System.Text.Json source generation](#systemtextjson-source-generation)
- [Logging and Regex generators](#logging-and-regex-generators)
- [Configuration binding and options validation](#configuration-binding-and-options-validation)
- [Interop generators](#interop-generators)
- [ASP.NET Core generators](#aspnet-core-generators)
- [Dependency injection](#dependency-injection)
- [Enums and generics](#enums-and-generics)
- [Intrinsic patterns that do not warn](#intrinsic-patterns-that-do-not-warn)
- [Constructs to avoid](#constructs-to-avoid)
- [typeof and DynamicallyAccessedMembers flow](#typeof-and-dynamicallyaccessedmembers-flow)
- [Testing AOT compatibility](#testing-aot-compatibility)
- [Performance notes](#performance-notes)
- [Sources](#sources)

Warning meanings and annotation syntax: [trimming-annotations-and-warnings.md](trimming-annotations-and-warnings.md). Setup and limits: [overview-and-setup.md](overview-and-setup.md).

## Replacement table

| Reflection-based pattern | AOT-safe replacement | Since |
|---|---|---|
| `JsonSerializer.Serialize(obj)` with no metadata | `JsonSerializerContext` with `[JsonSerializable]` | .NET 6 |
| `logger.LogInformation("...{X}", x)` in hot paths | `[LoggerMessage]` partial methods | .NET 6 |
| `new Regex(pattern)` or `RegexOptions.Compiled` | `[GeneratedRegex]` | .NET 7 |
| `Bind`, `Get<T>`, `Configure<T>(section)` through reflection | Configuration binding generator | .NET 8 |
| DataAnnotations validation via reflection | `[OptionsValidator]` | .NET 8 |
| `DllImport` with non-blittable marshalling | `[LibraryImport]` | .NET 7 |
| `ComImport` | `[GeneratedComInterface]` | .NET 8 |
| Minimal API handlers compiled at start-up | Request Delegate Generator | .NET 8 |
| Reflection-based form and Minimal API validation | `AddValidation` source generator | .NET 10 |
| `Activator.CreateInstance(Type)` | `new T()` constraint or a factory delegate | any |
| `Type.GetType(name)` plug-in lookup | `Dictionary<string, Func<T>>` registry | any |
| Assembly scanning for handlers | Explicit registrations or a generated registration list | any |
| `Enum.GetValues(typeof(T))` | `Enum.GetValues<T>()` | .NET 5 |
| Newtonsoft.Json | Source-generated System.Text.Json | any |

## System.Text.Json source generation

Full options, polymorphism and contracts: [../runtime/json-serialization.md](../runtime/json-serialization.md).

```csharp
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Shop.Serialization;

public sealed record OrderDto(int Id, string Customer, decimal Total);

[JsonSourceGenerationOptions(JsonSerializerDefaults.Web)]
[JsonSerializable(typeof(OrderDto))]
[JsonSerializable(typeof(List<OrderDto>))]
internal partial class AppJsonContext : JsonSerializerContext
{
}

public static class OrderJson
{
    public static string Write(OrderDto order)
    {
        return JsonSerializer.Serialize(order, AppJsonContext.Default.OrderDto);
    }

    public static OrderDto? Read(string json)
    {
        return JsonSerializer.Deserialize(json, AppJsonContext.Default.OrderDto);
    }
}
```

- Register every root type and every generic instantiation (`List<OrderDto>`, `Dictionary<string, OrderDto>`); nested property types are discovered.
- Always pass the `JsonTypeInfo<T>` or the context. A call without it falls back to reflection, which throws under AOT. `PublishAot` sets `JsonSerializerIsReflectionEnabledByDefault` to `false`, so a missed registration fails fast at run time instead of silently using reflection.
- Combine contexts with `JsonTypeInfoResolver.Combine(...)`; in ASP.NET Core, insert the context into `TypeInfoResolverChain` ([aspnetcore-and-hosting-aot.md](aspnetcore-and-hosting-aot.md#json-source-generation)).
- Reflection-based serializers (Newtonsoft.Json, `XmlSerializer`-style legacy serializers, BinaryFormatter) are the standard trimming incompatibilities; migrate to source-generated System.Text.Json or another generator-based library.

## Logging and Regex generators

```csharp
using System.Text.RegularExpressions;
using Microsoft.Extensions.Logging;

namespace Shop.Orders;

public sealed partial class OrderService(ILogger<OrderService> logger)
{
    public void Accept(int orderId, string code)
    {
        if (!OrderCodePattern().IsMatch(code))
        {
            LogRejected(orderId, code);
            return;
        }

        LogAccepted(orderId);
    }

    [GeneratedRegex("^[A-Z]{3}-[0-9]{4}$", RegexOptions.CultureInvariant)]
    private static partial Regex OrderCodePattern();

    [LoggerMessage(EventId = 1001, Level = LogLevel.Information, Message = "Order {OrderId} accepted")]
    private partial void LogAccepted(int orderId);

    [LoggerMessage(EventId = 1002, Level = LogLevel.Warning, Message = "Order {OrderId} rejected: bad code {Code}")]
    private partial void LogRejected(int orderId, string code);
}
```

- `[LoggerMessage]` (.NET 6): compile-time templates, no per-call template parsing or boxing; details in [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator).
- `[GeneratedRegex]` (.NET 7): the matcher is emitted as C# at build time, so no run-time construction or IL emission; avoid `RegexOptions.Compiled`, which emits IL at run time. See [../runtime/text-strings-regex-globalization.md](../runtime/text-strings-regex-globalization.md).
- The containing type and each method must be `partial`; nested containing types must be partial too.

## Configuration binding and options validation

Hosting, options and the binder are covered in [../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md#binding-and-source-generation).

```xml
<PropertyGroup>
  <EnableConfigurationBindingGenerator>true</EnableConfigurationBindingGenerator>
</PropertyGroup>
```

```csharp
using System.ComponentModel.DataAnnotations;
using Microsoft.Extensions.Options;

namespace Shop.Mail;

public sealed class MailOptions
{
    public const string SECTION_NAME = "Mail";

    [Required]
    public string Host { get; set; } = string.Empty;

    [Range(1, 65535)]
    public int Port { get; set; } = 25;
}

[OptionsValidator]
public sealed partial class MailOptionsValidator : IValidateOptions<MailOptions>
{
}
```

```csharp
builder.Services.AddSingleton<IValidateOptions<MailOptions>, MailOptionsValidator>();
builder.Services.AddOptionsWithValidateOnStart<MailOptions>()
    .Bind(builder.Configuration.GetSection(MailOptions.SECTION_NAME));
```

- The binding generator (.NET 8) rewrites `Bind`, `Get<T>` and `Configure<T>(section)` calls at compile time; opt in with the property above and set it explicitly rather than relying on SDK defaults; with `PublishAot` on and the property `false`, reflection-based binding raises IL2026.
- It needs types visible at the call site: binding through `object` or `Type` still needs reflection, and `TypeConverter`-based conversions of custom types are not applied.
- `[OptionsValidator]` (.NET 8) emits validation for `[Required]`, `[Range]` and related attributes at compile time. The reflection-based `ValidateDataAnnotations()` path is not AOT-safe; `ValidationContext` gained an AOT-safe constructor in .NET 10.
- Add `[ValidateObjectMembers]` and `[ValidateEnumeratedItems]` for nested objects and collections.

## Interop generators

- `[LibraryImport]` (.NET 7) generates the marshalling stub at build time; it replaces `DllImport` wherever the signature needs marshalling. `[GeneratedComInterface]` and `[GeneratedComClass]` (.NET 8) replace built-in COM, which Native AOT does not support.
- `[assembly: DisableRuntimeMarshalling]` (.NET 7) keeps interop signatures blittable.
- Declare the class `partial` and the method `static partial`, for example `[LibraryImport("nativelib", StringMarshalling = StringMarshalling.Utf8)] internal static partial int Open(string path);`.
- Details, struct layout and callbacks: [../runtime/interop-native.md](../runtime/interop-native.md#libraryimport).

## ASP.NET Core generators

- The Request Delegate Generator compiles `MapGet`, `MapPost` and the other `Map*` handlers to request delegates at build time; it turns on automatically with `PublishAot` or `PublishTrimmed`. Setup and the compatibility table: [aspnetcore-and-hosting-aot.md](aspnetcore-and-hosting-aot.md).
- `.NET 10`: `AddValidation` uses a source generator that finds validatable types only in the assembly that calls it; call it from the assembly that defines the endpoints and models.
- Minimal API handler details: [../aspnetcore/minimal-apis.md](../aspnetcore/minimal-apis.md).

## Dependency injection

- Register with explicit generic calls: `services.AddSingleton<IOrderRepository, SqlOrderRepository>()` keeps the implementation visible to the analysis. `Type`-based overloads with runtime-computed types are the unsafe form.
- Do not scan assemblies for handlers (`assembly.GetTypes()` then `Activator.CreateInstance`). Write an explicit `AddHandlers(this IServiceCollection services)` extension, or generate the list with a source generator.
- Open generic registrations are closed at run time through `MakeGenericType`; when the type argument is a value type, native code for that instantiation may not exist. Register the closed type explicitly (`AddTransient<IHandler<CreateOrder>, CreateOrderHandler>()`) or use a factory lambda.
- Factory lambdas (`services.AddSingleton<IClock>(static _ => new SystemClock())`) are analyzable and AOT-safe.
- Hosted services registered with `AddHostedService<T>()` are plain generic calls and need no special handling ([aspnetcore-and-hosting-aot.md](aspnetcore-and-hosting-aot.md#worker-services)).
- Third-party containers that resolve through reflection or `MakeGenericType` need their own AOT documentation; verify before adopting. See also [../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md#dependency-injection).

## Enums and generics

```csharp
DayOfWeek[] days = Enum.GetValues<DayOfWeek>();
string[] names = Enum.GetNames<DayOfWeek>();
DayOfWeek parsed = Enum.Parse<DayOfWeek>("Monday");

public static T Create<T>()
    where T : new()
{
    return new T();
}
```

- Use the generic `Enum.GetValues<TEnum>()` and `Enum.GetNames<TEnum>()` (.NET 5+). The non-generic `Enum.GetValues(Type)` is fine only when the concrete enum type is visible in the same method body.
- Prefer generics with constraints (`where T : new()`) over `Activator.CreateInstance(Type)`.
- Replace string-keyed type lookup with a registry of factories:

```csharp
private static readonly Dictionary<string, Func<IPlugin>> _factories = new()
{
    ["csv"] = static () => new CsvPlugin(),
    ["json"] = static () => new JsonPlugin(),
};

IPlugin plugin = _factories[name]();   // use TryGetValue and an ArgumentException for unknown names
```

## Intrinsic patterns that do not warn

Some `[RequiresDynamicCode]` APIs are understood by the compiler in specific forms and do not raise IL3050.

| API | No warning when |
|---|---|
| `Enum.GetValues(Type)` | The concrete enum type is statically visible in the calling method (`typeof(AttributeTargets)`); `typeof(T)` or an unknown `Type` warns |
| `Marshal.SizeOf(Type)`, `PtrToStructure`, `OffsetOf`, `DestroyStructure`, `GetDelegateForFunctionPointer` | The concrete type is statically visible in the calling method |
| `Type.MakeGenericType(Type[])` (.NET 9) | The generic type definition and all arguments are statically visible (a generic parameter `T` counts), or every type parameter is constrained to `class` |
| `MethodInfo.MakeGenericMethod(Type[])` (.NET 9) | The generic method definition and all arguments are statically visible, or every type parameter is constrained to `class` |

For example `typeof(List<>).MakeGenericType(typeof(int))` is clean on .NET 9 and later, while `typeof(List<>).MakeGenericType(someType)` with a run-time `someType` raises IL3050.

## Constructs to avoid

| Construct | Why | Instead |
|---|---|---|
| `Type.GetType(string)` with dynamic names | Target unknown (IL2057) | Registry, `typeof`, generics |
| `Activator.CreateInstance(Type)` unannotated | Constructor may be trimmed | Generic `new()`, factory delegates, or annotate with `PublicParameterlessConstructor` |
| `MakeGenericType`, `MakeGenericMethod` with unknown arguments | Native instantiation may be missing (IL3050) | Closed generics known at compile time |
| `dynamic` | Run-time binder and dynamic code | Interfaces, generics, source generators |
| `Expression.Compile()` | Expression trees run interpreted under AOT: works, but slower | Source-generated mappers or plain delegates |
| `System.Reflection.Emit`, `Assembly.LoadFile` and `LoadFrom` | Not supported | Compile-time composition |
| Assembly scanning (`GetTypes`, `GetExportedTypes`) | Unbounded reflection | Explicit lists or generators |
| Reflection in static constructors | One warning taints every member of the class | Move reflection into an annotated method |
| Reflection-based serializers | Cannot be analyzed | Source-generated serializers |
| `Assembly.Location`, loose files next to a single-file binary | Empty path in single-file apps | `AppContext.BaseDirectory`, embedded resources |

## typeof and DynamicallyAccessedMembers flow

When reflection is unavoidable and the types are known at compile time, annotate and let `typeof` satisfy the contract.

```csharp
using System.Diagnostics.CodeAnalysis;

public sealed class EntityFactory
{
    [DynamicallyAccessedMembers(DynamicallyAccessedMemberTypes.PublicParameterlessConstructor)]
    private readonly Type _entityType;

    public EntityFactory(
        [DynamicallyAccessedMembers(DynamicallyAccessedMemberTypes.PublicParameterlessConstructor)] Type entityType)
    {
        _entityType = entityType;
    }

    public object? Create()
    {
        return Activator.CreateInstance(_entityType);
    }
}

EntityFactory factory = new(typeof(OrderEntity));   // typeof satisfies the contract: constructor preserved
```

Annotate the constructor parameter, the field and every hop; see [trimming-annotations-and-warnings.md](trimming-annotations-and-warnings.md#dynamicallyaccessedmembers) for narrow member sets and propagation.

## Testing AOT compatibility

Unit tests run on the JIT, so they prove nothing about AOT. Libraries set `IsAotCompatible` for build-time analysis; a published smoke executable proves the real result.

```xml
<!-- tests/AotSmoke/AotSmoke.csproj -->
<Project Sdk="Microsoft.NET.Sdk">

  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <PublishAot>true</PublishAot>
    <TrimmerSingleWarn>false</TrimmerSingleWarn>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
    <IlcTreatWarningsAsErrors>true</IlcTreatWarningsAsErrors>
    <WarningsAsErrors>$(WarningsAsErrors);IL2026;IL3050</WarningsAsErrors>
  </PropertyGroup>

  <ItemGroup>
    <ProjectReference Include="..\..\src\MyLibrary\MyLibrary.csproj" />
    <TrimmerRootAssembly Include="MyLibrary" />
  </ItemGroup>

</Project>
```

```csharp
using MyLibrary;

namespace AotSmoke;

internal static class Program
{
    private static int Main()
    {
        try
        {
            string json = OrderJson.Write(new OrderDto(1, "Ada", 9.5m));
            OrderDto? back = OrderJson.Read(json);
            return back is { Id: 1 } ? 0 : 1;
        }
        catch (Exception exception)
        {
            Console.Error.WriteLine(exception);
            return 2;
        }
    }
}
```

- Commands the user or CI runs: `dotnet publish tests/AotSmoke -r linux-x64 -c Release`, then run the produced binary and fail the job on a non-zero exit code. To collect warnings from an agent session, use the msbuild skill's aot-warnings script if it is installed.
- `TreatWarningsAsErrors` also promotes ILLink trim warnings to errors; set `ILLinkTreatWarningsAsErrors` to `false` to control them separately. `IlcTreatWarningsAsErrors` defaults to the value of `TreatWarningsAsErrors`.
- `TrimmerRootAssembly` makes the analysis cover the whole library, not only the code the smoke host calls; `TrimmerSingleWarn` set to `false` exposes warnings that dependencies would otherwise collapse.
- Exercise every serialization path, DI registration and configuration binding the app uses in the smoke host: reflection failures show up only when the code runs.
- Warnings can differ per target framework (`#if` branches); test each TFM that supports AOT.
- To inspect generated sources add `<EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>`; the files land under `obj/<configuration>/<tfm>/generated/`.

## Performance notes

- Source-generated JSON, logging, Regex and configuration binding move work from start-up (reflection, template parsing, regex construction) to build time: faster cold start and fewer allocations, and they are the only form that survives trimming.
- Expression trees compile to an interpreter under AOT; keep `Expression.Compile()` off hot paths or replace it with generated code.
- Generic instantiations over value types each produce native code; a generic helper used with many struct types grows the binary.
- `Enum.GetValues<T>()` allocates a new array per call; cache it in a `static readonly` field in hot paths.
- Use `static` lambdas for factory registries so they allocate no closures; annotated reflection keeps members alive and runs slower than direct calls.
- Obsolete: `BinaryFormatter` is gone and always throws; Newtonsoft.Json and reflection-based XML serialization are the usual blockers when moving to AOT.

## Sources

- [Introduction to AOT warnings](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/fixing-warnings)
- [Intrinsic APIs marked RequiresDynamicCode](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/intrinsic-requiresdynamiccode-apis)
- [Fixing trim warnings](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/fixing-warnings)
- [Prepare .NET libraries for trimming](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/prepare-libraries-for-trimming)
- [Known trimming incompatibilities](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/incompatibilities)
- [Trimming options](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/trimming-options)
- [Native AOT deployment overview](https://learn.microsoft.com/en-us/dotnet/core/deploying/native-aot/)
- [ASP.NET Core support for Native AOT](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/native-aot?view=aspnetcore-11.0)
- [ASP.NET Core Request Delegate Generator](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/aot/request-delegate-generator/rdg?view=aspnetcore-11.0)
- [What's new in ASP.NET Core in .NET 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [System.Text.Json source generation](https://learn.microsoft.com/en-us/dotnet/standard/serialization/system-text-json/source-generation)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
