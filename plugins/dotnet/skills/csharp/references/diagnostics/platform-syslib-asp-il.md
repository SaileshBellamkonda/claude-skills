# Platform Diagnostics: SYSLIB, ASP, IL and NU

Lookup tables for SYSLIB obsoletions and source-generator diagnostics, ASP.NET Core analyzers, trimming and AOT warnings (IL2xxx, IL3xxx) and NuGet restore codes.
Applies to: C# 1–15 / .NET 5–11 / ASP.NET Core 5–11

## Contents

- [How to use](#how-to-use)
- [SYSLIB0xxx and EXTOBS obsoletions](#syslib0xxx-and-extobs-obsoletions)
- [Source generator diagnostics (SYSLIB1xxx)](#source-generator-diagnostics-syslib1xxx)
- [ASP.NET Core analyzers (ASPxxxx)](#aspnet-core-analyzers-aspxxxx)
- [Trimming and AOT (IL2xxx, IL3xxx)](#trimming-and-aot-il2xxx-il3xxx)
- [NuGet restore codes (NU1xxx)](#nuget-restore-codes-nu1xxx)
- [Sources](#sources)

## How to use

- Find the id, apply the fix, then follow the link only when the fix is not obvious.
- Obsolescence status, replacement and release for each `SYSLIB0xxx` and `ASPDEPR0xx` id live in [../deprecations.md](../deprecations.md); this file gives the one-line fix.
- Compiler codes (`CSxxxx`): [compiler-cs.md](compiler-cs.md). CA and IDE codes: [analyzers-ca-ide.md](analyzers-ca-ide.md).
- All of these ids are suppressed by their own id (`#pragma warning disable SYSLIB0014`, `<NoWarn>`), never by `CS0618`.
- Never silence a trim or AOT warning with `#pragma` or `[SuppressMessage]`: the trimmer reads compiled assemblies and only sees `[UnconditionalSuppressMessage]`.

## SYSLIB0xxx and EXTOBS obsoletions

| Code | Meaning | Typical fix |
|---|---|---|
| SYSLIB0001 | UTF-7 encoding | Use UTF-8 |
| SYSLIB0003 | Code access security types (`SecurityPermission` and the rest) | Remove asserts and demands; review `Deny` and `PermitOnly` |
| SYSLIB0006 | `Thread.Abort` (throws `PlatformNotSupportedException`) | `CancellationToken` |
| SYSLIB0011 | `BinaryFormatter` and formatter interfaces | `System.Text.Json`, `XmlSerializer`, `DataContractSerializer` |
| SYSLIB0012 | `Assembly.CodeBase`, `EscapedCodeBase` | `Assembly.Location`, or `AppContext.BaseDirectory` in single-file apps |
| SYSLIB0013 | `Uri.EscapeUriString` | `Uri.EscapeDataString` |
| SYSLIB0014 | `WebRequest`, `HttpWebRequest`, `WebClient`, `ServicePointManager` | `HttpClient` via `IHttpClientFactory` |
| SYSLIB0021 | `*CryptoServiceProvider` and `*Managed` types | `Create()` on the base type, or one-shot `HashData` |
| SYSLIB0023 | `RNGCryptoServiceProvider` | `RandomNumberGenerator` |
| SYSLIB0024 | `AppDomain.CreateDomain`, `Unload` | No replacement; `AssemblyLoadContext` for unloadable plugins |
| SYSLIB0026, SYSLIB0027, SYSLIB0028 | Mutable `X509Certificate`, `PublicKey.Key`, `X509Certificate2.PrivateKey` | Typed key getters on the certificate extension classes; `CopyWithPrivateKey` |
| SYSLIB0036 | `Regex.CompileToAssembly` | `[GeneratedRegex]` |
| SYSLIB0039 | `SslProtocols.Tls` and `Tls11` | `SslProtocols.None` |
| SYSLIB0041 | Default-hash `Rfc2898DeriveBytes` constructors | `Rfc2898DeriveBytes.Pbkdf2` |
| SYSLIB0045 | Name-based crypto factories such as `Aes.Create(string)` | Parameterless `Create()` |
| SYSLIB0046 | `ControlledExecution.Run` | Cooperative cancellation |
| SYSLIB0047 | `XmlSecureResolver` | `XmlResolver.ThrowingResolver` |
| SYSLIB0050 | Formatter-based serialization infrastructure | Avoid `[Serializable]` and `ISerializable` designs |
| SYSLIB0051 | APIs that support formatter-based serialization | Do not call or extend |
| SYSLIB0053 | `AesGcm` constructors without a tag size | Constructors with `tagSizeInBytes` |
| SYSLIB0054 | `Thread.VolatileRead`, `VolatileWrite` | `Volatile.Read`, `Volatile.Write` |
| SYSLIB0057 | `X509Certificate2` loading constructors, `Import` | `X509CertificateLoader` |
| SYSLIB0058 | `SslStream` cipher and hash properties | `NegotiatedCipherSuite` |
| SYSLIB0060 | `Rfc2898DeriveBytes` constructors | `Pbkdf2` one-shot |
| SYSLIB0061 | `Queryable.MaxBy`, `MinBy` with `IComparer<TSource>` | `IComparer<TKey>` overloads |
| SYSLIB0063 | `NamedPipeClientStream` constructor with `isConnected` | Constructor without that argument |
| SYSLIB0064 | `RSACryptoServiceProvider.Encrypt` and `Decrypt` with a `bool` | Overloads taking `RSAEncryptionPadding` |
| SYSLIB0065 | `AsnEncodedData.RawData` setter | Constructor of the right type, or `CopyFrom` |
| SYSLIB0066 | `IStartupValidator` | `IAsyncStartupValidator` |
| EXTOBS0001 | `IResourceMonitor` | Resource Monitoring observable instruments |
| EXTOBS0002 | `AddServiceLogEnricher` | `AddApplicationLogEnricher` |
| EXTOBS0003 | `HybridCacheOptions.DisableCompression` | Remove it; it has no effect |

## Source generator diagnostics (SYSLIB1xxx)

`SYSLIB1001` through `SYSLIB1999` are reserved for source-generator analyzers in .NET 6 and later. Generated-code background: [../language/attributes-and-compiler-features.md](../language/attributes-and-compiler-features.md#source-generators) and [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md#logging-and-regex-generators).

### Logging (`[LoggerMessage]`)

```csharp
public static partial class Log
{
    [LoggerMessage(EventId = 1001, Level = LogLevel.Warning, Message = "Order {OrderId} was rejected")]
    public static partial void OrderRejected(ILogger logger, int orderId);
}
```

| Code | Meaning | Typical fix |
|---|---|---|
| SYSLIB1001 | Method name starts with `_` | Rename the method |
| SYSLIB1002 | Log level parameter used as a template placeholder | Remove the placeholder; set `Level` on the attribute or take a `LogLevel` parameter |
| SYSLIB1003 | Invalid logging method parameter name | Rename the parameter |
| SYSLIB1004 | Logging class in a nested type | Move the class out of the nested type |
| SYSLIB1005 | Required type not found | Reference `Microsoft.Extensions.Logging.Abstractions` |
| SYSLIB1006 | Same event id used twice in a class | Give each method a unique `EventId` |
| SYSLIB1007 | Logging method does not return `void` | Return `void` |
| SYSLIB1008 | No argument implements `ILogger` | Add an `ILogger` parameter (or a field in the class) |
| SYSLIB1009 | Logging method is not `static` | Add `static` |
| SYSLIB1010 | Logging method is not `partial` | Add `partial` |
| SYSLIB1011 | Method uses an `allows ref struct` constraint | Remove the constraint |
| SYSLIB1012 | Redundant qualifier in the message (such as `Info:`) | Remove it |
| SYSLIB1013 | Exception parameter used as a template placeholder | Remove the placeholder; the exception is attached automatically |
| SYSLIB1014 | Template has no matching method argument | Add the parameter or drop the placeholder |
| SYSLIB1015 | Argument not referenced in the message | Reference it in the template or remove it |
| SYSLIB1016 | Logging method has a body | Remove the body |
| SYSLIB1017 | No `LogLevel` in the attribute or parameters | Supply `Level` or a `LogLevel` parameter |
| SYSLIB1018 | Logger parameter used as a template placeholder | Remove the placeholder |
| SYSLIB1019, SYSLIB1020 | No `ILogger` field, or several | Keep exactly one field |
| SYSLIB1021 | Defined but not reported by current generators. A placeholder matches its parameter case-insensitively (`{OrderID}` binds `orderId`), but two placeholders differing only by case (`{OrderId}`, `{orderid}`) produce generated code that fails with CS0103 | Use one spelling per placeholder |
| SYSLIB1022 | Malformed format string (dangling braces) | Balance and escape braces |
| SYSLIB1023 | Defined but not reported by current generators: more than six arguments is supported (the generator stops using `LoggerMessage.Define` past six) | Nothing to fix; do not split a log call to stay under six |
| SYSLIB1024 | `out` parameter on a logging method | Remove the modifier |
| SYSLIB1025 | Same event name used twice in a class | Make event names unique |
| SYSLIB1026 | C# language version not supported by the generator | Raise `LangVersion` per the project's policy, or raise the TFM |
| SYSLIB1027 | Primary-constructor `ILogger` parameter hidden by a field | Rename the field or the parameter |
| SYSLIB1028, SYSLIB1029 | `params`, `scoped` or `ref struct` parameter | Pass a regular type |

Companion analyzers: CA1848, CA2254 in [analyzers-ca-ide.md](analyzers-ca-ide.md#async-logging-and-reliability); how-to: [../runtime/logging-diagnostics-telemetry.md](../runtime/logging-diagnostics-telemetry.md#loggermessage-source-generator).

### System.Text.Json

| Code | Meaning | Typical fix |
|---|---|---|
| SYSLIB1030 | No metadata generated for a type | Add `[JsonSerializable(typeof(T))]` to the context |
| SYSLIB1031 | Duplicate `JsonTypeInfo` property name | Set a distinct `TypeInfoPropertyName` |
| SYSLIB1032 | Context class is not `partial` | Declare it `partial` |
| SYSLIB1033 | Several `[JsonConstructor]` on one type | Keep one |
| SYSLIB1034 | `JsonStringEnumConverter` annotation on a source-generated type | Use the generic converter form |
| SYSLIB1035, SYSLIB1036 | Several or invalid `[JsonExtensionData]` | One property of a supported dictionary type |
| SYSLIB1037 | Init-only properties not supported for deserialization in this mode | Use a constructor or a supported mode |
| SYSLIB1038 | `[JsonInclude]` property has inaccessible accessors | Make the accessors accessible |
| SYSLIB1039 | `[JsonDerivedType]` with serialization-only mode | Use a mode that supports polymorphism |
| SYSLIB1220 | `[JsonConverter]` with an invalid type argument | Fix the converter type |
| SYSLIB1221 | C# language version not supported by the generator | Use a supported language version |
| SYSLIB1222 | Constructor marked `[JsonConstructor]` is inaccessible | Make it accessible |
| SYSLIB1223 | Attributes deriving from `JsonConverterAttribute` | Use `[JsonConverter]` directly |
| SYSLIB1224 | `[JsonSerializable]` on a type not deriving from `JsonSerializerContext` | Derive from `JsonSerializerContext` |
| SYSLIB1225 | Ref-like property, field or constructor parameter | Use a non-ref-like type |
| SYSLIB1226 | `JsonIgnoreCondition.Always` on a type-level ignore | Remove it or use a member-level ignore |
| SYSLIB1227, SYSLIB1228 | Union case types ambiguous by JSON value type; invalid union shape (C# 15) | Use a custom converter, or distinct case shapes |
| SYSLIB1229 | Open generic derived type unresolved for a polymorphic base | Register closed derived types |

Detail: [../runtime/json-serialization.md](../runtime/json-serialization.md#source-generation).

### Regex, interop and COM

| Code | Meaning | Typical fix |
|---|---|---|
| SYSLIB1040 | Invalid `[GeneratedRegex]` usage | Apply it to a `partial` method or property as documented |
| SYSLIB1041 | Several `[GeneratedRegex]` on one member | Keep one |
| SYSLIB1042 | The regular expression is invalid | Fix the pattern |
| SYSLIB1043 | Method must be `partial`, parameterless, non-generic, non-abstract and return `Regex` | Fix the signature |
| SYSLIB1044 | Generator could not produce a complete implementation | See the generated source; simplify the pattern |
| SYSLIB1045 | Use `[GeneratedRegex]` instead of constructing `Regex` | Move the pattern to a generated method |
| SYSLIB1050, SYSLIB1051, SYSLIB1052, SYSLIB1053 | `[LibraryImport]` usage, type, configuration or forwarded arguments invalid | Match the supported marshalling shapes |
| SYSLIB1054 | Use `[LibraryImport]` instead of `[DllImport]` | Convert to a `partial` method |
| SYSLIB1055 to SYSLIB1061 | Custom marshaller or native type invalid, or wrong shape | Fix the marshaller type and signatures |
| SYSLIB1062 | Project needs `AllowUnsafeBlocks` | Set `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>` |
| SYSLIB1090 to SYSLIB1099, SYSLIB1230 | `[GeneratedComInterface]` and `[GeneratedComClass]` usage, `[ComImport]` migration, COM hosting limits | Follow the message; see the COM section of the interop file |

Detail: [../runtime/text-strings-regex-globalization.md](../runtime/text-strings-regex-globalization.md#regex), [../runtime/interop-native.md](../runtime/interop-native.md#libraryimport).

### Configuration binding and options validation

| Code | Meaning | Typical fix |
|---|---|---|
| SYSLIB1100, SYSLIB1101 | Type or property not supported by the binding generator | Use supported types, or bind by hand |
| SYSLIB1102 | Binding generator needs C# 12 or later | Use a supported language version |
| SYSLIB1103 | Value types are invalid inputs to `Bind` | Bind a class |
| SYSLIB1104 | Generator cannot determine the target type | Pass a typed instance or use the generic overload |
| SYSLIB1201 | `[ValidateObjectMembers]` or `[ValidateEnumeratedItems]` on an open generic | Use a closed type |
| SYSLIB1202, SYSLIB1203 | Member type or type has nothing to validate | Add validation attributes or remove the attribute |
| SYSLIB1204 | `[OptionsValidator]` type does not implement the required interface | Implement `IValidateOptions<TOptions>` |
| SYSLIB1205 | Type already has a `Validate` implementation, including an explicit one (reported for explicit implementations from .NET 11) | Remove the duplicate or the attribute |
| SYSLIB1206, SYSLIB1214 | Private members, constants or static members cannot be validated | Make the member public and an instance member |
| SYSLIB1207 | Member type is not enumerable | Remove `[ValidateEnumeratedItems]` |
| SYSLIB1208 | Transitive or enumerable validators need a parameterless constructor | Add one |
| SYSLIB1209 | `[OptionsValidator]` on a static class | Use a non-static class |
| SYSLIB1210 | Null validator type passed | Pass a real validator type |
| SYSLIB1211 | Circular references in model types | Break the cycle |
| SYSLIB1212, SYSLIB1213 | Member may be missing transitive or enumerable validation | Add `[ValidateObjectMembers]` or `[ValidateEnumeratedItems]` |
| SYSLIB1215 | Validation attribute inaccessible from the validator type | Make the attribute accessible |
| SYSLIB1216 | C# language version not supported by the generator | Use a supported language version |
| SYSLIB1217 | Attribute valid only for string, array or `ICollection` members | Move it to a supported member |
| SYSLIB1219 | Type already has a `ValidateAsync` implementation | Remove the duplicate |

Detail: [../runtime/hosting-di-configuration.md](../runtime/hosting-di-configuration.md#options-validation), [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md#configuration-binding-and-options-validation).

## ASP.NET Core analyzers (ASPxxxx)

Not every id exists in older ASP.NET Core versions. Razor component ids (`BL0001` to `BL0008`) and the view-oriented `MVC1000` to `MVC1006` set belong to the `razor` skill; `MVC1005` is listed because it concerns `UseMvc`.

| Code | Meaning | Typical fix |
|---|---|---|
| ASP0000 | `IServiceCollection.BuildServiceProvider` called while configuring services | Use `Func<IServiceProvider, T>` overloads or `IConfigureOptions<T>` |
| ASP0001 | Authorization middleware incorrectly configured | Place `UseAuthorization` after `UseRouting` and between routing and endpoints |
| ASP0003 | Model binding attributes on a route handler | Use the minimal API parameter attributes |
| ASP0004 | Action results used with route handlers | Return `Results` or `TypedResults` |
| ASP0005 | Attribute on a method called by the handler lambda | Put it on the lambda or the endpoint metadata |
| ASP0007 | Route parameter and argument optionality mismatched | Make the `?` and the nullability agree |
| ASP0008, ASP0009, ASP0010 | `ConfigureWebHost`, `Configure` or `UseStartup` on `WebApplicationBuilder` hosts | Configure through the builder instead |
| ASP0011, ASP0012, ASP0013 | Use `builder.Logging`, `builder.Services`, `builder.Configuration` | Switch from the `Host` or `WebHost` configure methods |
| ASP0014 | Use top-level route registration | Map endpoints on the `WebApplication`; drop `UseEndpoints` wrapping |
| ASP0015 | Use `IHeaderDictionary` properties | `Headers.ContentType`, not the indexer with a literal |
| ASP0016 | Value returned from a `RequestDelegate` | Do not return a value |
| ASP0017 | Invalid route pattern | Fix the template |
| ASP0018 | Unused route parameter | Bind it or remove it from the template |
| ASP0019 | Use `IHeaderDictionary.Append` or the indexer | Do not call `Add` on a header that may exist |
| ASP0020 | Complex type referenced by a route parameter is not parsable | Implement `TryParse` or bind from another source |
| ASP0021 | `BindAsync` return type must be `ValueTask<T>` | Fix the signature |
| ASP0022, ASP0023 | Route conflict between handlers | Make routes distinct |
| ASP0024 | Several `[FromBody]` parameters on one handler | One body parameter; wrap in a DTO |
| ASP0025 | Use `AddAuthorizationBuilder` | Register policies through the builder |
| ASP0026 | `[Authorize]` overridden by a farther `[AllowAnonymous]` | Review the intent; move the attribute |
| ASP0027 | Unnecessary `public Program` class declaration | Remove it; the template generates a partial `Program` |
| ASP0028 | Consider `IPAddress.IPv6Any` instead of `IPAddress.Any` | Bind dual-stack |
| ASP0033, ASP0034, ASP0035, ASP0036, ASP0037 | `[ValidatableType]` or validated members inaccessible to generated code | Make the type and members accessible |
| ASP0038 | `[ValidatableType]` without a call to `AddValidation` | Call `AddValidation()` |
| MVC1005 | `UseMvc` cannot be used with endpoint routing | `AddControllers()` and `MapControllers()` |

Detail: [../aspnetcore/minimal-apis.md](../aspnetcore/minimal-apis.md), [../aspnetcore/hosting-middleware-routing.md](../aspnetcore/hosting-middleware-routing.md), [../aspnetcore/security-auth.md](../aspnetcore/security-auth.md#pipeline-basics). Deprecation ids `ASPDEPR002` to `ASPDEPR008`: [../deprecations.md](../deprecations.md#aspnet-core).

## Trimming and AOT (IL2xxx, IL3xxx)

`IL2xxx` are trim-analysis warnings; `IL3xxx` are single-file (`IL300x`) and AOT (`IL305x`) warnings. The editor analyzer ids match the publish-time ids. A trimmed or AOT app should produce zero warnings. Depth, annotation rules and the full table: [../aot/trimming-annotations-and-warnings.md](../aot/trimming-annotations-and-warnings.md#warning-families-and-common-codes).

| Code | Meaning | Typical fix |
|---|---|---|
| IL2026 | Call to a member marked `[RequiresUnreferencedCode]` | Avoid it, use a trim-safe alternative, or propagate the attribute |
| IL2046 | `[RequiresUnreferencedCode]` differs between a virtual or interface member and its override | Align both sides |
| IL2057 | `Type.GetType(string)` with a name the trimmer cannot determine | Constant name, or avoid string lookup |
| IL2062, IL2063 | Value passed to or returned from an annotated member cannot be determined | Annotate the source of the value |
| IL2067, IL2070, IL2072, IL2075, IL2077, IL2087 | A `Type` flows from a parameter, return value, field or generic parameter lacking `[DynamicallyAccessedMembers]` | Annotate the named source with the narrowest `DynamicallyAccessedMemberTypes` |
| IL2091 | Generic argument comes from a generic parameter lacking annotations | Annotate the source type parameter |
| IL2104 | Assembly produced trim warnings (collapsed per assembly) | `TrimmerSingleWarn` `false` to see them, then fix, update or replace the library |
| IL2111 | Annotated method reached through reflection | Avoid reflecting over annotated members |
| IL2121 | `[UnconditionalSuppressMessage]` that suppresses nothing | Remove the stale suppression |
| IL2125 | Referenced assembly lacks `IsTrimmable` metadata (.NET 10 check) | Update the library or disable the check |
| IL3000, IL3001, IL3002, IL3003 | Single-file: `Assembly.Location`, `GetFile(s)`, `[RequiresAssemblyFiles]` | `AppContext.BaseDirectory`, embedded resources, or the alternative named |
| IL3050 | Call to a member marked `[RequiresDynamicCode]` | Replace it, guard it, or propagate the attribute |
| IL3051 | `[RequiresDynamicCode]` differs between a virtual or interface member and its override | Align both sides |
| IL3053 | Assembly produced AOT warnings (collapsed) | `TrimmerSingleWarn` `false` |
| IL3058 | Referenced assembly lacks `IsAotCompatible` metadata (.NET 10 check) | Update the library or disable the check |

- Fix order: eliminate reflection, then annotate with `[DynamicallyAccessedMembers]`, then `[RequiresUnreferencedCode]`, and only then `[UnconditionalSuppressMessage]` with a proof in `Justification`.
- Use the narrowest member types: `All` keeps every member and its nested types and can pull in more warnings.
- ASP.NET Core and EF specifics: [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md#common-runtime-failures).

## NuGet restore codes (NU1xxx)

| Code | Meaning | Typical fix |
|---|---|---|
| NU1101 | Package cannot be found on any source | Fix the id; check `NuGet.Config` sources and package source mapping |
| NU1102 | The package id exists, but no version in the requested range | Change the version; check source mapping, since the version may sit on an unmapped source |
| NU1103 | Only prerelease versions exist for a stable range | Allow prerelease in the range, or pick another version |
| NU1107 | Version conflict between packages | Reference the chosen version directly in the project (usually the higher one) |
| NU1605 | Package downgrade: restore resolved a lower version than a dependency requires | Reference the higher version directly |
| NU1608 | A resolved package is outside another package's dependency constraint | Intentional when you override; otherwise widen the constraint or align versions |
| NU1701 | Package restored with a fallback target framework | Target a framework the package supports, or replace the package |
| NU1703 | Package uses deprecated MonoAndroid framework assets (.NET 11 SDK) | Update the package |
| NU1015 | `PackageReference` without a version is an error (.NET 10 SDK) | Add a version, or define it in central package management |
| NU1510 | A direct `PackageReference` that pruning would remove (.NET 10 pruning on by default) | Remove the unnecessary reference |
| NU5052 | `pack` warns about package ids with restricted characters (.NET 11 SDK) | Rename the package id |
| NU1900 | Could not fetch vulnerability data from a package source | Check the source; clear the HTTP cache; see the audit settings below |
| NU1901, NU1902, NU1903, NU1904 | Known vulnerability: low, moderate, high, critical | Upgrade the package; find the transitive cause with `dotnet nuget why` |

NuGet Audit settings (MSBuild properties and items):

```xml
<PropertyGroup>
  <NuGetAudit>true</NuGetAudit>
  <NuGetAuditLevel>high</NuGetAuditLevel>
  <NuGetAuditMode>all</NuGetAuditMode>
  <WarningsNotAsErrors>$(WarningsNotAsErrors);NU1901;NU1902;NU1903;NU1904</WarningsNotAsErrors>
</PropertyGroup>
<ItemGroup>
  <NuGetAuditSuppress Include="https://github.com/advisories/GHSA-xxxx-xxxx-xxxx" />
</ItemGroup>
```

- `NuGetAuditLevel` hides advisories below the level (`low`, `moderate`, `high`, `critical`); `NuGetAuditSuppress` suppresses one advisory by URL.
- For projects that target .NET 10, `NuGetAuditMode` defaults to `all` (transitive packages included); set `direct` to restore the .NET 9 default.
- `dotnet restore` audits transitive packages in .NET 10, and audit sources no longer allow insecure HTTP by default.
- With `TreatWarningsAsErrors`, keep vulnerability codes as warnings through `WarningsNotAsErrors` instead of disabling the audit; a repo-wide `NuGetAudit` of `false` is a last resort.
- Package hygiene and central package management: [../runtime/sdk-tooling-testing.md](../runtime/sdk-tooling-testing.md#nuget-audit-and-package-hygiene).

## Sources

- [Obsolete features in .NET 5+ (SYSLIB and EXTOBS obsoletions)](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/obsoletions-overview)
- [Analyzer diagnostics in .NET 6+ (SYSLIB1xxx source generators)](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/source-generator-overview)
- [Logging generator diagnostic descriptors source (SYSLIB1001-SYSLIB1029)](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Logging.Abstractions/gen/DiagnosticDescriptors.cs)
- [Logging generator parser source (diagnostics actually reported)](https://github.com/dotnet/runtime/blob/main/src/libraries/Microsoft.Extensions.Logging.Abstractions/gen/LoggerMessageGenerator.Parser.cs)
- [Diagnostic code analysis in ASP.NET Core apps](https://learn.microsoft.com/en-us/aspnet/core/diagnostics/code-analysis)
- [ASPDEPR diagnostics overview](https://learn.microsoft.com/en-us/aspnet/core/diagnostics/aspdepr-ids)
- [Fixing trim warnings](https://learn.microsoft.com/en-us/dotnet/core/deploying/trimming/fixing-warnings)
- [NuGet errors and warnings reference](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings)
- [NU1101](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1101)
- [NU1102](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1102)
- [NU1103](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1103)
- [NU1107](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1107)
- [NU1605](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1605)
- [NU1608](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1608)
- [NU1701](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1701)
- [NU1510](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1510)
- [NU1900](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1900)
- [Auditing package dependencies for security vulnerabilities](https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages)
- [Breaking changes in .NET 10](https://learn.microsoft.com/en-us/dotnet/core/compatibility/10)
- [Breaking changes in .NET 11](https://learn.microsoft.com/en-us/dotnet/core/compatibility/11)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
