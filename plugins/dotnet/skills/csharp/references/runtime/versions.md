# .NET Releases, Support and Target Frameworks

Release dates, support status, default C# version per release, headline runtime and library features, TFM naming, netstandard and multi-targeting guidance.
Applies to: .NET 5–11

## Contents

- [Release table](#release-table)
- [Support status today](#support-status-today)
- [Headline features by release](#headline-features-by-release)
- [TFM naming](#tfm-naming)
- [Preprocessor symbols](#preprocessor-symbols)
- [netstandard guidance](#netstandard-guidance)
- [Multi-targeting](#multi-targeting)
- [Polyfill caution](#polyfill-caution)
- [Sources](#sources)

## Release table

| Release | GA | Support type | End of support | Default C# | TFM |
|---|---|---|---|---|---|
| .NET 5 | 2020-11-10 | STS (called "Current" then) | 2022-05-10 | C# 9 | `net5.0` |
| .NET 6 | 2021-11-08 | LTS | 2024-11-12 | C# 10 | `net6.0` |
| .NET 7 | 2022-11-08 | STS | 2024-05-14 | C# 11 | `net7.0` |
| .NET 8 | 2023-11-14 | LTS | 2026-11-10 | C# 12 | `net8.0` |
| .NET 9 | 2024-11-12 | STS | 2026-11-10 | C# 13 | `net9.0` |
| .NET 10 | 2025-11-11 | LTS | 2028-11-14 | C# 14 | `net10.0` |
| .NET 11 | 2026-11-10 | STS | 2028-11-14 | C# 15 | `net11.0` |

- Even-numbered releases are LTS, odd-numbered are STS. The support policy page lists dates only; the LTS/STS label for .NET 5 follows that rule.
- Language-version mapping per TFM and the C# 15-on-`net10.0` caveat: [../language/versions.md](../language/versions.md).

## Support status today

- Out of support: .NET 5, 6, 7, and, since 2026-11-10, **.NET 8 and .NET 9**. No security patches; do not start new work on them.
- Supported: **.NET 10 (LTS, to 2028-11-14)** and **.NET 11 (STS, to 2028-11-14)**.
- Default for new production work: `net10.0` (LTS). Pick `net11.0` only when a `.NET 11` API or runtime feature is needed.
- Library authors: keep an out-of-support target (`net8.0`, `netstandard2.0`) only when consumers still need it; see [netstandard guidance](#netstandard-guidance).
- Re-verify dates against the support policy page before quoting them (see [Sources](#sources)).

## Headline features by release

Each line names the API, the file that covers it, and the release that introduced it. Gate every API on the project's lowest target framework.

### .NET 5

- `Half` and `Convert.ToHexString` — [numerics-dates.md](numerics-dates.md), [text-strings-regex-globalization.md](text-strings-regex-globalization.md)
- `GC.AllocateUninitializedArray`, pinned object heap arrays — [memory-spans-performance.md](memory-spans-performance.md)
- `CollectionsMarshal.AsSpan(List<T>)` — [collections-and-linq.md](collections-and-linq.md)
- Non-generic `TaskCompletionSource` — [async-threading-time.md](async-threading-time.md)
- ICU globalization APIs on Windows by default — [text-strings-regex-globalization.md](text-strings-regex-globalization.md)

### .NET 6

- `PriorityQueue<TElement,TPriority>`, `Chunk`, `MinBy`/`MaxBy`, `DistinctBy` — [collections-and-linq.md](collections-and-linq.md)
- `PeriodicTimer`, `Parallel.ForEachAsync`, `Task.WaitAsync`, `CancellationTokenSource.TryReset` — [async-threading-time.md](async-threading-time.md)
- `DateOnly`, `TimeOnly`, IANA time zone ids, `Random.Shared` — [numerics-dates.md](numerics-dates.md)
- `FileStreamOptions`, `RandomAccess`, `ZLibStream` — [io-files-compression.md](io-files-compression.md)
- JSON source generation, `IAsyncEnumerable<T>` streaming — [json-serialization.md](json-serialization.md)

### .NET 7

- Generic math (`INumber<T>`), `Int128`/`UInt128` — [numerics-dates.md](numerics-dates.md)
- `[GeneratedRegex]`, `RegexOptions.NonBacktracking`, `Regex.EnumerateMatches` — [text-strings-regex-globalization.md](text-strings-regex-globalization.md)
- `Order`/`OrderDescending` — [collections-and-linq.md](collections-and-linq.md)
- JSON polymorphism and contract customization — [json-serialization.md](json-serialization.md)
- `TarFile`, `Stream.ReadExactly`, `Directory.CreateTempSubdirectory` — [io-files-compression.md](io-files-compression.md)
- GC heap regions on 64-bit — [memory-spans-performance.md](memory-spans-performance.md)

### .NET 8

- `FrozenDictionary`/`FrozenSet` — [collections-and-linq.md](collections-and-linq.md)
- `SearchValues<T>`, `CompositeFormat`, `IUtf8SpanFormattable`, `Vector512<T>` — [memory-spans-performance.md](memory-spans-performance.md)
- `TimeProvider`, `CancellationTokenSource.CancelAsync`, `ConfigureAwaitOptions` — [async-threading-time.md](async-threading-time.md)
- `Random.GetItems`/`Shuffle` — [numerics-dates.md](numerics-dates.md)
- JSON naming policies (snake and kebab case), `JsonUnmappedMemberHandling` — [json-serialization.md](json-serialization.md)
- DATAS opt-in GC mode — [memory-spans-performance.md](memory-spans-performance.md)

### .NET 9

- `OrderedDictionary<TKey,TValue>`, `GetAlternateLookup`, `ReadOnlySet<T>`, `CountBy`/`AggregateBy`/`Index` — [collections-and-linq.md](collections-and-linq.md)
- `System.Threading.Lock`, `Task.WhenEach`, `Channel.CreateUnboundedPrioritized` — [async-threading-time.md](async-threading-time.md)
- `SearchValues<string>`, `params ReadOnlySpan<T>` overloads, expanded `TensorPrimitives`, DATAS on by default — [memory-spans-performance.md](memory-spans-performance.md)
- `Base64Url`, `Regex.EnumerateSplits`, `[GeneratedRegex]` on partial properties — [text-strings-regex-globalization.md](text-strings-regex-globalization.md)
- `JsonSerializerOptions.Web`, `JsonSchemaExporter`, `RespectNullableAnnotations`, `BinaryFormatter` removal — [json-serialization.md](json-serialization.md)
- zlib-ng backend, `ZLibCompressionOptions`, `BrotliCompressionOptions` — [io-files-compression.md](io-files-compression.md)
- `Guid.CreateVersion7`, `TimeSpan.From*` integer overloads, `BigMul` — [numerics-dates.md](numerics-dates.md)

### .NET 10 (LTS)

- `LeftJoin`/`RightJoin`, `Shuffle`, `Sequence`/`InfiniteSequence`, in-box `System.Linq.AsyncEnumerable`, `OrderedDictionary` index overloads — [collections-and-linq.md](collections-and-linq.md)
- JIT stack allocation of small arrays and delegates, struct-field escape analysis, array interface devirtualization, AVX10.2 — [memory-spans-performance.md](memory-spans-performance.md)
- `JsonSerializerOptions.Strict`, `AllowDuplicateProperties`, `PipeReader` deserialization — [json-serialization.md](json-serialization.md)
- Async ZIP APIs (`ZipFile.ExtractToDirectoryAsync`, `ZipArchive.CreateAsync`) — [io-files-compression.md](io-files-compression.md)
- `CompareOptions.NumericOrdering`, span-based `Normalize`, UTF-8 hex conversion — [text-strings-regex-globalization.md](text-strings-regex-globalization.md)
- `ISOWeek` `DateOnly` overloads — [numerics-dates.md](numerics-dates.md)
- Post-quantum algorithms (`MLKem`, `MLDsa`, `SlhDsa`) — [security-cryptography.md](security-cryptography.md)
- `WebSocketStream` — [networking-http.md](networking-http.md)
- Telemetry schema URLs, `ActivitySourceOptions` — [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md)
- Native AOT type preinitializer improvements — [../aot/overview-and-setup.md](../aot/overview-and-setup.md)

### .NET 11 (STS)

- `FullJoin` and tuple-returning joins — [collections-and-linq.md](collections-and-linq.md)
- Runtime-native async (`runtime-async=on`), JIT bounds-check and devirtualization work, SIMD lane APIs, new minimum CPU baseline — [memory-spans-performance.md](memory-spans-performance.md), [async-threading-time.md](async-threading-time.md)
- Zstandard (`ZstandardStream`), `StringStream` and other in-memory streams, tar format selection, ZIP CRC32 validation — [io-files-compression.md](io-files-compression.md)
- JSON union support and JSON Lines output — [json-serialization.md](json-serialization.md)
- `Rune` overloads on `string`, `StringBuilder.MoveChunks`, `RegexOptions.AnyNewLine` — [text-strings-regex-globalization.md](text-strings-regex-globalization.md)
- `Decimal32`/`Decimal64`/`Decimal128`, `Complex<T>`, `Random.NextInteger<T>` — [numerics-dates.md](numerics-dates.md)
- X25519 key exchange, AES key wrap — [security-cryptography.md](security-cryptography.md)
- Request-body compression, DNS record resolution — [networking-http.md](networking-http.md)
- NativeAOT faster interface dispatch — [../aot/overview-and-setup.md](../aot/overview-and-setup.md)

## TFM naming

| Target | TFM | Notes |
|---|---|---|
| Cross-platform | `net10.0` | Base TFM; use for libraries, ASP.NET Core, console apps |
| OS-specific | `net10.0-windows`, `-android`, `-ios`, `-maccatalyst`, `-macos`, `-tvos`, `-tizen`, `-browser` | Inherits every API of the base TFM and adds OS APIs |
| OS version suffix | `net10.0-ios18.7`, `net8.0-android34.0` | Selects reference assemblies, not the minimum runtime OS |
| Minimum runtime OS | `<SupportedOSPlatformVersion>` | Guard newer OS APIs with the platform compatibility analyzer |
| .NET Standard | `netstandard2.0`, `netstandard2.1` | No new versions will be released |
| .NET Framework | `net48`, `net481` | Old-style moniker without a dot |

- `net5.0` and later are one product: no separate `netcoreapp` TFM. `netcoreapp3.1` and older are .NET Core.
- OS-specific TFMs are `net5.0-windows` style (OS suffix), not `net5.0windows`.
- Default platform version (for example Android) is fixed per release; omit the suffix to use the latest bindings.
- Windows-only code (WinForms, WPF, registry) belongs in a `-windows` TFM project, not in `net10.0`.

```xml
<PropertyGroup>
    <TargetFrameworks>net10.0;net8.0;netstandard2.0</TargetFrameworks>
    <LangVersion>latest</LangVersion>
</PropertyGroup>
```

## Preprocessor symbols

Convert the TFM to upper case and replace `.` and `-` with `_`.

| Symbol | Defined when |
|---|---|
| `NET` | Any .NET 5+ target |
| `NET10_0` | Exactly `net10.0` (and its OS flavors) |
| `NET10_0_OR_GREATER` | `net10.0` and every later .NET 5+ target |
| `NETCOREAPP` | Any .NET Core or .NET 5+ target |
| `NETSTANDARD2_0` | Exactly `netstandard2.0` |
| `NETSTANDARD2_0_OR_GREATER` | netstandard targets only, not .NET implementations |
| `NETFRAMEWORK`, `NET48_OR_GREATER` | .NET Framework targets |
| `WINDOWS`, `ANDROID`, `IOS`, `BROWSER` | OS-specific TFM only |
| `IOS15_1_OR_GREATER` | OS-specific TFM with that platform version or later |

- `NETSTANDARD2_0_OR_GREATER` is false on `net10.0`; use `NET` or `NETCOREAPP` there, never `NETSTANDARD*`, to detect modern .NET.
- `DisableImplicitFrameworkDefines` turns the generated symbols off; leave it unset.

## netstandard guidance

- Microsoft: .NET 5+ removes the need for .NET Standard in most scenarios; no versions after 2.1 will ship, and .NET 5+ keeps supporting 2.1 and earlier.
- **Target `netstandard2.0`** only to share code with .NET Framework 4.6.1+ (4.7.2+ recommended by Microsoft for consuming netstandard libraries). It is the broadest-reach target.
- **`netstandard2.1`** is not supported by .NET Framework or UWP; it only helps Mono and .NET Core 3.x. Skip it and target `net10.0` instead.
- **`netstandard1.x`**: do not use; retarget to 2.0. Since .NET 9 the SDK warns on netstandard1.x.
- Application components and internal libraries: target the same `netX.0` as the app, not netstandard.
- Reusable NuGet library: `netstandard2.0` plus the current LTS (`net10.0`) is the common pairing; add `net8.0` only if consumers need it.
- `netstandard2.0` lacks `Span`-first BCL surface, `System.Threading.Lock`, `FrozenDictionary`, generic math, `[GeneratedRegex]`, and most APIs in this folder; expect `#if` blocks or package references (`System.Memory`, `System.Text.Json`, `System.Threading.Channels`, `Microsoft.Bcl.AsyncInterfaces`).
- `System.Linq.AsyncEnumerable` ships as a NuGet package for netstandard2.0 and .NET Framework and is in-box from `net10.0`.

## Multi-targeting

```csharp
public static class Hashing
{
    public static string ToHex(ReadOnlySpan<byte> data)
    {
#if NET9_0_OR_GREATER
        return Convert.ToHexStringLower(data);
#elif NET5_0_OR_GREATER
        return Convert.ToHexString(data).ToLowerInvariant();
#else
        return BitConverter.ToString(data.ToArray()).Replace("-", string.Empty).ToLowerInvariant();
#endif
    }
}
```

- Order branches from newest to oldest; the first match wins.
- Use `*_OR_GREATER` for API availability checks; use exact `NETn_0` only for a workaround tied to one release.
- Put conditional package references in the project file with `Condition="'$(TargetFramework)' == 'netstandard2.0'"`; never reference a netstandard-only package from a `net10.0` target.
- Test every target: the lowest target compiles different code than the highest. The project's lowest TFM decides which APIs unconditional code may use.
- Feature-detect at runtime with `OperatingSystem.IsWindows()` / `OperatingSystem.IsAndroidVersionAtLeast(...)` for OS-specific calls, and `Vector128.IsHardwareAccelerated` for SIMD; the platform compatibility analyzer reads these guards.
- Keep `#if` blocks small and behind a private helper so public API shape is identical on every target.
- AOT and trimming constraints per target: [../aot/overview-and-setup.md](../aot/overview-and-setup.md).

## Polyfill caution

- Polyfills (source packages or hand-copied `System.Index`, `IsExternalInit`, `RequiredMemberAttribute`, `Range`) make newer language features compile on old targets, not newer runtime behavior.
- Make polyfill types `internal` so two libraries in one app never export colliding public types.
- Prefer an official `Microsoft.Bcl.*` or `System.*` backport package over a hand-rolled copy when one exists (`Microsoft.Bcl.AsyncInterfaces`, `Microsoft.Bcl.HashCode`, `System.Memory`, `System.Text.Json`).
- A polyfilled API can be slower or semantically different from the in-box one (no vectorization, no `SearchValues`); do not assume parity.
- Do not polyfill APIs that depend on runtime support: `ref struct` generics (`allows ref struct`), `Lock`, runtime async, inline arrays.
- Library public surface must not expose a polyfilled type in signatures.
- When a polyfill is only needed for one API, an `#if` branch with a plain implementation is clearer and has no dependency.
- Details on `required`, `init` and compiler-support attributes: [../language/versions.md](../language/versions.md).

## Sources

- https://dotnet.microsoft.com/platform/support/policy/dotnet-core
- https://learn.microsoft.com/en-us/dotnet/standard/frameworks
- https://learn.microsoft.com/en-us/dotnet/standard/net-standard
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/overview
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/overview
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/api/system.linq.asyncenumerable

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
