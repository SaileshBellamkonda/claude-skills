# Memory, Spans and Performance

Span and Memory, pooling, `SearchValues`, formatting without allocation, SIMD, GC modes and settings, allocation avoidance, benchmarking.
Applies to: .NET 5–11

## Contents

- [Span and Memory rules](#span-and-memory-rules)
- [stackalloc and ArrayPool](#stackalloc-and-arraypool)
- [ReadOnlySequence and pipelines](#readonlysequence-and-pipelines)
- [string.Create and CompositeFormat](#stringcreate-and-compositeformat)
- [SearchValues](#searchvalues)
- [Span-based parsing and formatting](#span-based-parsing-and-formatting)
- [MemoryExtensions](#memoryextensions)
- [Vectorization](#vectorization)
- [GC modes and settings](#gc-modes-and-settings)
- [Array allocation APIs](#array-allocation-apis)
- [Avoiding allocations](#avoiding-allocations)
- [BenchmarkDotNet basics](#benchmarkdotnet-basics)
- [Runtime performance features by release](#runtime-performance-features-by-release)
- [Sources](#sources)

## Span and Memory rules

| Type | Lives on | Async-safe | Use for |
|---|---|---|---|
| `Span<T>`, `ReadOnlySpan<T>` | Stack only (`ref struct`) | No, not across `await`/`yield` | Synchronous slicing, parsing, formatting |
| `Memory<T>`, `ReadOnlyMemory<T>` | Anywhere | Yes | Async I/O, storing a slice in a field or class |
| `ReadOnlySequence<T>` | Anywhere | Yes | Multi-segment buffers (pipelines) |

- Parameters: take `ReadOnlySpan<T>` (not `T[]`/`string`) when you only read; `Span<T>` when you write. Callers pass arrays, strings, `stackalloc` and slices without copies.
- Never store a span in a field of a class; wrap with `Memory<T>` and call `.Span` at the use site.
- `string.AsSpan()`, `AsSpan(start, length)` and `Slice` are O(1) views; `Substring` allocates.
- A span over a `List<T>` (`CollectionsMarshal.AsSpan`) is invalidated by structural changes ([collections-and-linq.md](collections-and-linq.md)).
- `params ReadOnlySpan<T>` (C# 13, many BCL overloads since `.NET 9`) removes the implicit array for calls like `string.Join(", ", "a", "b", "c")`; recompiling on `.NET 9+` picks the span overloads.
- Language rules (`scoped`, `ref struct`, `allows ref struct`): [../language/memory-ref-and-unsafe.md](../language/memory-ref-and-unsafe.md).

```csharp
public static int CountComma(ReadOnlySpan<char> text)
{
    int count = 0;
    foreach (Range segment in text.Split(','))   // .NET 9+: allocation-free enumeration of ranges
    {
        if (!text[segment].IsWhiteSpace())
        {
            count++;
        }
    }

    return count;
}
```

## stackalloc and ArrayPool

```csharp
private const int STACK_LIMIT = 256;

public static string ToHexLower(ReadOnlySpan<byte> data)
{
    int length = data.Length * 2;
    char[]? rented = null;
    Span<char> buffer = length <= STACK_LIMIT
        ? stackalloc char[STACK_LIMIT]
        : (rented = ArrayPool<char>.Shared.Rent(length));
    try
    {
        Convert.TryToHexStringLower(data, buffer, out int written);   // .NET 9+
        return new string(buffer[..written]);
    }
    finally
    {
        if (rented is not null)
        {
            ArrayPool<char>.Shared.Return(rented);
        }
    }
}
```

- Keep `stackalloc` small (a few hundred bytes to about 1 KB), constant-bounded, never inside a loop, never sized from untrusted input without a cap.
- `Rent(n)` returns an array of at least `n` (often larger); always slice to the real length and never read stale contents. Rented arrays are not zeroed.
- `Return(array, clearArray: true)` for secrets; never use an array after returning it; never return twice.
- Return in `finally`. Do not pool arrays that escape to callers or to async work you do not await.
- `MemoryPool<T>.Shared.Rent(n)` returns an `IMemoryOwner<T>`: dispose to return it; use for `Memory<T>` based async code.
- `[SkipLocalsInit]` removes zero-initialization of `stackalloc`/locals; use only after measuring, and never when reading before writing.
- `System.Buffers.ArrayBufferWriter<T>` and `IBufferWriter<T>` are the writer-side abstraction for growing output (JSON writer, pipelines).

## ReadOnlySequence and pipelines

- `ReadOnlySequence<T>` represents data in one or more segments; use `SequenceReader<T>` to parse across segment boundaries without flattening.
- `System.IO.Pipelines` (`PipeReader`/`PipeWriter`) hands out sequences and advances consumed/examined positions; see [io-files-compression.md](io-files-compression.md).
- `.NET 11` `ReadOnlySequenceStream` exposes a `ReadOnlySequence<byte>` as a `Stream` without flattening.
- Fast path: `if (sequence.IsSingleSegment) { use sequence.FirstSpan; }`, otherwise copy to a pooled buffer or use `SequenceReader<T>`.

## string.Create and CompositeFormat

```csharp
public static string Mask(string value)
{
    ArgumentNullException.ThrowIfNull(value);
    return string.Create(value.Length, value, static (Span<char> destination, string source) =>
    {
        source.AsSpan().CopyTo(destination);
        int visible = Math.Min(4, destination.Length);
        destination[..^visible].Fill('*');
    });
}
```

- `string.Create` writes directly into the new string: one allocation, no intermediate `StringBuilder`. `TState` allows `ref struct` since `.NET 9`.
- `CompositeFormat` `.NET 8` parses a format string once for repeated formatting:

```csharp
private static readonly CompositeFormat _greeting = CompositeFormat.Parse("Hello, {0}! You have {1} messages.");

public static string Greet(string name, int count)
{
    return string.Format(CultureInfo.InvariantCulture, _greeting, name, count);
}
```

- Use `CompositeFormat` for repeated non-literal format strings (resource strings, localized text). For literal formats, interpolated strings already use handlers (`DefaultInterpolatedStringHandler`) and avoid boxing.
- Analyzer CA1863 suggests `CompositeFormat` where a cached format string is reused.

## SearchValues

`.NET 8` `SearchValues<T>` precomputes the fastest vectorized strategy for a fixed set. Create once, store in a `static readonly` field.

```csharp
private static readonly SearchValues<char> _separators = SearchValues.Create(" \t\r\n,;");
private static readonly SearchValues<string> _animals =
    SearchValues.Create(["cat", "mouse", "dog"], StringComparison.OrdinalIgnoreCase);   // .NET 9+

public static int FirstSeparator(ReadOnlySpan<char> text) => text.IndexOfAny(_separators);
public static int FirstAnimal(ReadOnlySpan<char> text) => text.IndexOfAny(_animals);
```

- `char`/`byte` sets: `.NET 8`. Substring sets (`SearchValues<string>`): `.NET 9`, ordinal or ordinal-ignore-case only.
- Prefer it over `IndexOfAny(char[])`, `Regex` for fixed alphabets, and `string.Split` for scanning.
- Creation is expensive; never create per call. `Regex` uses it internally.

## Span-based parsing and formatting

```csharp
Span<char> chars = stackalloc char[32];
if (12345.TryFormat(chars, out int written, "N0", CultureInfo.InvariantCulture))
{
    ReadOnlySpan<char> formatted = chars[..written];
}

Span<byte> utf8 = stackalloc byte[32];
if (12345.TryFormat(utf8, out int bytes, default, CultureInfo.InvariantCulture))   // IUtf8SpanFormattable, .NET 8+
{
    // write utf8[..bytes] straight to a stream or Utf8JsonWriter
}

int parsed = int.Parse("42".AsSpan(), NumberStyles.Integer, CultureInfo.InvariantCulture);
```

- `ISpanFormattable` (public since `.NET 6`) and `IUtf8SpanFormattable` (`.NET 8`) let a type format without `ToString()`. Implement both on hot value types: `TryFormat(Span<char>, out int, ReadOnlySpan<char>, IFormatProvider?)`.
- `ISpanParsable<T>`/`IUtf8SpanParsable<T>` (`.NET 7`/`.NET 8`) are the parse counterparts, used by generic math ([numerics-dates.md](numerics-dates.md)).
- `Span<char>.TryWrite(provider, $"...", out int written)` formats an interpolated string into a span (`.NET 6`).
- Culture: pass `CultureInfo.InvariantCulture` for machine-readable text ([text-strings-regex-globalization.md](text-strings-regex-globalization.md)).

## MemoryExtensions

- Search: `IndexOf`, `IndexOfAny`, `IndexOfAnyExcept`, `Contains`, `ContainsAny`, `Count`, `StartsWith`, `EndsWith`, `SequenceEqual`, `CommonPrefixLength` (`.NET 7`).
- Compare text: use the `StringComparison` overloads (`text.Equals(other, StringComparison.Ordinal)`, `CompareTo`, `StartsWith`).
- Transform: `Trim`, `TrimStart`, `TrimEnd`, `ToUpperInvariant(Span<char>)`, `Replace(span, old, new)`, `Reverse`.
- Split: `Split(',')` (range enumerator, `.NET 9`) and `Split(Span<Range>, char)` for a small known count (`.NET 8`).
- `StartsWith<T>(span, T)`/`EndsWith<T>(span, T)` single-element overloads: `.NET 9`.
- Write whole span to disk: `File.WriteAllText(path, ReadOnlySpan<char>)` `.NET 9` ([io-files-compression.md](io-files-compression.md)).

## Vectorization

- Prefer the portable API: `Vector128<T>`, `Vector256<T>`, `Vector512<T>` (`.NET 8`) and `Vector<T>`. Guard with `IsHardwareAccelerated`, keep a scalar tail loop.
- Platform intrinsics (`Avx2`, `Sse42`, `AdvSimd`, `Avx512F`, `Avx10v2` `.NET 10`) need `IsSupported` checks and a fallback; use only when the portable API cannot express the operation. `.NET 10` AVX10.2 support is off by default in the JIT until capable hardware exists.
- Before hand-vectorizing, use existing vectorized paths: `MemoryExtensions.IndexOf*`, `SequenceEqual`, `SearchValues`, `Span.Sum` style helpers in `System.Numerics.Tensors`.

```csharp
public static int Sum(ReadOnlySpan<int> values)
{
    int total = 0;
    int i = 0;
    if (Vector.IsHardwareAccelerated && values.Length >= Vector<int>.Count)
    {
        Vector<int> accumulator = Vector<int>.Zero;
        for (; i <= values.Length - Vector<int>.Count; i += Vector<int>.Count)
        {
            accumulator += new Vector<int>(values[i..]);
        }

        total = Vector.Sum(accumulator);
    }

    for (; i < values.Length; i++)
    {
        total += values[i];
    }

    return total;
}
```

- `TensorPrimitives` (package `System.Numerics.Tensors`): span-wide math (`Add`, `Multiply`, `Sum`, `CosineSimilarity`). `.NET 8` had about 40 `float`-only methods; `.NET 9` grew to nearly 200 generic overloads over `INumber<T>`-family interfaces with SIMD paths. `Tensor<T>` is stable in `.NET 10` (experimental in `.NET 9`).
- `.NET 11` adds cross-lane helpers on all vector types: `CreateGeometricSequence`, `CreateAlternatingSequence`, `CreateHarmonicSequence`, `Zip`/`Unzip`, `Concat*`, `Reverse`.
- `.NET 11` raises the minimum CPU baseline to x86-64-v2 and Windows Arm64 requires `LSE`; ReadyToRun images target newer instruction sets, so older CPUs may jit more at startup ([deployment-publishing.md](deployment-publishing.md)).

## GC modes and settings

| Setting | runtimeconfig / MSBuild | Default | Use |
|---|---|---|---|
| Server GC | `System.GC.Server` / `ServerGarbageCollection` | Workstation | Throughput on multi-core servers; one heap per core |
| Concurrent GC | `System.GC.Concurrent` / `ConcurrentGarbageCollection` | on | Background gen2 collections, shorter pauses; turn off for batch tools |
| DATAS | `System.GC.DynamicAdaptationMode` / `GarbageCollectionAdaptationMode` | on for Server GC since `.NET 9` (opt-in `.NET 8`) | Heap size follows live data; set `0` to disable |
| Conserve memory | `System.GC.ConserveMemory` (0-9) | 0 | Smaller heap, more frequent GCs |
| Heap hard limit | `System.GC.HeapHardLimit`, `HeapHardLimitPercent` | container-derived | Cap managed memory in containers |
| Heap count | `System.GC.HeapCount` | cores | Limit server GC heaps |
| Retain VM | `System.GC.RetainVM` / `RetainVMGarbageCollection` | off | Keep freed memory for reuse |
| LOH threshold | `System.GC.LOHThreshold` | 85,000 bytes | Raise to keep mid-size buffers off the LOH |

```xml
<PropertyGroup>
    <ServerGarbageCollection>true</ServerGarbageCollection>
    <ConcurrentGarbageCollection>true</ConcurrentGarbageCollection>
    <GarbageCollectionAdaptationMode>1</GarbageCollectionAdaptationMode>
</PropertyGroup>
```

- Settings without an MSBuild property go in `runtimeconfig.template.json` (`configProperties`) or a `RuntimeHostConfigurationOption` item. Environment variables use the `DOTNET_` prefix and hexadecimal values (`DOTNET_gcServer=1`, `DOTNET_GCHeapCount=c`).
- Workstation GC suits desktop and small services; Server GC suits dedicated multi-core servers. DATAS lets Server GC start with one heap and grow, trading 2-3% peak throughput for a much smaller working set in the Microsoft benchmark; disable it if throughput regresses.
- In a memory-limited container the heap hard limit percent defaults to 75% of the container limit.
- Heap regions replaced segments on 64-bit Windows and Linux in `.NET 7`.
- `GCSettings.LatencyMode` (for example `SustainedLowLatency`) and `GC.TryStartNoGCRegion(size)` tune pauses at run time; `GC.Collect()` is almost never right. `GC.RefreshMemoryLimit()` (`.NET 8`) re-reads a changed container limit.
- Arm64 gets the dynamic write-barrier implementation in `.NET 10`; Microsoft reports GC pause improvements of 8% to over 20% with the new defaults.
- Monitor: `GC.GetGCMemoryInfo()`, `GC.CollectionCount(n)`, `GC.GetTotalAllocatedBytes()`, `dotnet-counters` ([logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md)).

## Array allocation APIs

```csharp
byte[] scratch = GC.AllocateUninitializedArray<byte>(4096);        // .NET 5+: skips zeroing; contents are garbage
byte[] pinned = GC.AllocateArray<byte>(4096, pinned: true);        // .NET 5+: pinned object heap, for long-lived native interop buffers
```

- `AllocateUninitializedArray` zeroes only for reference-containing types or small sizes; write every element before reading.
- Pinned (POH) allocations are for buffers handed to native code for a long time; do not use for short-lived data. Interop details: [interop-native.md](interop-native.md).

## Avoiding allocations

| Source | Fix |
|---|---|
| Boxing (value type to `object`/interface, `params object[]`) | Generic methods, `IEquatable<T>`, `ISpanFormattable`, `params ReadOnlySpan<T>` |
| Closures and delegate creation | `static` lambdas, state parameters (`GetOrAdd(key, factory, arg)`), local `static` functions |
| `string` concat/`Substring`/`Split` | `AsSpan`, `Split` ranges, `string.Create`, pooled `StringBuilder` ([text-strings-regex-globalization.md](text-strings-regex-globalization.md)) |
| LINQ in hot paths | `for` loops, `CountBy`/`AggregateBy`, arrays/spans ([collections-and-linq.md](collections-and-linq.md)) |
| `async` methods that usually finish synchronously | Return `ValueTask<T>`; cache completed tasks ([async-threading-time.md](async-threading-time.md)) |
| Temporary arrays/lists | `ArrayPool`, `stackalloc`, reuse buffers, pre-size collections |
| Interface enumeration of `List<T>` | `foreach` over the concrete type |
| Large short-lived buffers (LOH, 85,000+ bytes) | Pool them; LOH is collected only in gen2 |

- Measure allocations (`[MemoryDiagnoser]`, `GC.GetAllocatedBytesForCurrentThread()`) before and after; do not optimize cold code.
- Value-type `Enumerator` structs (`List<T>.Enumerator`) are fine with `foreach`; boxing them (through `IEnumerable<T>`) is not.
- Mutable structs and large structs copied by value hurt more than they help; pass `in`/`ref readonly` for large readonly structs.
- `ConfigureAwait(false)` does not reduce allocations; it avoids context capture.

## BenchmarkDotNet basics

```csharp
[MemoryDiagnoser]
public class ParseBenchmarks
{
    private const string INPUT = "12345";

    [Benchmark(Baseline = true)]
    public int ParseSubstring() => int.Parse(INPUT.Substring(0, 3));

    [Benchmark]
    public int ParseSpan() => int.Parse(INPUT.AsSpan(0, 3));
}

// Program.cs
BenchmarkRunner.Run<ParseBenchmarks>();
```

- Run in `Release`, without a debugger attached (`dotnet run -c Release`); results from Debug builds are meaningless.
- `[MemoryDiagnoser]` adds allocation columns; `[Params(...)]` varies inputs; `[GlobalSetup]` prepares data outside the measured region.
- Return or consume results so the JIT cannot remove the work; mark a `[Benchmark(Baseline = true)]` to get ratios.
- Compare runtimes with `[SimpleJob(RuntimeMoniker.Net90)]`-style jobs when migrating.
- Microbenchmarks mislead about GC behavior under load; confirm with `dotnet-counters` and production-like traffic.

## Runtime performance features by release

| Release | Feature (from official what's-new pages) |
|---|---|
| `.NET 7` | GC heap regions (64-bit) |
| `.NET 8` | `Vector512<T>`, `SearchValues<T>`, `CompositeFormat`, DATAS opt-in |
| `.NET 9` | Object stack allocation for boxes, `SearchValues<string>`, DATAS on by default, `TensorPrimitives` expansion, loop optimizations |
| `.NET 10` | Stack allocation of small fixed-size arrays (value and reference element types), escape analysis for local struct fields and delegates, array interface method devirtualization and enumeration de-abstraction, graph-based loop inversion, 3-opt block layout, improved inlining (try/finally, profile data), better struct-argument register promotion, Arm64 write barrier |
| `.NET 11` | Runtime-native async, bounds-check elimination for `i + cns < len` and empty-span guards, generic virtual method devirtualization, constant-folded `SequenceEqual`, faster `Math.BigMul`, hardware FP16 for `Half`, ReadyToRun-specialized `Comparer<T>.Default`/`EqualityComparer<T>.Default` (up to 20x on default-comparer collection operations), faster `Guid.NewGuid()` on Linux |

- Closures were still heap-allocated in `.NET 10`; only the delegate object could be stack allocated.
- `.NET 11` runtime async: enable per project with `<Features>runtime-async=on</Features>` on `net11.0`; opt out with `<UseRuntimeAsync>false</UseRuntimeAsync>`. The runtime libraries are compiled with it. It changes live stack traces and allocation behavior, not C# semantics ([async-threading-time.md](async-threading-time.md)).
- `.NET 11` async continuations that have no `ExecutionContext` state to restore skip capture and restore.
- Write plain code first; these JIT gains apply to ordinary loops, enumerators and small arrays without code changes.
- Trimming and Native AOT interactions with reflection-heavy performance tricks: [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/runtime
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/runtime
- https://learn.microsoft.com/en-us/dotnet/core/runtime-config/garbage-collector
- https://learn.microsoft.com/en-us/dotnet/standard/garbage-collection/datas
- https://learn.microsoft.com/en-us/dotnet/standard/memory-and-spans/
- https://benchmarkdotnet.org/

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
