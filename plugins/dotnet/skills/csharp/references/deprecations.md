# Deprecations and Removals

Everything obsolete, removed or not recommended through .NET 11, C# 15 and ASP.NET Core 11 that generated code must avoid, with the replacement.
Applies to: C# 1–15 / .NET 5–11 / ASP.NET Core 5–11

## Contents

- [How to read this file](#how-to-read-this-file)
- [Never generate (quick list)](#never-generate-quick-list)
- [Serialization and remoting](#serialization-and-remoting)
- [Networking](#networking)
- [Cryptography and certificates](#cryptography-and-certificates)
- [Threading, security model and runtime features](#threading-security-model-and-runtime-features)
- [Reflection, JSON and other library APIs](#reflection-json-and-other-library-apis)
- [Microsoft.Extensions](#microsoftextensions)
- [ASP.NET Core](#aspnet-core)
- [Packages and templates](#packages-and-templates)
- [C# language breaking changes that change generated code](#c-language-breaking-changes-that-change-generated-code)
- [SYSLIB obsoletions summary](#syslib-obsoletions-summary)
- [Target frameworks out of support](#target-frameworks-out-of-support)
- [Sources](#sources)

## How to read this file

| Term | Meaning |
|---|---|
| obsolete (ID) | `[Obsolete]` with a custom diagnostic id; suppress only that id (`#pragma warning disable SYSLIB0014` or `<NoWarn>`), never `CS0618` |
| error | The same obsoletion is a compile error |
| throws | Compiles, but fails at run time (`PlatformNotSupportedException`, `NotSupportedException`) |
| removed | The implementation or type is gone from the shared framework |
| not recommended | Still compiles and runs; documentation advises against new use |

- Custom ids (`SYSLIB0xxx`, `EXTOBS0xxx`, `ASPDEPR0xx`) are not suppressed by `CS0618`; the compiler warning code table is in [diagnostics/compiler-cs.md](diagnostics/compiler-cs.md).
- The "since" column is the release where the status first applied; `—` means no release was verified (the obsoletions overview has no release column; open the per-id page before quoting one).
- When legacy code uses a row below, migrate it in the same change; do not add `NoWarn` to keep the old call.
- Modernization steps for whole apps: [migration/aspnetcore-modernization.md](migration/aspnetcore-modernization.md) and [migration/dotnet-upgrades.md](migration/dotnet-upgrades.md).

## Never generate (quick list)

`BinaryFormatter`, `SoapFormatter`, `NetDataContractSerializer`, `LosFormatter`, `ObjectStateFormatter`, `WebClient`, `WebRequest`,
`HttpWebRequest`, `ServicePointManager`, `Thread.Abort`, `Thread.Suspend`, `Thread.Resume`, code access security attributes,
remoting, `AppDomain.CreateDomain`, `SecureString` in new code, `Rfc2898DeriveBytes` constructors, `new X509Certificate2(path-or-bytes)`,
`RNGCryptoServiceProvider`, `*CryptoServiceProvider` and `*Managed` hash or cipher types, `Encoding.UTF7`, `Assembly.CodeBase`,
`WebHostBuilder`, `WebHost.CreateDefaultBuilder`, `Startup` classes in new apps, `WithOpenApi`, `IActionContextAccessor`,
`ISystemClock`, `System.Data.SqlClient`, Razor runtime compilation.

## Serialization and remoting

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `BinaryFormatter.Serialize` and `Deserialize`, `Formatter`, `IFormatter` | obsolete (SYSLIB0011) | .NET 5 | `System.Text.Json`, `XmlSerializer`, `DataContractSerializer` |
| `BinaryFormatter` at run time | throws (`NotSupportedException`) on most project types | .NET 8 | Same |
| `BinaryFormatter`, `Formatter`, `IFormatter` types | error (SYSLIB0011) | .NET 8 | Same |
| In-box `BinaryFormatter` implementation | removed: throws in all cases, the enabling settings are gone; an unsupported NuGet package exists | .NET 9 | Select a new format and migrate; the package is not a fix |
| `SoapFormatter`, `NetDataContractSerializer`, `LosFormatter`, `ObjectStateFormatter` | not recommended: unrestricted polymorphic deserialization, as dangerous as `BinaryFormatter` | — | `System.Text.Json`, `XmlSerializer`, `DataContractSerializer` (not `NetDataContractSerializer`) |
| `FormatterServices`, `ISerializationSurrogate`, `ObjectManager`, `Type.IsSerializable` and the rest of the formatter infrastructure | obsolete (SYSLIB0050) | .NET 8 | `RuntimeHelpers.GetUninitializedObject` replaces `FormatterServices.GetUninitializedObject`; avoid `[Serializable]` and `ISerializable` designs |
| APIs that exist to support formatter-based serialization | obsolete (SYSLIB0051) | .NET 8 | Do not call or extend them |
| `PreserializedResourceWriter.AddBinaryFormattedResource` | obsolete (SYSLIB0011) | .NET 8 | Non-binary-formatted resources |
| `SerializationFormat.Binary` on `DataSet` and `DataTable` | obsolete (SYSLIB0038) | — | XML serialization |
| Some remoting APIs | obsolete (SYSLIB0010), throw `PlatformNotSupportedException` | .NET 5 | gRPC or HTTP APIs |

- The analyzers CA2300 to CA2315 flag insecure deserializers; CA2326 to CA2330 flag insecure `Newtonsoft.Json` type-name handling. Lookup: [diagnostics/analyzers-ca-ide.md](diagnostics/analyzers-ca-ide.md).
- Cause: a payload can choose the types that get instantiated. Treat any `Deserialize` over untrusted input as remote code execution.

## Networking

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `WebClient()` constructor | obsolete (SYSLIB0014) | .NET 6 | `HttpClient` through `IHttpClientFactory` |
| `WebRequest` constructor, `WebRequest.Create`, `CreateHttp`, `CreateDefault`; `HttpWebRequest` serialization constructor | obsolete (SYSLIB0014) | .NET 6 | `HttpClient` |
| `ServicePointManager`, `FindServicePoint` | obsolete (SYSLIB0014) | .NET 9 (`FindServicePoint` and the rest .NET 6) | `SocketsHttpHandler` settings; `ServicePoint` settings no longer affect `HttpClient` or `SslStream` |
| `AuthenticationManager` | obsolete (SYSLIB0009), methods no-op or throw | — | `HttpClient` with explicit credentials or a handler |
| `Uri.EscapeUriString` | obsolete (SYSLIB0013) | .NET 6 | `Uri.EscapeDataString` for components, `UriBuilder` |
| `SslProtocols.Tls`, `SslProtocols.Tls11` | obsolete (SYSLIB0039) | .NET 7 | `SslProtocols.None` to defer to OS defaults, or TLS 1.2 and later |
| `EncryptionPolicy.NoEncryption`, `AllowNoEncryption` | obsolete (SYSLIB0040) | — | Keep encryption required |
| `SslStream.KeyExchangeAlgorithm`, `CipherAlgorithm`, `HashAlgorithm` and their `*Strength` properties; `ExchangeAlgorithmType`, `CipherAlgorithmType`, `HashAlgorithmType` | obsolete (SYSLIB0058) | .NET 10 | `SslStream.NegotiatedCipherSuite` |
| `NamedPipeClientStream(PipeDirection, bool, bool, SafePipeHandle)` | obsolete (SYSLIB0063) | .NET 11 | The constructor that omits the `isConnected` argument |

- Pitfalls that go with these rows: [pitfalls.md](pitfalls.md#httpclient-and-networking), [runtime/networking-http.md](runtime/networking-http.md).

## Cryptography and certificates

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `Rfc2898DeriveBytes` constructors with default hash or iterations (five overloads) | obsolete (SYSLIB0041) | .NET 7 | Constructor with explicit hash and iterations, then superseded by SYSLIB0060 |
| All `Rfc2898DeriveBytes` constructors (instance "streaming" PBKDF2) | obsolete (SYSLIB0060) | .NET 10 | `Rfc2898DeriveBytes.Pbkdf2(password, salt, iterations, hashAlgorithm, outputLength)`; create the salt with `RandomNumberGenerator.GetBytes` |
| `new X509Certificate2(byte[] or path)` and `X509Certificate` equivalents; `X509Certificate2Collection.Import` | obsolete (SYSLIB0057) | .NET 9 | `X509CertificateLoader.LoadCertificate`, `LoadCertificateFromFile`, `LoadPkcs12`, `LoadPkcs12FromFile`, `LoadPkcs12Collection*` |
| `X509Certificate.Import` and mutating members | obsolete (SYSLIB0026) | — | Create a new certificate with the appropriate constructor or loader |
| `PublicKey.Key`, `X509Certificate2.PrivateKey` | obsolete (SYSLIB0027, SYSLIB0028) | — | The typed key getters on the certificate extension classes (RSA, ECDsa, DSA, ECDiffieHellman); `CopyWithPrivateKey` |
| `RNGCryptoServiceProvider` | obsolete (SYSLIB0023) | .NET 6 | `RandomNumberGenerator.GetBytes`, `Fill`, `GetInt32` |
| `AesCryptoServiceProvider`, `AesManaged`, `DESCryptoServiceProvider`, `MD5CryptoServiceProvider`, `RC2CryptoServiceProvider`, `SHA1`/`SHA256`/`SHA384`/`SHA512` `*CryptoServiceProvider` and `*Managed`, `TripleDESCryptoServiceProvider` | obsolete (SYSLIB0021) | .NET 6 | `Create()` on the base type (`Aes.Create()`), or one-shot `SHA256.HashData` |
| `Rijndael`, `RijndaelManaged` | obsolete (SYSLIB0022) | .NET 6 | `Aes` |
| `Aes.Create(string)`, `HashAlgorithm.Create(string)`, `RSA.Create(string)` and the other name-based factories | obsolete (SYSLIB0045) | .NET 7 | Parameterless `Create()`; `CryptoConfig.CreateFromName` for non-constant names |
| `AesGcm(byte[])`, `AesGcm(ReadOnlySpan<byte>)` | obsolete (SYSLIB0053) | .NET 8 | Constructors that take `tagSizeInBytes` |
| `RSACryptoServiceProvider.Encrypt(byte[], bool)`, `Decrypt(byte[], bool)` | obsolete (SYSLIB0064) | .NET 11 | Overloads taking `RSAEncryptionPadding` (OAEP) |
| `AsnEncodedData.RawData` setter | obsolete (SYSLIB0065) | .NET 11 | Constructor of the right type, or `CopyFrom` |
| `ToXmlString`, `FromXmlString` for elliptic-curve types | obsolete (SYSLIB0042) | — | `ExportSubjectPublicKeyInfo`, `ExportPkcs8PrivateKey` and the import methods |
| `RSA.EncryptValue`, `DecryptValue` | obsolete (SYSLIB0048) | — | `RSA.Encrypt`, `RSA.Decrypt` |
| `CryptoConfig.EncodeOID` | obsolete (SYSLIB0031) | — | `System.Formats.Asn1` |
| `HMACSHA1` constructors with `useManagedSha1` | obsolete (SYSLIB0030) | — | Constructor without that parameter |
| `SecureString` | not recommended | — | Opaque credential handles stored outside the process, or short-lived `char[]` buffers you clear; contents are not encrypted off Windows |
| MD5, SHA-1, DES, 3DES, RC2 for security purposes | not recommended (CA5350, CA5351) | — | SHA-256 or stronger, AES-GCM |

- `SecureString`: the class page says not to use it for new development on .NET (Core) or when migrating from .NET Framework.
- Detail and current recipes: [runtime/security-cryptography.md](runtime/security-cryptography.md).

## Threading, security model and runtime features

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `Thread.Abort()`, `Thread.Abort(object)` | obsolete (SYSLIB0006), throws `PlatformNotSupportedException` | .NET 5 | `CancellationToken` and cooperative cancellation |
| `Thread.Suspend`, `Thread.Resume` | obsolete (`CS0618`), throws `PlatformNotSupportedException` on .NET (Core) and .NET 5+ | — | `Monitor`, `Mutex`, events, `SemaphoreSlim` |
| `Thread.VolatileRead`, `Thread.VolatileWrite` | obsolete (SYSLIB0054) | .NET 9 | `Volatile.Read`, `Volatile.Write` |
| Code access security: `SecurityPermission`, `FileIOPermission`, `PermissionSet`, `SecurityManager`, `CodeAccessSecurityAttribute` and the other CAS types | obsolete (SYSLIB0003) | .NET 5 | Remove asserts and demands; review `Deny` and `PermitOnly` for real security gaps |
| `PrincipalPermissionAttribute` | error (SYSLIB0002) | .NET 5 | Role or policy checks in code (`[Authorize]` in ASP.NET Core) |
| Constrained execution regions | obsolete (SYSLIB0004) | — | Remove |
| Global assembly cache APIs | obsolete (SYSLIB0005) | — | Deploy assemblies with the app |
| `AppDomain.CreateDomain`, `AppDomain.Unload` | obsolete (SYSLIB0024), throws | .NET 6 | None; use `AssemblyLoadContext` for isolation and unloading |
| `ControlledExecution.Run(Action, CancellationToken)` | obsolete (SYSLIB0046) | — | Cooperative cancellation |
| `HandleProcessCorruptedStateExceptionsAttribute` | obsolete (SYSLIB0032), ignored | — | Remove |
| Strong-name signing, reflection-only loading | obsolete (SYSLIB0017, SYSLIB0018), throw | — | Not supported; use `MetadataLoadContext` to inspect assemblies |
| `Assembly.CodeBase`, `Assembly.EscapedCodeBase` | obsolete (SYSLIB0012) | .NET 5 | `Assembly.Location` (empty in single-file apps; use `AppContext.BaseDirectory`) |
| `AssemblyName.CodeBase`, `EscapedCodeBase` | obsolete (SYSLIB0044) | — | Do not load assemblies through them |
| `Encoding.UTF7`, `UTF7Encoding` constructors | obsolete (SYSLIB0001) | .NET 5 | UTF-8 (compare `CodePage == 65000` to detect UTF-7) |
| `Regex.CompileToAssembly` | obsolete (SYSLIB0036) | .NET 7 | `[GeneratedRegex]` source generator |
| `XmlSecureResolver` | obsolete (SYSLIB0047) | — | `XmlResolver.ThrowingResolver` to forbid external entities |
| `XsltSettings.EnableScript` | obsolete (SYSLIB0062) | .NET 10 | Do not enable XSLT script |

## Reflection, JSON and other library APIs

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `JsonSerializerOptions.IgnoreNullValues` | obsolete (SYSLIB0020) | .NET 6 | `DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull` |
| `JsonSerializerOptions.AddContext` | obsolete (SYSLIB0049) | — | `TypeInfoResolver` or `TypeInfoResolverChain` |
| A new `JsonSerializerOptions` per call | not recommended (CA1869) | — | One cached instance or a `JsonSerializerContext` |
| `Queryable.MaxBy` and `MinBy` taking `IComparer<TSource>` | obsolete (SYSLIB0061); fails at run time when `TSource` differs from `TKey` | .NET 10 | The overloads taking `IComparer<TKey>` |
| `System.Linq.Async` package on net10.0 and later | source-incompatible: `System.Linq.AsyncEnumerable` now ships in the core libraries | .NET 10 | Read the breaking-change entry; the package may no longer be needed |
| `NamedPipeClientStream` constructor with `isConnected` | obsolete (SYSLIB0063) | .NET 11 | See [Networking](#networking) |
| `SystemEvents.EventsThreadShutdown` | obsolete (SYSLIB0059) | .NET 10 | `AppDomain.ProcessExit` |
| `RuntimeEnvironment.SystemConfigurationFile`, `GetRuntimeInterfaceAsIntPtr`, `GetRuntimeInterfaceAsObject` | obsolete (SYSLIB0019), throw | — | None |
| `DisablePrivateReflectionAttribute`, `SuppressIldasmAttribute` | obsolete (SYSLIB0015, SYSLIB0025), no effect in .NET 6 and later | — | Remove |
| `AssemblyName.HashAlgorithm`, `ProcessorArchitecture`, `VersionCompatibility` | obsolete (SYSLIB0037) | — | Do not use |

## Microsoft.Extensions

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `IStartupValidator` | obsolete (SYSLIB0066), still functional | .NET 11 | Implement and register `IAsyncStartupValidator`; do not register one class under both; `ValidateOnStart()` users need no change |
| `IResourceMonitor` | obsolete (EXTOBS0001) | — | Resource Monitoring observable instruments |
| `AddServiceLogEnricher` extension methods | obsolete (EXTOBS0002) | package 10.1.0 | `AddApplicationLogEnricher` |
| `HybridCacheOptions.DisableCompression` | obsolete (EXTOBS0003); the default implementation has no compression | — | Remove |
| `ISystemClock`, `SystemClock`, auth handler constructors that take `ISystemClock` | obsolete | ASP.NET Core 8 | `TimeProvider` (settable on authentication and Identity options) |
| Explicit `IValidateOptions<T>.Validate` on an options-validator class | source-incompatible: the generator reports SYSLIB1205 | .NET 11 | Remove the duplicate or the attribute |

- `EXTOBS` ids follow the same suppression rules as `SYSLIB`.

## ASP.NET Core

| API or pattern | Status | Since | Replacement |
|---|---|---|---|
| `WithOpenApi()` | obsolete (ASPDEPR002); compiles and runs | .NET 10 (Preview 7) | `AddOpenApiOperationTransformer` (Swashbuckle: `IOperationFilter`; NSwag: `IOperationProcessor`) |
| Razor runtime compilation: `AddRazorRuntimeCompilation`, `MvcRazorRuntimeCompilationOptions` | obsolete (ASPDEPR003) | .NET 10 (Preview 7) | Build-time compilation; Hot Reload in development (Razor is covered by the `razor` skill) |
| `WebHostBuilder` | obsolete (ASPDEPR004) | .NET 10 (RC 1) | `WebApplication.CreateBuilder`, or `HostBuilder` with `ConfigureWebHost` |
| `IWebHost`, `WebHost` (including `WebHost.CreateDefaultBuilder`) | obsolete (ASPDEPR008) | .NET 10 (RC 1) | `WebApplicationBuilder` or `HostBuilder` |
| `Microsoft.AspNetCore.HttpOverrides.IPNetwork`, `ForwardedHeadersOptions.KnownNetworks` | obsolete (ASPDEPR005) | .NET 10 (Preview 7) | `System.Net.IPNetwork`, `KnownIPNetworks` |
| `IActionContextAccessor`, `ActionContextAccessor` | obsolete (ASPDEPR006) | .NET 10 (Preview 7) | `IHttpContextAccessor` and `HttpContext.GetEndpoint()`; read `ActionDescriptor` from endpoint metadata |
| `IncludeOpenAPIAnalyzers` property and the MVC API analyzers | deprecated (ASPDEPR007); analyzers still run | .NET 10 (Preview 7) | Remove the property; use `TypedResults` return types |
| `Microsoft.Extensions.ApiDescription.Client` package | deprecated | .NET 10 | See the breaking-change entry |
| `ConcurrencyLimiterMiddleware` | obsolete in 8, removed in 11 (binary and source incompatible) | ASP.NET Core 8, removed 11 | The rate limiter's concurrency limiter |
| MVC compatibility options; `ModelMetadataIdentity.ForProperty` obsolete overload | removed | ASP.NET Core 11 | Current options and overloads |
| `Microsoft.AspNetCore.Grpc.Swagger` | deprecated | ASP.NET Core 11 | See [realtime-signalr-grpc.md](aspnetcore/realtime-signalr-grpc.md) |
| `Startup` class in a new app | not recommended; not marked obsolete. `UseStartup` on `WebApplicationBuilder.WebHost` is flagged by ASP0010 | — | Top-level `Program.cs` with `WebApplicationBuilder` |
| `ConfigureServices`, `ConfigureLogging`, `Configure` on `WebApplicationBuilder.Host` or `.WebHost` | not recommended (ASP0011, ASP0012, ASP0013 suggest the builder properties) | — | `builder.Services`, `builder.Logging`, `builder.Configuration` |
| `UseMvc` with endpoint routing | not supported together (analyzer MVC1005) | — | `AddControllers()` and `MapControllers()` |
| `UseEndpoints` wrapping minimal API routes | not recommended (ASP0014) | — | Register routes on the `WebApplication` directly |
| `IWebHostBuilder` interface | not listed among the obsolete types; still the parameter type of `ConfigureWebHostDefaults` | — | Prefer `WebApplicationBuilder` for new apps |

- The `ASPDEPR` overview page says it is a work in progress and lists only ASPDEPR002 so far; the ids above come from the individual breaking-change pages.
- Also removed in ASP.NET Core 11 (Blazor and tag helpers): obsolete Blazor APIs and obsolete `ImageTagHelper` members; handled by the `razor` skill.
- ASP.NET Core 11 also changes behavior for OpenAPI (3.2 default, `Microsoft.OpenApi` 3.x): [aspnetcore/versions.md](aspnetcore/versions.md#notable-breaking-changes).

## Packages and templates

| Item | Status | Since | Replacement |
|---|---|---|---|
| In-process Durable Functions (`IDurableOrchestrationContext`, in-process Azure Functions model) | end of support | 2026-11-10 | .NET isolated worker (`TaskOrchestrationContext`): [replay-safe-code.md](libs/durabletask/replay-safe-code.md) |
| `System.Data.SqlClient` NuGet package | deprecated | announced 2024-08 | `Microsoft.Data.SqlClient` (change the package and the `using` directives) |
| Swashbuckle in the Web API templates | removed from templates; the package is not obsolete | .NET 9 | `Microsoft.AspNetCore.OpenApi` (`AddOpenApi`, `MapOpenApi`); see [aspnetcore/openapi.md](aspnetcore/openapi.md) |
| `project.json` in `dotnet restore` | not supported | .NET 10 | SDK-style `.csproj` |

## C# language breaking changes that change generated code

Version tags are the Visual Studio releases printed on the compiler breaking-change pages. Rule of thumb: when a keyword-like word was a valid identifier, escape it with `@`.

### C# 14 (.NET 10 SDK)

| Change | Tag | Effect | Fix |
|---|---|---|---|
| `field` inside a property accessor is the synthesized backing field | VS 2022 17.12 | Warning CS9258 when the name would have bound to another symbol in C# 13 | `@field`, `this.field`, or rename the member |
| A local or nested-function parameter named `field` in an accessor | VS 2022 17.14 | Error CS9272 | Rename, or declare it as `@field` |
| `extension` is a contextual keyword (extension containers) | VS 2022 17.14; type, alias or type-parameter names from VS 2026 18.0 | A member or type named `extension` parses differently | `@extension` |
| `scoped` in a lambda parameter list is always a modifier | VS 2022 17.13 | `(scoped scoped s) => ...` no longer compiles | `@scoped` as the type name |
| Span and `ReadOnlySpan<T>` overloads apply in more scenarios | VS 2022 17.13 | Ambiguities (`Assert.Equal([2], x)`), `MemoryMarshal.Cast` assignments fail, covariant arrays can throw `ArrayTypeMismatchException` | `.AsSpan()`, a cast, or `OverloadResolutionPriority` |
| `Enumerable.Reverse` on arrays in C# 14 projects targeting below net10.0 | VS 2022 17.13 | Binds to the in-place `MemoryExtensions.Reverse` returning `void` | `Enumerable.Reverse(x)`; the configuration is unsupported |
| `partial` as a return type | VS 2022 17.14 | Parsed as a modifier | `@partial` |
| Partial interface properties and events | VS 2026 18.0 preview 1 | Implicitly `virtual` and `public` | Mark `private` or `sealed` to keep the old behavior |
| `UnscopedRefAttribute` under old ref-safety rules | VS 2022 17.13 | Warning CS9269; the attribute never had effect there | Target C# 11 and net7.0 or later |
| Records and record structs with pointer members | VS 2022 17.14 | Error CS8908 even with a custom `Equals` | Remove the pointer member |
| Redundant pattern in `is not null or 42` | VS 2022 17.13 | New warning | Write `is not (null or 42)` |

### C# 15 (.NET 11 SDK)

| Change | Tag | Effect | Fix |
|---|---|---|---|
| Collection expression of `Span<T>` or `ReadOnlySpan<T>` has the declaration-block safe context | VS 2026 18.3 | New errors when a span built in a loop is assigned to an outer variable | Use an array target, or build the span where the assignment is allowed |
| `ref readonly` returning synthesized delegates and local functions | VS 2026 18.3 | Error CS0518 without `System.Runtime.InteropServices.InAttribute` | Reference an assembly that defines it |
| `&&` or `||` with an interface-typed left operand and a `dynamic` right operand | VS 2026 18.3 | Error CS7083 | Cast the left operand to a class type or `dynamic` |
| `nameof(this.X)` inside an attribute | VS 2026 18.3 and .NET 10.0.200 | Now disallowed | `nameof(X)` |
| `with(...)` as a collection-expression element at `LangVersion` 15 or higher | VS 2026 18.4 | Bound as collection construction arguments, not a method call | `@with(...)` to call a method named `with` |
| `(X.Y) when` in a switch-expression arm | VS 2026 18.4 | Parsed as a constant pattern plus a `when` clause, no longer a cast | None needed; patterns now parse as intended |
| `closed` as a type or alias name | VS 2026 18.10 | Error CS9380; member declarations may report CS1519 | `@closed` |
| `union` as a type name | VS 2026 18.10 | A declaration `union Name` parses as a union declaration (CS9370) | `@union` |

- The C# 15 page also lists items tagged C# 16 (pointer types allowed in safe contexts, `safe` modifier, more members requiring `unsafe`); they apply only with a newer `LangVersion` and are not covered here.
- Feature gates by version (`CS9327`, `CS9399`) are in [diagnostics/compiler-cs.md](diagnostics/compiler-cs.md#language-version-preview-and-runtime-gates).
- Library-side companion for the span change: the .NET 10 breaking change "C# 14 overload resolution with span parameters".

## SYSLIB obsoletions summary

Severity is a warning unless stated. Releases are shown only where the linked page states one. Full table: [obsoletions overview](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/obsoletions-overview).

| ID | Obsolete | Since | Fix |
|---|---|---|---|
| SYSLIB0001 | UTF-7 encoding | .NET 5 | UTF-8 |
| SYSLIB0002 (error) | `PrincipalPermissionAttribute` | .NET 5 | Authorization checks in code |
| SYSLIB0003 | Code access security | .NET 5 | Remove |
| SYSLIB0006 | `Thread.Abort` | .NET 5 | `CancellationToken` |
| SYSLIB0010 | Some remoting APIs | .NET 5 | gRPC or HTTP |
| SYSLIB0011 | `BinaryFormatter` serialization | .NET 5; types error from .NET 8; implementation removed .NET 9 | `System.Text.Json` |
| SYSLIB0012 | `Assembly.CodeBase` | .NET 5 | `Assembly.Location` |
| SYSLIB0013 | `Uri.EscapeUriString` | .NET 6 | `Uri.EscapeDataString` |
| SYSLIB0014 | `WebRequest`, `HttpWebRequest`, `WebClient`, `ServicePointManager` | .NET 6; `ServicePointManager` .NET 9 | `HttpClient` |
| SYSLIB0021 | `*CryptoServiceProvider`, `*Managed` types | .NET 6 | `Create()` on the base type |
| SYSLIB0023 | `RNGCryptoServiceProvider` | .NET 6 | `RandomNumberGenerator` |
| SYSLIB0024 | `AppDomain.CreateDomain`, `Unload` | .NET 6 | None |
| SYSLIB0039 | `SslProtocols.Tls`, `Tls11` | .NET 7 | `SslProtocols.None` |
| SYSLIB0041 | Default-hash `Rfc2898DeriveBytes` constructors | .NET 7 | `Pbkdf2` |
| SYSLIB0045 | Name-based crypto factories | .NET 7 | `Create()` |
| SYSLIB0050 | Formatter-based serialization infrastructure | .NET 8 | Avoid `ISerializable` designs |
| SYSLIB0051 | APIs supporting formatter-based serialization | .NET 8 | Do not call or extend |
| SYSLIB0053 | `AesGcm` without tag size | .NET 8 | Tag-size constructors |
| SYSLIB0054 | `Thread.VolatileRead`, `VolatileWrite` | .NET 9 | `Volatile` |
| SYSLIB0057 | `X509Certificate2` loading constructors, `Import` | .NET 9 | `X509CertificateLoader` |
| SYSLIB0058 | `SslStream` cipher properties | .NET 10 | `NegotiatedCipherSuite` |
| SYSLIB0059 | `SystemEvents.EventsThreadShutdown` | .NET 10 | `AppDomain.ProcessExit` |
| SYSLIB0060 | `Rfc2898DeriveBytes` constructors | .NET 10 | `Pbkdf2` |
| SYSLIB0061 | `Queryable.MaxBy`, `MinBy` with `IComparer<TSource>` | .NET 10 | `IComparer<TKey>` overloads |
| SYSLIB0062 | `XsltSettings.EnableScript` | .NET 10 | Do not enable |
| SYSLIB0063 | `NamedPipeClientStream` with `isConnected` | .NET 11 | Constructor without it |
| SYSLIB0064 | `RSACryptoServiceProvider.Encrypt` and `Decrypt` with `bool` | .NET 11 | `RSAEncryptionPadding` overloads |
| SYSLIB0065 | `AsnEncodedData.RawData` setter | .NET 11 | Constructor or `CopyFrom` |
| SYSLIB0066 | `IStartupValidator` | .NET 11 | `IAsyncStartupValidator` |

Other ids in the overview with no release stated on it: SYSLIB0004, 0005, 0007, 0008, 0009, 0015 to 0020, 0022, 0025 to 0038, 0040, 0042 to 0044, 0046 to 0049, 0052, 0055, 0056. Generator ids (`SYSLIB1xxx`) are in [diagnostics/platform-syslib-asp-il.md](diagnostics/platform-syslib-asp-il.md).

## Target frameworks out of support

As of 2026-12-02. Support dates and the TFM table also live in [runtime/versions.md](runtime/versions.md).

| TFM | Status | End of support | Action |
|---|---|---|---|
| `netcoreapp1.x` to `netcoreapp3.1` | Out of support | Past | Move to `net10.0`; do not start new work |
| `net5.0` | Out of support | 2022-05-10 | Move to `net10.0` |
| `net6.0` | Out of support | 2024-11-12 | Move to `net10.0` |
| `net7.0` | Out of support | 2024-05-14 | Move to `net10.0` |
| `net8.0` | Out of support since 2026-11-10 | 2026-11-10 | Move to `net10.0`; multi-target only while consumers need it |
| `net9.0` | Out of support since 2026-11-10 | 2026-11-10 | Move to `net10.0` |
| `net10.0` | Supported (LTS) | 2028-11-14 | Default for new work |
| `net11.0` | Supported (STS) | 2028-11-14 | Use when an `.NET 11` feature is needed |

- A project still on an out-of-support TFM receives no security fixes; library authors may keep `netstandard2.0` or `net8.0` only for consumer reach.
- Code-style and analyzer defaults follow the TFM; `AnalysisLevel` pins them: [diagnostics/analyzers-ca-ide.md](diagnostics/analyzers-ca-ide.md#configuring-severity).

## Sources

- [Obsolete features in .NET 5+ (SYSLIB and EXTOBS obsoletions)](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/obsoletions-overview)
- [SYSLIB0011: BinaryFormatter](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/syslib0011)
- [SYSLIB0014: WebRequest, WebClient, ServicePointManager](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/syslib0014)
- [SYSLIB0057: X509Certificate2 constructors](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/syslib0057)
- [SYSLIB0060: Rfc2898DeriveBytes constructors](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/syslib0060)
- [SYSLIB0066: IStartupValidator](https://learn.microsoft.com/en-us/dotnet/fundamentals/syslib-diagnostics/syslib0066)
- [Breaking change: BinaryFormatter removed in .NET 9](https://learn.microsoft.com/en-us/dotnet/core/compatibility/serialization/9.0/binaryformatter-removal)
- [Deserialization risks in use of BinaryFormatter and related types](https://learn.microsoft.com/en-us/dotnet/standard/serialization/binaryformatter-security-guide)
- [Breaking changes in .NET 10](https://learn.microsoft.com/en-us/dotnet/core/compatibility/10)
- [Breaking changes in .NET 11](https://learn.microsoft.com/en-us/dotnet/core/compatibility/11)
- [.NET 11 obsoletions with custom IDs](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/11/obsolete-apis)
- [.NET 10 obsoletions with custom IDs](https://learn.microsoft.com/en-us/dotnet/core/compatibility/core-libraries/10.0/obsolete-apis)
- [Breaking changes in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/8/overview)
- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [WebHostBuilder, IWebHost and WebHost are obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/webhostbuilder-deprecated)
- [Deprecation of WithOpenApi](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/withopenapi-deprecated)
- [ISystemClock is obsolete](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/8/isystemclock-obsolete)
- [ASPDEPR diagnostics overview](https://learn.microsoft.com/en-us/aspnet/core/diagnostics/aspdepr-ids)
- [C# compiler breaking changes since C# 13](https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/breaking-changes/compiler%20breaking%20changes%20-%20dotnet%2010)
- [C# compiler breaking changes since C# 14](https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/breaking-changes/compiler%20breaking%20changes%20-%20dotnet%2011)
- [SecureString class](https://learn.microsoft.com/en-us/dotnet/fundamentals/runtime-libraries/system-security-securestring)
- [Thread.Suspend](https://learn.microsoft.com/en-us/dotnet/api/system.threading.thread.suspend)
- [System.Data.SqlClient package deprecation announcement](https://techcommunity.microsoft.com/blog/sqlserver/announcement-system-data-sqlclient-package-is-now-deprecated/4227205)
- [.NET support policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core)
- [Migrate .NET apps from the in-process model to the isolated worker model (in-process end of support)](https://learn.microsoft.com/en-us/azure/azure-functions/migrate-dotnet-to-isolated-model)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
