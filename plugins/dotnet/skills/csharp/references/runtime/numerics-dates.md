# Numerics and Dates

Integer and floating-point types, generic math, `Int128`, `Half`, `BigInteger`, `decimal`, checked arithmetic, `DateTime` family, time zones, parsing, formatting and `Random`.
Applies to: .NET 5–11

## Contents

- [Choosing a numeric type](#choosing-a-numeric-type)
- [Checked arithmetic and conversions](#checked-arithmetic-and-conversions)
- [Generic math](#generic-math)
- [Int128, Half and BigInteger](#int128-half-and-biginteger)
- [decimal and floating point](#decimal-and-floating-point)
- [Math, MathF and BitOperations](#math-mathf-and-bitoperations)
- [DateTime, DateTimeOffset, DateOnly, TimeOnly](#datetime-datetimeoffset-dateonly-timeonly)
- [Time zones](#time-zones)
- [TimeSpan and clocks](#timespan-and-clocks)
- [Parsing and formatting with culture](#parsing-and-formatting-with-culture)
- [Random](#random)
- [Additions in .NET 10 and .NET 11](#additions-in-net-10-and-net-11)
- [Sources](#sources)

## Choosing a numeric type

| Need | Use | Tag |
|---|---|---|
| Counts, indexes | `int` (`long` when it can exceed 2 billion) | |
| Money, exact base-10 | `decimal` | |
| Measurements, graphics, ML | `double`/`float`; `Half` for 16-bit storage | `Half`: `.NET 5+` |
| 128-bit integers | `Int128`, `UInt128` | `.NET 7+` |
| Arbitrary size integers | `System.Numerics.BigInteger` | |
| IEEE decimal floating point | `Decimal32`, `Decimal64`, `Decimal128` | `.NET 11` |
| Complex numbers | `Complex` (`Complex<T>` generic) | `Complex<T>`: `.NET 11` |
| Bit flags | `[Flags] enum` over `uint`/`ulong` | |

- Never use `double`/`float` for money or equality of computed values; compare with a tolerance or use `decimal`.
- `nint`/`nuint` (native-sized) only for interop; see [interop-native.md](interop-native.md).
- Unsigned types for indexes complicate subtraction; keep `int` unless a protocol demands unsigned.

## Checked arithmetic and conversions

```csharp
int a = int.MaxValue;
int wrapped = unchecked(a + 1);              // wraps to int.MinValue (default behavior)

try
{
    int overflow = checked(a + 1);           // throws OverflowException
}
catch (OverflowException)
{
}

int exact = int.CreateChecked(someLong);             // .NET 7+: throws OverflowException if out of range
int clamped = int.CreateSaturating(someLong);        // clamps to int.MinValue/MaxValue
int truncated = int.CreateTruncating(someLong);      // keeps low bits
```

- Default arithmetic is `unchecked`. Enable project-wide checking with `<CheckForOverflowUnderflow>true</CheckForOverflowUnderflow>` for code where silent wraparound is a bug (size calculations, money counters); keep `unchecked(...)` in hash code mixing.
- Always use `checked` (or `CreateChecked`) when sizing buffers or allocations from external input.
- `Math.Abs(int.MinValue)` throws `OverflowException`; negating `int.MinValue` wraps in `unchecked` context.
- Casting `double` to an integer is undefined for NaN and out-of-range values on older targets; `.NET 11` makes unchecked `float`/`double` to small-integer conversions saturate to the type bounds instead of wrapping through intermediate truncation. Do not rely on either; range-check first.
- Language rules for `checked` and operators: [../language/operators-and-conversions.md](../language/operators-and-conversions.md).

## Generic math

`.NET 7` (C# 11 static abstract interface members): numeric types implement `INumber<TSelf>`, `IBinaryInteger<TSelf>`, `IFloatingPoint<TSelf>`, `IAdditionOperators<,,>`, `IParsable<TSelf>`, `ISpanParsable<TSelf>`, `IMinMaxValue<TSelf>` and more.

```csharp
public static T Sum<T>(ReadOnlySpan<T> values)
    where T : INumber<T>
{
    T total = T.Zero;
    foreach (T value in values)
    {
        total += value;
    }

    return total;
}

public static TOut Convert<TIn, TOut>(TIn value)
    where TIn : INumberBase<TIn>
    where TOut : INumberBase<TOut>
{
    return TOut.CreateChecked(value);
}
```

- Constrain with the narrowest interface that provides the operations: `IAdditionOperators<T,T,T>` for `+`, `INumberBase<T>` for conversions and `Zero`/`One`, `INumber<T>` for comparison and `Min`/`Max`, `IBinaryInteger<T>` for bit operations (`T.PopCount`, `T.LeadingZeroCount`).
- Generic parsing: `T.Parse(text, CultureInfo.InvariantCulture)` with `T : IParsable<T>` (`ISpanParsable<T>` for spans).
- Mixed-type operations are not implicit; convert with `T.CreateChecked`, `CreateSaturating` or `CreateTruncating`.
- Generic math is zero-cost for value types (the JIT specializes), but a method that is generic over `T` and also called with reference types shares code and loses speed.
- Interface and operator declarations on your own types (`static abstract`, `IParsable<T>`): [../language/generics.md](../language/generics.md).
- LINQ uses it: `Enumerable.Sequence<T>` (`.NET 10`) requires `INumber<T>`; `InfiniteSequence<T>` requires `IAdditionOperators<T,T,T>` ([collections-and-linq.md](collections-and-linq.md)).
- `.NET 11` `INumberBase<TSelf>.TryParsePartial` reports consumed input, for delimited formats such as CSV.

## Int128, Half and BigInteger

```csharp
Int128 big = Int128.Parse("170141183460469231731687303715884105727", CultureInfo.InvariantCulture);
UInt128 product = (UInt128)ulong.MaxValue * ulong.MaxValue;

Half half = (Half)1.5f;
float widened = (float)half;

System.Numerics.BigInteger value = System.Numerics.BigInteger.Pow(2, 200);
```

- `Int128`/`UInt128` (`.NET 7`) are software-implemented, correct and convenient for hashing, IDs and overflow-free intermediate math; they are slower than `long`. C# has no 128-bit literal; parse a string or build from two `ulong` halves.
- `Half` (`.NET 5`) is for storage and interchange (ML weights, GPU buffers): convert to `float` for arithmetic unless the hardware supports FP16. `.NET 11` uses hardware FP16 instructions for `Half` arithmetic and conversions when the CPU supports them, with no source change.
- `.NET 11` also has `BFloat16` (conversion helpers on `BitConverter`, JSON converters).
- `BigInteger` is immutable and allocates; avoid in hot loops. `.NET 9` limits it to at most 2^31 - 1 bits (about 256 MB); operations past that throw. Use `BigInteger.ModPow` for modular exponentiation, never hand-rolled loops.
- `Math.BigMul` returns the full-width product: `int`->`long`, `long`->`Int128`, `uint`->`ulong`, `ulong`->`UInt128` overloads exist from `.NET 9`; `.NET 11` makes the `long` form much faster on x64.
- `.NET 11`: `BigInteger`-to-floating-point conversions are correctly rounded (single rounding from the exact value).

## decimal and floating point

```csharp
decimal price = 19.99m;
decimal total = decimal.Round(price * 3, 2, MidpointRounding.ToEven);
decimal fromString = decimal.Parse("19.99", NumberStyles.Number, CultureInfo.InvariantCulture);

double a = 0.1 + 0.2;
bool close = Math.Abs(a - 0.3) < 1e-9;      // never a == 0.3
```

- `decimal` is base-10 with 28-29 significant digits: use it for money, rates, and anything users type in. Keep currency math in `decimal` end to end; round once, at defined boundaries.
- `Math.Round` defaults to `MidpointRounding.ToEven` (banker's rounding); use `MidpointRounding.AwayFromZero` when the business rule says so. State the mode explicitly.
- `double`/`float` follow IEEE 754: NaN is not equal to itself (`double.IsNaN`), `0.1 + 0.2 != 0.3`, `double.Epsilon` is not a tolerance.
- Round-trip `double` text with `"R"`/default `ToString()` (shortest round-trippable) and `CultureInfo.InvariantCulture`. `.NET 11` adds exact hexadecimal float formatting: `Math.PI.ToString("X")` and `double.Parse(text, NumberStyles.HexFloat)`.
- **`.NET 11` behavior change:** conversions between binary floating point and `decimal` are correctly rounded from the exact value, so `(decimal)1.23` (a `double`) no longer yields `1.23`. Use decimal literals (`1.23m`) or parse strings. There is no compatibility switch.
- `Decimal32`/`Decimal64`/`Decimal128` (`.NET 11`, `System.Numerics`) are IEEE 754-2019 decimal floating-point types with generic math, infinities and NaN; they are not drop-in replacements for `decimal`, and `Decimal128` transcendental results may differ in the last digits from earlier previews.
- Do not convert money through `double`; `decimal.Parse` from text instead.

## Math, MathF and BitOperations

- `Math.Clamp`, `Math.DivRem` (tuple result, `.NET 6`), `Math.Log2`, `Math.Cbrt`, `Math.FusedMultiplyAdd`, `Math.CopySign`, `Math.ScaleB`; `MathF` for `float`.
- `Math.Floor`/`Ceiling`/`Round`/`Truncate` return the same floating type; cast to `int` after range checks.
- `Math.Sqrt`, `Math.Sin` and friends are intrinsics; do not hand-roll approximations.
- Integer rounding up: `(value + (alignment - 1)) / alignment * alignment` in a `checked` context; for powers of two, `BitOperations.RoundUpToPowerOf2`.
- `System.Numerics.BitOperations`: `PopCount`, `LeadingZeroCount`, `TrailingZeroCount`, `Log2`, `RotateLeft`/`RotateRight`, `IsPow2`. With generic math the same operations are static members on every integer type (`int.PopCount(x)`, `uint.IsPow2(x)`).
- Vector and tensor math over spans: `System.Numerics.Vector<T>`, `TensorPrimitives` ([memory-spans-performance.md](memory-spans-performance.md)).

## DateTime, DateTimeOffset, DateOnly, TimeOnly

| Type | Meaning | Use for |
|---|---|---|
| `DateTimeOffset` | Instant plus UTC offset | Timestamps, audit fields, API payloads, scheduling |
| `DateTime` (`Kind = Utc`) | Instant, UTC by convention | Only where an API demands `DateTime`; always UTC |
| `DateOnly` (`.NET 6`) | Calendar date | Birthdays, due dates, ISO week |
| `TimeOnly` (`.NET 6`) | Time of day | Opening hours, alarms |
| `TimeSpan` | Duration | Intervals, timeouts |

```csharp
DateTimeOffset now = timeProvider.GetUtcNow();                 // inject TimeProvider: see async-threading-time.md
string stored = now.ToString("O", CultureInfo.InvariantCulture);
DateTimeOffset parsed = DateTimeOffset.ParseExact(stored, "O", CultureInfo.InvariantCulture);

DateOnly due = DateOnly.FromDateTime(DateTime.UtcNow).AddDays(30);
TimeOnly open = new(9, 30);
TimeOnly close = new(17, 0);
bool isOpen = TimeOnly.FromDateTime(now.UtcDateTime).IsBetween(open, close);
```

- **Prefer `DateTimeOffset` or UTC.** `DateTime.Now` and `DateTimeKind.Unspecified` are ambiguous and silently wrong across servers, daylight saving transitions and serialization.
- Persist and transmit instants in UTC with the round-trip format (`"O"`); convert to a zone only for display ([Time zones](#time-zones)).
- `DateTime.UtcNow`/`DateTimeOffset.UtcNow` directly are fine in scripts; in testable code inject `TimeProvider` (`GetUtcNow()`, `GetLocalNow()`) ([async-threading-time.md](async-threading-time.md)).
- `DateTimeOffset` keeps an offset, not a zone: it cannot tell you the offset 6 months later; store the IANA zone id when future local times matter.
- Local-time arithmetic (`AddDays`, "same time tomorrow") across daylight saving needs a `TimeZoneInfo`; `DateTime.AddHours(24)` is not "tomorrow".
- `DateTime` precision is 100 ns ticks; since `.NET 7` there are `Microsecond` and `Nanosecond` properties and constructor overloads with microseconds.
- `DateOnly`/`TimeOnly` are not time-zone aware: do not use them to represent instants. Entity Framework and System.Text.Json support them natively.
- `ISOWeek` has `DateOnly` overloads in `.NET 10` (`GetWeekOfYear(DateOnly)`, `GetYear(DateOnly)`, `ToDateOnly(int, int, DayOfWeek)`).
- Month and year arithmetic clamps (`new DateOnly(2026, 1, 31).AddMonths(1)` is 28 February); test month-end rules.
- Unix time: `DateTimeOffset.ToUnixTimeSeconds()`/`FromUnixTimeSeconds` and `DateTime.UnixEpoch`.

## Time zones

```csharp
TimeZoneInfo zone = TimeZoneInfo.FindSystemTimeZoneById("America/New_York");   // .NET 6+: IANA ids on every OS
DateTimeOffset local = TimeZoneInfo.ConvertTime(DateTimeOffset.UtcNow, zone);

bool invalid = zone.IsInvalidTime(new DateTime(2026, 3, 8, 2, 30, 0));       // spring-forward gap
bool ambiguous = zone.IsAmbiguousTime(new DateTime(2026, 11, 1, 1, 30, 0));  // fall-back overlap

if (TimeZoneInfo.TryConvertIanaIdToWindowsId("America/New_York", out string? windowsId))
{
    Console.WriteLine(windowsId);
}
```

- `.NET 6` accepts both IANA ids (`"Europe/Paris"`) and Windows ids (`"Romance Standard Time"`) on Windows and on Linux/macOS; the cross-conversion relies on ICU. Store and exchange **IANA ids**; use `TimeZoneInfo.TryConvertWindowsIdToIanaId`/`TryConvertIanaIdToWindowsId` and `HasIanaId` to bridge.
- Linux containers without the `tzdata` package throw `TimeZoneNotFoundException`; install it in the image.
- Local time zone: `TimeZoneInfo.Local` depends on the machine; prefer `TimeProvider.LocalTimeZone` (injectable) or an explicit zone from user settings.
- Handle gaps and overlaps explicitly when converting wall-clock times from users: `IsInvalidTime`, `IsAmbiguousTime`, `GetAmbiguousTimeOffsets`.
- Invariant globalization mode and ICU availability affect Windows-id conversion; see [text-strings-regex-globalization.md](text-strings-regex-globalization.md).

## TimeSpan and clocks

```csharp
TimeSpan precise = TimeSpan.FromSeconds(seconds: 101, milliseconds: 832);   // .NET 9+: integer overloads, exact
TimeSpan imprecise = TimeSpan.FromSeconds(101.832);                         // double: may be off by a tick
TimeSpan ms = TimeSpan.FromMilliseconds(1500);
```

- `TimeSpan.From*` overloads with integer arguments (`.NET 9`: `FromDays`, `FromHours`, `FromMinutes`, `FromSeconds`, `FromMilliseconds`, `FromMicroseconds`) avoid the `double` imprecision of the older overloads. `.NET 10` adds the single-argument `FromMilliseconds(long)` overload so expression trees compile.
- Measure durations with `Stopwatch.GetTimestamp()`/`Stopwatch.GetElapsedTime(start)` (`.NET 7`) or `TimeProvider.GetTimestamp()`/`GetElapsedTime`, never by subtracting `DateTime.Now` values (clock changes, daylight saving).
- `TimeSpan` has `Microseconds` and `Nanoseconds` components since `.NET 7`; `TotalSeconds` is `double`.
- Timeouts, timers and fake clocks: [async-threading-time.md](async-threading-time.md).

## Parsing and formatting with culture

```csharp
CultureInfo invariant = CultureInfo.InvariantCulture;

if (int.TryParse(text, NumberStyles.Integer, invariant, out int number))
{
    Console.WriteLine(number.ToString("N0", invariant));
}

DateOnly date = DateOnly.ParseExact("2026-12-02", "yyyy-MM-dd", invariant);
bool ok = DateTimeOffset.TryParseExact(text, "O", invariant, DateTimeStyles.None, out DateTimeOffset value);
```

- Always pass an `IFormatProvider` (and `NumberStyles`/`DateTimeStyles`) to `Parse`/`TryParse`/`ToString`/`string.Format`; the default is the current culture, which breaks on a server with a different locale (decimal comma, different date order).
- Use `InvariantCulture` for files, protocols, logs and databases; use the user's culture only for display and user input.
- Prefer `TryParse`/`TryParseExact` for external data; use `ParseExact` with a format string for fixed formats and `"O"` for ISO 8601 round trips.
- Standard formats: `"O"` round-trip (dates), `"R"` shortest round-trip (floating point), `"N2"` grouped, `"F2"` fixed, `"X"` hex. `.NET 11` also accepts `"X"` for exact hex float output.
- Span parsing and `TryFormat` avoid allocations ([memory-spans-performance.md](memory-spans-performance.md)).
- Culture data (calendars, ICU, invariant mode): [text-strings-regex-globalization.md](text-strings-regex-globalization.md).

## Random

```csharp
int roll = Random.Shared.Next(1, 7);                                   // .NET 6+: thread-safe shared instance
long big = Random.Shared.NextInt64(0, 1_000_000_000_000);              // .NET 6+

string[] picked = Random.Shared.GetItems(new[] { "a", "b", "c" }, 2);  // .NET 8+: sample with replacement
Random.Shared.Shuffle(picked);                                         // .NET 8+: in-place Fisher-Yates

int generic = Random.Shared.NextInteger<int>(1, 100);                  // .NET 11: generic over IBinaryInteger<T>
```

- Use `Random.Shared` for non-deterministic, non-security values; creating `new Random()` per call is wasteful, and sharing one non-shared instance across threads is not thread-safe.
- `new Random(seed)` is deterministic for tests, but the sequence is not guaranteed to be stable across .NET versions; do not persist seeds as a contract.
- **Not for secrets, tokens, passwords or keys**: use `RandomNumberGenerator` ([security-cryptography.md](security-cryptography.md)); it also has `GetInt32`, `GetItems` and `Shuffle` (`.NET 8`).
- `Enumerable.Shuffle` (`.NET 10`) is not cryptographically secure either.
- `.NET 11`: `Random.NextInteger<T>()`/`NextInteger<T>(max)`/`NextInteger<T>(min, max)` and `NextBinaryFloat<T>()` work with any generic integer or IEEE binary floating-point type.
- Time-ordered unique ids: `Guid.CreateVersion7()` (`.NET 9`) sorts by creation time; `Guid.NewGuid()` is random (version 4).

## Additions in .NET 10 and .NET 11

| Release | Additions |
|---|---|
| `.NET 9` | `BigMul` on `int`/`long`/`uint`/`ulong`, `BigInteger` size limit, integer `TimeSpan.From*` overloads, `Guid.CreateVersion7`, `Vector2/3/4` conversion and `Create` helpers |
| `.NET 10` | `ISOWeek` `DateOnly` overloads, `TimeSpan.FromMilliseconds(long)`, tensor APIs stable, left-handed billboard matrix helpers |
| `.NET 11` | `Decimal32`/`Decimal64`/`Decimal128`, `Complex<T>`, `TryParsePartial`, `Random.NextInteger<T>`/`NextBinaryFloat<T>`, correctly rounded decimal and `BigInteger` conversions, hex float format, hardware FP16 for `Half`, faster `Matrix4x4.GetDeterminant`; behavioral breaks also include correctly rounded `Math.Round`/`MathF.Round` results (see the .NET 11 breaking-changes page) |

## Sources

- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries
- https://learn.microsoft.com/en-us/dotnet/standard/generics/math
- https://learn.microsoft.com/en-us/dotnet/standard/datetime/choosing-between-datetime
- https://learn.microsoft.com/en-us/dotnet/standard/datetime/time-zone-overview
- https://learn.microsoft.com/en-us/dotnet/api/system.random

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
