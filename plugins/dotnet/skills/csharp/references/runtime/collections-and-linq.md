# Collections and LINQ

Generic, frozen, immutable and concurrent collections, dictionary and span interop, and LINQ operators by release.
Applies to: .NET 5–11

## Contents

- [Choosing a collection](#choosing-a-collection)
- [List, Dictionary, HashSet, Queue, Stack](#list-dictionary-hashset-queue-stack)
- [PriorityQueue](#priorityqueue)
- [OrderedDictionary](#ordereddictionary)
- [Frozen collections](#frozen-collections)
- [Immutable collections](#immutable-collections)
- [Concurrent collections](#concurrent-collections)
- [Alternate lookups](#alternate-lookups)
- [CollectionsMarshal](#collectionsmarshal)
- [LINQ operators by release](#linq-operators-by-release)
- [Joins](#joins)
- [AsyncEnumerable](#asyncenumerable)
- [Deferred execution pitfalls](#deferred-execution-pitfalls)
- [Performance tips](#performance-tips)
- [Sources](#sources)

## Choosing a collection

| Need | Use | Tag |
|---|---|---|
| Ordered, index access | `List<T>` | |
| Key lookup, mutable | `Dictionary<TKey,TValue>` | |
| Key lookup, built once, read many | `FrozenDictionary<TKey,TValue>` | `.NET 8+` |
| Unique membership | `HashSet<T>`; read-only static: `FrozenSet<T>` | `.NET 8+` for frozen |
| Insertion order plus key lookup | `OrderedDictionary<TKey,TValue>` | `.NET 9+` |
| FIFO / LIFO | `Queue<T>` / `Stack<T>` | |
| Best-priority-first | `PriorityQueue<TElement,TPriority>` | `.NET 6+` |
| Thread-safe map | `ConcurrentDictionary<TKey,TValue>` | |
| Async producer-consumer | `System.Threading.Channels` ([async-threading-time.md](async-threading-time.md)) | |
| Snapshot safe to share | `ImmutableArray<T>`, `ImmutableDictionary<TKey,TValue>` | |
| Read-only view of a set | `ReadOnlySet<T>` | `.NET 9+` |

- Expose `IReadOnlyList<T>`, `IReadOnlyCollection<T>`, `IReadOnlyDictionary<TKey,TValue>` from APIs; return the concrete type from private code.
- Accept `IEnumerable<T>` only when a single forward pass is enough; accept `IReadOnlyCollection<T>` when `Count` helps.
- Collection expressions (`[1, 2, 3]`) work for all of these; see [../language/collections-tuples-ranges.md](../language/collections-tuples-ranges.md).

## List, Dictionary, HashSet, Queue, Stack

```csharp
List<int> numbers = new(capacity: 1_000);   // size up front when known
numbers.EnsureCapacity(2_000);              // .NET 6+

Dictionary<string, int> counts = new(StringComparer.Ordinal);
if (!counts.TryAdd("a", 1))                 // one hash lookup instead of ContainsKey + Add
{
    counts["a"]++;
}

int hits = counts.GetValueOrDefault("missing", 0);   // CollectionExtensions
HashSet<int> seen = [];
bool added = seen.Add(42);                           // false when already present
```

- Pass a comparer for string keys; the default is ordinal for `Dictionary<string,...>`, but say it. Case-insensitive: `StringComparer.OrdinalIgnoreCase`.
- `TryGetValue` over `ContainsKey` followed by the indexer.
- Never mutate a collection while enumerating it; `List<T>`/`Dictionary` throw `InvalidOperationException`. `Dictionary.Remove` during enumeration is allowed on .NET Core 3.0+, but do not rely on it for other types.
- `Dictionary` is not thread-safe, even for concurrent read plus write.
- Keys must have stable `GetHashCode`/`Equals`; do not mutate a key after insertion. Records and `(int, int)` tuples are safe keys.
- `Queue<T>.TryDequeue` and `Stack<T>.TryPop` avoid exceptions on empty.
- `.NET 11` adds `EqualityComparer<T>.Create(...)` (comparer from a key selector, optional inner `IEqualityComparer<TKey>`), `BitArray` constructors over `ReadOnlySpan<bool>`/`<byte>`/`<int>` and `BitArray.PopCount()`.
- `List<T>.Remove` is O(n); removing many: `RemoveAll(predicate)`.
- Sort: `list.Sort(Comparison<T>)` is unstable; use LINQ `OrderBy` (stable) when equal-key order matters.

## PriorityQueue

`.NET 6` min-heap: smallest priority dequeues first. No ordering among equal priorities.

```csharp
PriorityQueue<string, int> queue = new();
queue.Enqueue("low", 10);
queue.Enqueue("urgent", 1);

if (queue.TryDequeue(out string? item, out int priority))
{
    Console.WriteLine($"{item} ({priority})");   // urgent (1)
}
```

- `Remove(element, out removedElement, out removedPriority, comparer)` `.NET 9` is O(n); emulate a priority update with remove plus enqueue. Not thread-safe.
- Max-heap: pass `Comparer<int>.Create((a, b) => b.CompareTo(a))`.
- Concurrent consumers needing ordering: `Channel.CreateUnboundedPrioritized<T>()` `.NET 9` ([async-threading-time.md](async-threading-time.md)).

## OrderedDictionary

`.NET 9` `System.Collections.Generic.OrderedDictionary<TKey,TValue>`: keeps insertion order, O(1) key lookup, O(n) `Insert`/`RemoveAt`.

```csharp
OrderedDictionary<string, int> map = new()
{
    ["a"] = 1,
    ["b"] = 2,
};
map.Insert(0, "z", 0);
KeyValuePair<string, int> first = map.GetAt(0);
map.SetAt(1, 99);

if (!map.TryAdd("a", 1, out int index))     // .NET 10 overload returns the entry index
{
    map.SetAt(index, map.GetAt(index).Value + 1);
}
```

- Prefer it over the non-generic `System.Collections.Specialized.OrderedDictionary`.
- `JsonObject` uses it for property order (`.NET 9`); see [json-serialization.md](json-serialization.md).

## Frozen collections

`.NET 8` `System.Collections.Frozen`: creation is expensive, lookups are faster than `Dictionary`/`HashSet`. Build once at startup, never per request.

```csharp
private static readonly FrozenDictionary<string, int> _codes =
    new Dictionary<string, int> { ["ok"] = 200, ["missing"] = 404 }
        .ToFrozenDictionary(StringComparer.OrdinalIgnoreCase);

private static readonly FrozenSet<string> _verbs =
    new[] { "GET", "POST", "PUT" }.ToFrozenSet(StringComparer.OrdinalIgnoreCase);
```

- Use for static lookup tables, option sets, routing tables. Do not use when the data changes.
- Supply the comparer at creation; the optimizer picks a strategy from it and the keys.
- Lookups with `ReadOnlySpan<char>`: see [Alternate lookups](#alternate-lookups).

## Immutable collections

`System.Collections.Immutable`: thread-safe snapshots; every change returns a new instance.

```csharp
ImmutableArray<int> values = [1, 2, 3];
ImmutableArray<int> more = values.Add(4);

ImmutableDictionary<string, int>.Builder builder = ImmutableDictionary.CreateBuilder<string, int>();
builder.Add("a", 1);
ImmutableDictionary<string, int> dictionary = builder.ToImmutable();
```

- `ImmutableArray<T>` is a struct over an array: fastest reads, O(n) adds. Check `IsDefault` (default instance throws on use).
- Use a builder (`ToBuilder()`) for bulk edits; each `Add` on the immutable type copies.
- `ImmutableList<T>` is a tree: O(log n) edits, slower reads; prefer `ImmutableArray<T>` unless editing often.
- Immutable is not the same as frozen: immutable supports cheap derived copies, frozen only fast reads.

## Concurrent collections

```csharp
ConcurrentDictionary<string, int> hits = new();
hits.AddOrUpdate("home", 1, static (key, current) => current + 1);

int value = hits.GetOrAdd("home", static (key, argument) => argument, 10);   // factory with argument: no closure
```

- `GetOrAdd`/`AddOrUpdate` factories can run more than once under contention and the result is discarded for losers; keep them side-effect free, or store `Lazy<T>` values for once-only creation.
- Pass state through the `factoryArgument` overloads and `static` lambdas to avoid closure allocations.
- `Count`, `Keys`, `Values`, enumeration lock or snapshot; avoid in hot paths.
- `ConcurrentQueue<T>`, `ConcurrentStack<T>`, `ConcurrentBag<T>`: lock-free; `BlockingCollection<T>` blocks threads, so prefer `Channel<T>` for async code.
- .NET 11 fixes `ConcurrentQueue<T>.TryDequeue`/`TryPeek` spuriously reporting empty while a segment is frozen during growth; on earlier versions do not treat a single `false` as proof of emptiness under heavy concurrent growth.

## Alternate lookups

`.NET 9` look up string keys with a span, with no string allocation. The comparer must implement `IAlternateEqualityComparer<TAlternate,TKey>`; `StringComparer` does for `ReadOnlySpan<char>`.

```csharp
Dictionary<string, int> counts = new(StringComparer.OrdinalIgnoreCase);
Dictionary<string, int>.AlternateLookup<ReadOnlySpan<char>> lookup =
    counts.GetAlternateLookup<ReadOnlySpan<char>>();

ReadOnlySpan<char> word = "Hello".AsSpan();
lookup[word] = lookup.TryGetValue(word, out int count) ? count + 1 : 1;
```

- `HashSet<T>.GetAlternateLookup<TAlternate>()` follows the same shape.
- Use `TryGetAlternateLookup` to avoid an exception when the comparer lacks support. Check each collection's API reference before assuming other collection types expose it.
- Combine with `Regex.EnumerateSplits` and `MemoryExtensions.Split` for allocation-free word counting ([text-strings-regex-globalization.md](text-strings-regex-globalization.md)).

## CollectionsMarshal

`System.Runtime.InteropServices.CollectionsMarshal` trades safety for speed.

```csharp
List<int> list = [1, 2, 3];
Span<int> span = CollectionsMarshal.AsSpan(list);   // .NET 5+
span[0] = 10;                                        // writes through; do not Add/Remove while holding the span

Dictionary<string, int> map = new();
ref int slot = ref CollectionsMarshal.GetValueRefOrAddDefault(map, "k", out bool exists);   // .NET 6+
slot++;                                              // one lookup instead of two
```

- `GetValueRefOrNullRef` `.NET 6` returns a null ref when absent; test with `Unsafe.IsNullRef(ref ...)`.
- The span/ref is invalidated by any structural change (growth, rehash); never keep it across `Add`, `Remove`, `await` or `yield`.
- Use only where a profile shows the double lookup or the copy matters.

## LINQ operators by release

| Operator | Tag | Note |
|---|---|---|
| `Chunk`, `MinBy`, `MaxBy`, `DistinctBy`, `ExceptBy`, `IntersectBy`, `UnionBy` | `.NET 6+` | `MinBy`/`MaxBy` replace `OrderBy(...).First()` |
| `Take(Range)`, `ElementAt(Index)`, `FirstOrDefault(defaultValue)`, `TryGetNonEnumeratedCount` | `.NET 6+` | |
| `Order()`, `OrderDescending()` | `.NET 7+` | Sort elements without a key selector |
| `CountBy`, `AggregateBy`, `Index` | `.NET 9+` | No intermediate `IGrouping` allocations |
| `LeftJoin`, `RightJoin` | `.NET 10` | Selector overloads; tuple overloads in `.NET 11` |
| `Shuffle`, `Sequence`, `InfiniteSequence` | `.NET 10` | `Shuffle` is not cryptographically secure |
| `FullJoin`, tuple `Join`/`GroupJoin` | `.NET 11` | |

```csharp
string[] words = ["alpha", "beta", "alpha"];
foreach (KeyValuePair<string, int> pair in words.CountBy(static w => w))      // .NET 9+
{
    Console.WriteLine($"{pair.Key}: {pair.Value}");
}

foreach (int[] batch in Enumerable.Range(1, 10).Chunk(4))                     // .NET 6+: 4, 4, 2
{
    Console.WriteLine(string.Join(",", batch));
}

foreach ((int index, string word) in words.Index())                           // .NET 9+
{
    Console.WriteLine($"{index}: {word}");
}

IEnumerable<int> evens = Enumerable.Sequence(0, 20, 2);                       // .NET 10: inclusive end, requires INumber<T>
IEnumerable<string> random = words.Shuffle();                                 // .NET 10
```

- `AggregateBy(keySelector, seed, func)` returns `KeyValuePair<TKey,TAccumulate>` per key.
- `Sequence` throws `ArgumentOutOfRangeException` for NaN, a step direction that never reaches the end, or zero step with unequal bounds.
- Prefer `OrderBy(...).ThenBy(...)` over two `OrderBy` calls; the second sort discards the first.

## Joins

```csharp
// .NET 10: selector overload; the inner element is null when there is no match.
IEnumerable<(string Name, string? Category)> rows = products.LeftJoin(
    categories,
    static p => p.CategoryId,
    static c => c.Id,
    static (p, c) => (p.Name, c?.Name));

// .NET 11: tuple overloads, no result selector. Missing side is default.
foreach ((Product product, Category? category) in products.LeftJoin(categories, p => p.CategoryId, c => c.Id))
{
    Console.WriteLine($"{product.Name}: {category?.Name ?? "none"}");
}
```

- Before `.NET 10` a left join is `GroupJoin(...)` plus `SelectMany(..., DefaultIfEmpty())`; keep that on older targets.
- `FullJoin` `.NET 11` yields both unmatched outer and unmatched inner elements; both tuple members are nullable.
- All joins hash the inner sequence once and stream the outer one; put the smaller sequence on the inner side.
- EF Core translates its own LINQ provider surface; do not assume client-side operators translate to SQL.

## AsyncEnumerable

`.NET 10` ships `System.Linq.AsyncEnumerable` in-box (namespace `System.Linq`); earlier targets use the NuGet package of the same name.

```csharp
IAsyncEnumerable<int> source = AsyncEnumerable.Range(1, 5);

List<string> results = await source
    .Select(static x => x * 2)
    .Select(static x => x.ToString())
    .ToListAsync(cancellationToken);
```

- The surface mirrors `Enumerable`: `Where`, `Select`, `Take`, `FirstOrDefaultAsync`, `ToListAsync`, `ToArrayAsync`, `CountAsync`, joins (including `FullJoin` on `.NET 11`) and more.
- Terminal operators return `ValueTask<T>` and take a `CancellationToken`.
- Producing async streams: `async IAsyncEnumerable<T>` with `[EnumeratorCancellation]` ([../language/async-and-iterators.md](../language/async-and-iterators.md)).
- Consuming with a token: `await foreach (T item in source.WithCancellation(cancellationToken).ConfigureAwait(false))`.

## Deferred execution pitfalls

- A LINQ query runs every time it is enumerated; `Where`, `Select`, `OrderBy` and friends only build a pipeline.

```csharp
// Avoid: enumerates the database/file/computation twice.
IEnumerable<Order> pending = LoadOrders().Where(static o => !o.Shipped);
int count = pending.Count();
foreach (Order order in pending)
{
    Process(order);
}

// Prefer: materialize once.
List<Order> pendingList = LoadOrders().Where(static o => !o.Shipped).ToList();
```

- Analyzer CA1851 flags possible multiple enumeration; fix by materializing or accepting `IReadOnlyCollection<T>`.
- Captured variables are read at enumeration time, not at query-definition time. Changing the source or a captured local between definition and enumeration changes the result.
- Returning an `IEnumerable<T>` backed by a disposed resource (context, stream) fails later; materialize before the `using` ends.
- `yield return` methods validate arguments lazily; split into a checking wrapper plus a private iterator.
- Exceptions thrown inside selectors surface at enumeration, not at the call site.
- `ToDictionary` throws on duplicate keys; use `ToLookup` or `GroupBy` when keys may repeat.
- `Single` throws on zero or many; `First` throws on zero; the `OrDefault` forms return `default`.

## Performance tips

- Prefer `Count`/`Length` properties to `Count()`; `Any()` to `Count() > 0`.
- `TryGetNonEnumeratedCount(out int count)` `.NET 6` avoids enumeration when the count is known.
- `list.Contains` is O(n): use a `HashSet<T>` or `FrozenSet<T>` for repeated membership tests.
- Replace `OrderBy(x => x.Key).First()` with `MinBy`; `Where(p).First()` with `First(p)`; `Select(...).ToList()` on arrays with `Array.ConvertAll`.
- LINQ allocates enumerators and delegates; in hot paths use `for`/`foreach` over arrays and `List<T>` (or spans) and `static` lambdas to avoid closure allocation.
- `foreach` over `List<T>` is fast; over `IEnumerable<T>` it boxes the enumerator. Since .NET 10 the JIT devirtualizes array enumeration more often, but do not rely on it ([memory-spans-performance.md](memory-spans-performance.md)).
- `CountBy`/`AggregateBy` beat `GroupBy(...).Select(g => new { g.Key, g.Count() })` on allocation.
- Pre-size: `new List<T>(capacity)`, `new Dictionary<K,V>(capacity)`, `ToList` on a sized source already does.
- Parallel LINQ (`AsParallel`) pays off only for CPU-bound, large, order-insensitive work; measure first.
- Native AOT and trimming: LINQ over value types is fine; generic virtual method instantiation over value types can bloat or fail ([../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md)).

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries
- https://learn.microsoft.com/en-us/dotnet/api/system.linq.enumerable.leftjoin
- https://learn.microsoft.com/en-us/dotnet/api/system.linq.enumerable.fulljoin
- https://learn.microsoft.com/en-us/dotnet/api/system.linq.enumerable.sequence
- https://learn.microsoft.com/en-us/dotnet/api/system.linq.enumerable.shuffle
- https://learn.microsoft.com/en-us/dotnet/api/system.linq.asyncenumerable
- https://learn.microsoft.com/en-us/dotnet/api/system.collections.frozen

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
