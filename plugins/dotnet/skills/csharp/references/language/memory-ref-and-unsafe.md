# Memory, ref and unsafe

Value and reference semantics, `ref`/`in`/`ref readonly`, `ref struct`, `scoped`, spans, `stackalloc`, inline arrays, unsafe code, pointers, function pointers, memory-safety preview.

Applies to: C# 7–15

## Contents

- [Value and reference semantics](#value-and-reference-semantics)
- [ref locals and ref returns](#ref-locals-and-ref-returns)
- [Parameter modifiers](#parameter-modifiers)
- [ref struct](#ref-struct)
- [ref fields, scoped and UnscopedRef](#ref-fields-scoped-and-unscopedref)
- [ref struct interfaces and allows ref struct](#ref-struct-interfaces-and-allows-ref-struct)
- [Spans and implicit span conversions](#spans-and-implicit-span-conversions)
- [stackalloc](#stackalloc)
- [Inline arrays](#inline-arrays)
- [Unsafe code and pointers](#unsafe-code-and-pointers)
- [Fixed statements and fixed-size buffers](#fixed-statements-and-fixed-size-buffers)
- [Function pointers](#function-pointers)
- [SkipLocalsInit](#skiplocalsinit)
- [Memory-safety rules preview](#memory-safety-rules-preview)
- [Pitfalls](#pitfalls)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Value and reference semantics

- A class variable holds a reference: assignment, argument passing and return copy the **reference**. A struct variable holds the data: they copy the **value**.
- Prefer `readonly struct` (or `readonly record struct`) for small immutable data; mutable structs copy on every assignment and surprise callers.
- Passing a large struct (more than about 16 bytes) by value copies it: pass by `in` or `ref readonly`, or use a class when it is big and mutable.
- Boxing allocates when a struct converts to `object` or an interface; generics with constraints avoid it.
- `ref struct` types can never live on the heap, which is what makes `Span<T>` safe.

## ref locals and ref returns

`C# 7` A `ref` local aliases another variable; a `ref` return hands the caller an alias instead of a copy. `C# 7.3` ref locals can be reassigned.

```csharp
int[] numbers = [10, 20, 30, 40];

ref int found = ref FindFirst(numbers, 30);
found = 0;                                   // numbers is now [10, 20, 0, 40]

ref int cursor = ref numbers[0];
cursor = ref numbers[2];                     // C# 7.3: ref reassignment
ref readonly int view = ref numbers[1];      // alias that cannot be written

static ref int FindFirst(int[] values, int target)
{
    for (int i = 0; i < values.Length; i++)
    {
        if (values[i] == target)
        {
            return ref values[i];
        }
    }

    throw new InvalidOperationException("Not found.");
}
```

- A ref return must point to storage that outlives the method (a field, an array element, a `ref` argument); returning a local is an error (CS8168).
- Not allowed in `async` methods; cannot return a constant, a property's by-value result or the literal `null`.
- The caller must store the result in a `ref` local to keep the alias; a normal local copies the value.
- `ref readonly` returns expose large structs in collections without copying and without allowing mutation.
- Conditional ref (`C# 7.2`): `ref int target = ref (flag ? ref a : ref b);`.

## Parameter modifiers

| Modifier | Direction | Caller must | Since |
|---|---|---|---|
| (none) | by value | pass a value | 1 |
| `ref` | read and write alias | pass an initialized variable with `ref` | 1 |
| `out` | write; assigned before return | pass a variable with `out` (inline `out int n` allowed) | 1 |
| `in` | read-only alias | `in` optional at the call site; a temporary is made for non-variables | 7.2 |
| `ref readonly` | read-only alias | pass with `ref` or `in`; a value or no modifier warns | 12 |

```csharp
public readonly record struct Point3D(double X, double Y, double Z);

public static double Distance(in Point3D a, in Point3D b)             // large readonly struct: no copy
{
    double dx = a.X - b.X;
    double dy = a.Y - b.Y;
    double dz = a.Z - b.Z;
    return Math.Sqrt((dx * dx) + (dy * dy) + (dz * dz));
}

public static double Length(ref readonly Point3D point) => Math.Sqrt((point.X * point.X) + (point.Y * point.Y) + (point.Z * point.Z));   // C# 12: pass a variable with ref or in
```

- Use `in` for `readonly struct` parameters larger than about 16 bytes; on a non-readonly struct a non-readonly member call through `in` makes a defensive copy (mark members `readonly`).
- Use `ref readonly` for APIs that took `ref` only to avoid copies: callers must pass a variable, which is clearer than `in`'s optional keyword.
- `out` suits `TryX` patterns; prefer tuples or small record structs for new APIs that return several values.
- A lambda cannot capture `ref`, `in` or `out` parameters; `async` methods cannot declare them.

## ref struct

`C# 7.2` `ref struct` types live only on the stack (or inside other ref structs). The compiler enforces:

- no array element type, no field of a class or non-`ref` struct;
- no boxing to `object` or `System.ValueType`;
- no capture by a lambda or local function;
- not a type argument, unless the parameter says `allows ref struct` (C# 13);
- in `async` methods a `ref struct` variable cannot share a block with an `await` (before C# 13: not allowed at all);
- in iterators it cannot be live across a `yield return` (before C# 13: not allowed at all).

```csharp
public readonly ref struct ConversionRequest(double rate, ReadOnlySpan<double> values)
{
    public double Rate { get; } = rate;

    public ReadOnlySpan<double> Values { get; } = values;
}
```

- Write `readonly ref struct` (`readonly` first). `record struct` cannot be a `ref struct`.
- A disposable ref struct follows the pattern (accessible parameterless `void Dispose()`); `using` works with it. C# 13 also lets it implement `IDisposable`, but the pattern method wins.
- BCL examples: `Span<T>`, `ReadOnlySpan<T>`, `Utf8JsonReader`.

## ref fields, scoped and UnscopedRef

`C# 11` A `ref struct` may hold a `ref` field (how `Span<T>` is built). The compiler ensures the stored reference cannot outlive its referent.

```csharp
public ref struct IntWindow
{
    private ref int _first;                 // may be null: check with Unsafe.IsNullRef(ref _first)
    private readonly int _length;

    public IntWindow(ref int first, int length)
    {
        _first = ref first;
        _length = length;
    }
}
```

| Form | Meaning |
|---|---|
| `readonly ref T f` | ref-reassign only in a constructor or `init`; value assignable where access allows |
| `ref readonly T f` | value never assignable; ref reassignment allowed |
| `readonly ref readonly T f` | ref reassignment only in a constructor or `init`; value never assignable |

`scoped` (`C# 11`) restricts a `ref` or `ref struct` parameter or local so its reference cannot escape the method, which lets callers pass stack data safely:

```csharp
static int Sum(scoped ReadOnlySpan<int> values)      // values cannot be returned or stored
{
    int total = 0;
    foreach (int value in values)
    {
        total += value;
    }

    return total;
}

public struct Counter
{
    private int _value;

    [UnscopedRef]                                    // System.Diagnostics.CodeAnalysis
    public ref int Value => ref _value;
}
```

- Implicitly `scoped`: `this` in struct instance methods, `ref` parameters of `ref struct` type, and `out` parameters. `[UnscopedRef]` lifts that.
- Default to `scoped` on span parameters you neither return nor store: callers may then pass stack-allocated spans.
- Ref-safety errors (CS8352 and relatives) mean a reference could outlive its storage; fix the data flow instead of casting around it.

## ref struct interfaces and allows ref struct

`C# 13` A `ref struct` may implement interfaces and may be a type argument when the parameter declares the anti-constraint `allows ref struct`.

```csharp
public interface IWriter
{
    void Write(ReadOnlySpan<byte> data);
}

public static void WriteAll<TWriter>(ref TWriter writer, ReadOnlySpan<byte> data)
    where TWriter : IWriter, allows ref struct         // ref structs can implement IWriter; the anti-constraint goes last
{
    writer.Write(data);
}
```

- A `ref struct` **cannot be converted to an interface type** (that is boxing); it is reachable only through a generic parameter that `allows ref struct`.
- It must implement every instance interface member, even ones with a default implementation. A default member later added to an interface in another assembly breaks the
  `ref struct` at recompile (it must now implement it) and at run time if not recompiled.
- Constraint details: [generics.md](generics.md#allows-ref-struct).

## Spans and implicit span conversions

`Span<T>` (read/write) and `ReadOnlySpan<T>` are ref structs over contiguous memory: arrays, `stackalloc`, native memory, string chars. Slicing does not copy.

`C# 14` The language recognizes spans: these implicit conversions exist, work on extension receivers, and take part in generic inference.

| From | To |
|---|---|
| single-dimension array `E[]` | `Span<E>` |
| `E[]` | `ReadOnlySpan<U>` when `E` converts to `U` by identity or covariance |
| `Span<E>` | `ReadOnlySpan<U>` (identity or covariance) |
| `ReadOnlySpan<E>` | `ReadOnlySpan<U>` (identity or covariance) |
| `string` | `ReadOnlySpan<char>` |

- A user-defined conversion is never ignored when an implicit span conversion applies; implicit span conversions are not considered for method group conversions.
- Practical effect: `.AsSpan()` calls become unnecessary in many places, and extension methods declared on `ReadOnlySpan<T>` apply to arrays and strings.
- `Memory<T>`/`ReadOnlyMemory<T>` are the heap-friendly counterparts for fields, async methods and iterators; take `.Span` right before use.
- Take `ReadOnlySpan<T>` for read-only inputs, `Span<T>` for outputs, `Memory<T>` for storage across awaits. Never return a span over a local.
- Pooling and vectorization APIs: the runtime reference `runtime/memory-spans-performance.md`.

## stackalloc

`C# 8` Assigned to a span, `stackalloc` is safe code and may appear in nested expressions.

```csharp
Span<int> numbers = stackalloc int[16];
int total = Sum(stackalloc int[] { 1, 2, 3 });                 // nested expression (C# 8)

const int STACK_LIMIT = 256;
char[]? rented = null;
Span<char> buffer = length <= STACK_LIMIT
    ? stackalloc char[STACK_LIMIT]
    : (rented = ArrayPool<char>.Shared.Rent(length));      // return `rented` to the pool in a finally block
```

- Keep stack allocations small and bounded (a few hundred bytes to about a kilobyte): a large or input-controlled size can overflow the stack and crash the process. Fall back to `ArrayPool<T>`.
- Never `stackalloc` in an unbounded loop; the memory lives until the method returns.
- A pointer-typed `stackalloc` (`int* p = stackalloc int[4]`) needs `unsafe` in the original model.
- Memory is **not zeroed** under `[SkipLocalsInit]`; otherwise it is zeroed.
- A collection expression targeting a span (`Span<int> s = [1, 2, 3];`) may also use stack storage chosen by the compiler.

## Inline arrays

`C# 12` `[InlineArray(N)]` on a struct with **one field** makes a contiguous block of N elements: the safe-code equivalent of a fixed buffer.

```csharp
using System.Runtime.CompilerServices;

[InlineArray(10)]
public struct CharBuffer
{
    private char _element0;
}

CharBuffer buffer = default;
buffer[0] = 'a';                                      // compiler-generated indexer
Span<char> span = buffer;                             // converts to Span<char> / ReadOnlySpan<char>
foreach (char c in buffer)                            // foreach works
{
    Console.Write(c);
}
```

- Rules: length greater than zero, target is a struct, one field, no explicit layout; the field cannot be a pointer type (CS9184) but may be any reference or value type.
- Index and range operators work (`buffer[^1]`, `buffer[2..5]`). Collection expressions **cannot** initialize inline arrays; assign by index.
- Use for small fixed-size scratch buffers on the stack or embedded in structs; use arrays or `List<T>` for dynamic or large data. Expose them as spans to callers.

## Unsafe code and pointers

Unsafe code is code the runtime cannot verify. Enable with `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>` and mark the narrowest scope `unsafe` (block, member or type).

```csharp
int number = 1024;

unsafe
{
    byte* p = (byte*)&number;                          // address-of, cast
    p++;                                               // pointer arithmetic: moves by sizeof(byte)
    Console.WriteLine($"{*p:X2}");                     // dereference
}
```

| Operator or statement | Use |
|---|---|
| `*p`, `p->m`, `p[i]` | dereference, member access, indexing |
| `&x` | address of a variable |
| `+`, `-`, `++`, `--`, comparisons | pointer arithmetic (scaled by element size) and comparison |
| `sizeof(T)`, `stackalloc`, `fixed` | size of an unmanaged type, stack memory, pinning |

- Declarations write `*` with the type: `int* a, b;` makes both pointers; `int *a, *b;` is invalid.
- A pointer to a managed object is valid only while it is pinned (`fixed`); the GC does not track pointers. Do not return or store a pointer obtained inside `fixed`.
- `void*` cannot be dereferenced; cast first. Pointers cannot be boxed, converted to `object` or used as generic arguments.
- `nint` and `nuint` (`C# 9`; aliases of `IntPtr` and `UIntPtr` since `C# 11`) are native-size integers with built-in arithmetic, for handles, sizes and interop.
- Prefer `Span<T>`, `stackalloc` into a span, `ArrayPool<T>`, `MemoryMarshal` and `Unsafe` over raw pointers; keep `unsafe` for native interop and measured hot paths, isolated in a small tested type.
- Interop and `LibraryImport`: the runtime reference `runtime/interop-native.md`.

## Fixed statements and fixed-size buffers

```csharp
static unsafe void CopyBytes(byte[] source, byte[] destination, int count)
{
    ArgumentOutOfRangeException.ThrowIfGreaterThan(count, Math.Min(source.Length, destination.Length));

    fixed (byte* pSource = source, pDestination = destination)       // pinned for the block
    {
        for (int i = 0; i < count; i++)
        {
            pDestination[i] = pSource[i];
        }
    }
}

internal unsafe struct NativeName
{
    public fixed char Value[30];                                       // fixed-size buffer, inline in the struct
}
```

- `fixed` pins arrays, strings and any type with a suitable `GetPinnableReference` method (spans) for the block.
- Fixed-size buffers: only in `unsafe` code, only instance fields of structs, one-dimensional, length required; element types are `bool`, `byte`, `char`, `short`, `int`, `long`, `sbyte`, `ushort`, `uint`, `ulong`,
  `float`, `double`. A `char` element takes 2 bytes, a `bool` 1 byte.
- Prefer an inline array over a fixed buffer in new code: it is safe and works with spans.

## Function pointers

`C# 9` `delegate*` declares a function pointer; calls use `calli` with no delegate allocation.

```csharp
public static unsafe T Combine<T>(delegate*<T, T, T> combinator, T left, T right) => combinator(left, right);

unsafe
{
    static int Multiply(int x, int y) => x * y;
    int product = Combine(&Multiply, 3, 4);
}
```

- Only in `unsafe` contexts; `&` obtains the address of a **static** method only.
- Calling conventions: `managed` (default) or `unmanaged` with `[Cdecl]`, `[Stdcall]`, `[Fastcall]`, `[Thiscall]`; plain `unmanaged` uses the platform default.
- Use for hot-path callbacks and native interop; ordinary delegates are fine elsewhere.

## SkipLocalsInit

`C# 9` `[SkipLocalsInit]` stops the compiler emitting `.locals init`, so locals (notably `stackalloc` memory) are not zeroed. Requires `AllowUnsafeBlocks`.

```csharp
[SkipLocalsInit]
static void Fill(Span<byte> destination)
{
    Span<byte> scratch = stackalloc byte[64];        // not zeroed: write every element before you read it
    scratch.Fill(0xFF);
    scratch[..Math.Min(scratch.Length, destination.Length)].CopyTo(destination);
}
```

- Valid on a method, property, class, struct, interface or module (not an assembly); on a method it covers nested lambdas and local functions.
- Use only where profiling shows zeroing matters.

## Memory-safety rules preview

`C# 15 · SDK 11.0.100+ · net11.0` **Preview only.** Needs `LangVersion=preview`; the updated rules also need the `updated-memory-safety-rules` compiler feature flag. Do not use in production, and do not
enable `preview` to reach it unless the project already did (see [versions.md](versions.md#c-15-on-net100)).

| Original model (default) | Updated model (preview) |
|---|---|
| any pointer use needs `unsafe` | pointer **declaration**, `&`, `fixed`, `stackalloc`-to-pointer and `sizeof` of unmanaged types are allowed in safe code |
| `unsafe` on a member only permits pointers | `unsafe` on a member makes it **requires-unsafe**: callers must call it from an `unsafe` context |
| dereference needs `unsafe` | dereference (`*p`, `p->m`, `p[i]`), function pointer calls and fixed-buffer element access still need `unsafe` |

- `unsafe(expression)` creates an unsafe context for one expression (field and constructor initializers, `catch` filters, one operand of `await`).
- The `safe` contextual keyword attests that an `extern` member (including a `LibraryImport` partial method) or an instance field of an explicit or extended layout type is not requires-unsafe; every such declaration must be marked `safe` or `unsafe`.
- A member that validates inputs and uses an inner `unsafe` block without an `unsafe` signature is a safe-callable boundary. Document contracts with `/// <safety>` and `// SAFETY:` comments.
- The assembly records opt-in with `System.Runtime.CompilerServices.MemorySafetyRulesAttribute`; `AllowUnsafeBlocks` is still required.
- Under the updated rules the `unsafe` modifier on a signature no longer makes the body an unsafe context: dereferences need an inner `unsafe` block. `unsafe` is an error on a type, a static constructor and a finalizer, and a delegate cannot be `unsafe`.
- Everything else in this file describes the original model, which stays the default.

## Pitfalls

- Mutating a struct copy (a `foreach` variable, a property getter result, a `readonly` field) changes nothing: keep structs immutable or use `ref` access.
- Returning a `Span<T>` over a `stackalloc` or local array, or a `ref` to a local, is a compile error.
- `in` on a non-readonly struct creates hidden copies when members are called.
- `fixed` does not extend object lifetime past the block: copy the data, not the pointer.
- Skipping local init without writing the buffer first exposes stale stack contents.

## Performance notes

- Spans slice without copying and work over arrays, `stackalloc` memory and strings: prefer `ReadOnlySpan<T>` parameters to `T[]` copies and `Substring`.
- A `readonly struct` passed by `in`/`ref readonly` avoids copying large values; a non-readonly struct under `in` makes defensive copies on member calls.
- Boxing (a struct to `object` or an interface) allocates: use generic constraints or `allows ref struct` generics on hot paths.
- Keep `stackalloc` small and constant-bounded, and fall back to `ArrayPool<T>`; `[SkipLocalsInit]` and raw pointers are for measured hot spots only, wrapped in a small tested type.
- Function pointers (`delegate*`) skip the delegate allocation and virtual call, but only matter in tight native-interop or callback loops.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/ref-struct
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/struct
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/built-in-types
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/unsafe-code
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/attributes/general
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/statements/jump-statements
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-14
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-15

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
