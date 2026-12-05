# Text, Strings, Regex and Globalization

String APIs and comparison, `StringBuilder`, source-generated `Regex`, encodings, hex and Base64Url conversion, culture, invariant mode and normalization.
Applies to: .NET 5–11

## Contents

- [String comparison](#string-comparison)
- [Culture-sensitive APIs to avoid by default](#culture-sensitive-apis-to-avoid-by-default)
- [Formatting and interpolation](#formatting-and-interpolation)
- [StringBuilder](#stringbuilder)
- [Regex](#regex)
- [Encodings and UTF-8](#encodings-and-utf-8)
- [Hex and Base64Url](#hex-and-base64url)
- [Culture and invariant globalization mode](#culture-and-invariant-globalization-mode)
- [Normalization and ordering](#normalization-and-ordering)
- [Additions in .NET 10 and .NET 11](#additions-in-net-10-and-net-11)
- [Sources](#sources)

Literal syntax (interpolated, raw, verbatim, `u8`): [../language/strings-and-literals.md](../language/strings-and-literals.md). Span-based string work: [memory-spans-performance.md](memory-spans-performance.md).

## String comparison

| Need | Use |
|---|---|
| Identifiers, keys, paths, protocol tokens, config names | `StringComparison.Ordinal` |
| Same, case-insensitive | `StringComparison.OrdinalIgnoreCase` |
| Text shown to or sorted for a person | `StringComparison.CurrentCulture` (or an explicit `CultureInfo`) |
| Persisted or machine-readable culture-aware rules | `StringComparison.InvariantCulture` (rare) |

```csharp
bool same = string.Equals(left, right, StringComparison.OrdinalIgnoreCase);
bool starts = path.StartsWith("/api/", StringComparison.Ordinal);
int index = text.IndexOf("needle", StringComparison.Ordinal);

Dictionary<string, int> map = new(StringComparer.OrdinalIgnoreCase);
HashSet<string> names = new(StringComparer.Ordinal);
```

- Default advice: pass a `StringComparison` explicitly on every string comparison, search, `StartsWith`/`EndsWith`/`IndexOf`/`CompareTo`; ordinal unless the text is natural language for a user.
- `==`, `Equals(string)` and `Contains(string)` are ordinal; `StartsWith(string)`, `EndsWith(string)`, `IndexOf(string)`, `CompareTo`, `string.Compare(a, b)` use the **current culture** by default. The `char` overloads (`StartsWith(char)`, `IndexOf(char)`) are ordinal.
- Case-insensitive: `OrdinalIgnoreCase`, not `ToLower() == ToLower()` (allocates, culture-dependent). When you must change case for machine data use `ToUpperInvariant()`/`ToLowerInvariant()`.
- Culture-sensitive comparison can treat different code unit sequences as equal (`"é"` vs `"é"`, `"ss"` vs `"ß"` in some cultures); never use it for security decisions or keys.
- Sort for display with `StringComparer.CurrentCulture`; for stable machine order use `StringComparer.Ordinal`.
- Analyzers that enforce this: CA1304, CA1305, CA1307, CA1309, CA1310, CA1311, CA1862 (use `StringComparison` instead of case conversion for comparison).

## Culture-sensitive APIs to avoid by default

- `ToString()`, `ToString("N2")`, `Parse`, `TryParse`, `string.Format`, `Convert.ToString`, interpolation of numbers and dates all use the current culture; pass `CultureInfo.InvariantCulture` for data that is stored, logged for machines, sent over a protocol or compared.
- `Turkish i` rule: `"I".ToLower()` is `"ı"` under `tr-TR`; this breaks keys and protocol keywords.
- `string.Compare(a, b, ignoreCase: true)` is culture-sensitive; use the `StringComparison` overload.
- `+`, `string.Concat` and `string.Join` call `ToString()` on non-string operands, so numbers and dates are also formatted with the current culture; format explicitly with `InvariantCulture` for machine data.

## Formatting and interpolation

```csharp
string invariant = string.Create(CultureInfo.InvariantCulture, $"{price:N2} at {when:O}");   // .NET 6+
string legacy = FormattableString.Invariant($"{price:N2}");

CompositeFormat template = CompositeFormat.Parse("Hello, {0}");                              // .NET 8+, cache in a static field
string greeting = string.Format(CultureInfo.InvariantCulture, template, name);
```

- Interpolated strings compile to `DefaultInterpolatedStringHandler` (`.NET 6`): no boxing of value-type holes and pooled buffers; `StringBuilder.Append($"...")` and `Span<char>.TryWrite` have handler overloads.
- Use `string.Create(provider, $"...")` to select a culture for an interpolated string; plain `$"..."` always uses the current culture.
- `StringSyntaxAttribute` (`.NET 7`) marks parameters as regex, date format, JSON or composite format so IDEs validate literals.
- `CompositeFormat` parsing is the cost; reuse it ([memory-spans-performance.md](memory-spans-performance.md)).

## StringBuilder

- Use `StringBuilder` for loops that append many pieces; for a few pieces `string.Concat`, interpolation or `string.Join` is faster.
- Pre-size with `new StringBuilder(capacity)` or `EnsureCapacity`; `Clear()` keeps capacity; reuse via a pooled instance only when measured.
- `Append(ref AppendInterpolatedStringHandler)` (`.NET 6`) appends interpolated text without an intermediate string.
- Enumerate without `ToString()`: `foreach (ReadOnlyMemory<char> chunk in builder.GetChunks())`.
- `.NET 11` `StringBuilder.MoveChunks(source)` transfers all content into a new builder and leaves the source with length 0.
- `StringBuilder` is not thread-safe.

```csharp
StringBuilder builder = new(capacity: 256);
foreach (string line in lines)
{
    builder.Append(line).Append('\n');
}

string text = builder.ToString();
```

## Regex

### Source-generated regex (`.NET 7`)

```csharp
public static partial class Patterns
{
    [GeneratedRegex(@"^\d{4}-\d{2}-\d{2}$", RegexOptions.CultureInvariant, matchTimeoutMilliseconds: 250)]
    public static partial Regex IsoDate();

    [GeneratedRegex(@"\b\w{5}\b")]
    public static partial Regex FiveCharWord { get; }   // partial property form: .NET 9 and C# 13
}

bool ok = Patterns.IsoDate().IsMatch(input);
```

- Always prefer `[GeneratedRegex]` over `new Regex(...)` and `Regex.IsMatch(input, pattern)` for patterns known at compile time: no construction cost at startup, compile-time pattern errors, trimming and Native AOT friendly ([../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md)).
- The containing type must be `partial`; the method/property must be `static partial`, parameterless and return `Regex`.
- Analyzer/fixer SYSLIB1045 converts `new Regex(...)` and static `Regex` calls to the generator.
- Runtime patterns (from users or configuration): `new Regex(pattern, options, TimeSpan)`; add `RegexOptions.Compiled` only for hot, long-lived instances (it costs startup time and is not available under Native AOT).

### Safety and performance

- `RegexOptions.NonBacktracking` (`.NET 7`) guarantees linear time in the input size; it does not support backreferences, lookarounds or atomic groups (construction throws `NotSupportedException`), and has a higher construction cost.
- Do not build patterns from untrusted input when you can avoid it: the engine is no security boundary against malicious *patterns* (escape user text with `Regex.Escape`, or offer a restricted syntax). When a product must accept them (user search, tenant rules): cap the pattern length, construct with `NonBacktracking` first, and only when that throws `NotSupportedException` fall back to the backtracking engine with a match timeout. `NonBacktracking` keeps matching linear in the input; a timeout only bounds the damage.
- Set a **match timeout** for any backtracking pattern run over untrusted input (`matchTimeoutMilliseconds` or `TimeSpan`); a timeout throws `RegexMatchTimeoutException`.
- Replayed orchestration code uses `NonBacktracking` with `Regex.InfiniteMatchTimeout` instead of a timed regex: see [replay-safe-code.md](../libs/durabletask/replay-safe-code.md).
- Add `RegexOptions.CultureInvariant` for case-insensitive patterns over protocol text; `RegexOptions.ExplicitCapture` when you do not use unnamed groups.
- Avoid nested unbounded quantifiers such as `(a+)+`, `(.*)*`; anchor patterns and prefer specific character classes over `.*`.
- `.NET 11` `RegexOptions.AnyNewLine` makes `^`, `$` and `.` treat `\r\n`, `\n`, `\u0085`, `\u2028`, `\u2029` as line terminators.
- Do not parse HTML, JSON, XML or CSV with regex.

### Allocation-free APIs

```csharp
foreach (ValueMatch match in Patterns.FiveCharWord.EnumerateMatches(text.AsSpan()))   // .NET 7+
{
    ReadOnlySpan<char> word = text.AsSpan(match.Index, match.Length);
}

foreach (Range range in Regex.EnumerateSplits(text.AsSpan(), @"\s+"))                 // .NET 9+
{
    ReadOnlySpan<char> part = text.AsSpan()[range];
}

bool anyDigit = Patterns.FiveCharWord.IsMatch(text.AsSpan());                          // .NET 7+: span overload
int count = Patterns.FiveCharWord.Count(text);                                         // .NET 7+
```

- `EnumerateMatches` yields `ValueMatch` (index and length only; no group captures). Use `Match`/`Matches` when you need groups.
- Use `Regex.EnumerateSplits` for span input; `Regex.Split` allocates a `string[]` and every piece.

## Encodings and UTF-8

```csharp
byte[] bytes = Encoding.UTF8.GetBytes(text);
string back = Encoding.UTF8.GetString(bytes);

Span<byte> buffer = stackalloc byte[256];
int written = Encoding.UTF8.GetBytes(text.AsSpan(), buffer);   // no allocation, throws if too small
ReadOnlySpan<byte> literal = "GET"u8;                          // C# 11 UTF-8 literal, no allocation
```

- `Encoding.UTF8` is the default for text I/O on .NET (no BOM when writing with `File.WriteAllText`); `Encoding.Default` is UTF-8 on .NET Core and later.
- `Encoding.UTF8.GetBytes` does not emit a BOM; `new UTF8Encoding(encoderShouldEmitUTF8Identifier: false)` makes the choice explicit for `StreamWriter`.
- Legacy code pages (1252, Shift-JIS) need `Encoding.RegisterProvider(CodePagesEncodingProvider.Instance)` (package `System.Text.Encoding.CodePages` on older targets) before `Encoding.GetEncoding(...)`.
- Invalid byte sequences decode to U+FFFD by default; use `new UTF8Encoding(false, throwOnInvalidBytes: true)` to fail fast on untrusted input.
- A `char` is a UTF-16 code unit, not a character: use `Rune` / `string.EnumerateRunes()` for code points and `StringInfo`/`TextElementEnumerator` for user-perceived characters (grapheme clusters). `.NET 11` adds `Rune` overloads to `string.Contains`, `StartsWith`, `EndsWith`, `IndexOf`, `LastIndexOf`, `Replace`, `Split`, `Trim*` and `TextInfo.ToLower/ToUpper(Rune)`.
- Validate without decoding: `.NET 11` adds `System.Text.Unicode.Utf16.IsValid` and `Utf8.IndexOfInvalidSubsequence`/`Utf16.IndexOfInvalidSubsequence` (return `-1` when the input is well formed).
- Write UTF-8 directly (`Utf8JsonWriter`, pipelines, `IUtf8SpanFormattable`) instead of building a `string` and encoding it.

## Hex and Base64Url

```csharp
string hex = Convert.ToHexString(bytes);              // .NET 5+, upper case
string lowerHex = Convert.ToHexStringLower(bytes);    // .NET 9+
byte[] decoded = Convert.FromHexString(hex);          // throws FormatException on bad input

string urlSafe = Base64Url.EncodeToString(bytes);     // .NET 9+, System.Buffers.Text
```

- `Convert.ToHexString`/`FromHexString` are vectorized; do not hand-roll `BitConverter.ToString(...).Replace("-", "")`.
- `.NET 10` adds UTF-8 overloads: `Convert.FromHexString(ReadOnlySpan<byte>)`, `TryToHexString(ReadOnlySpan<byte>, Span<byte>, out int)`, `TryToHexStringLower(...)` to avoid transcoding.
- `Base64Url` (`.NET 9`) uses `-` and `_` and no padding: use it for tokens in URLs, cookies and JWT-like segments instead of `Convert.ToBase64String` plus `Replace`.
- `.NET 11` extends `System.Buffers.Text.Base64` with allocating and span-based encode/decode helpers; check the overloads on your target.
- Constant-time comparison of secrets: [security-cryptography.md](security-cryptography.md), not `==` or `SequenceEqual`.

## Culture and invariant globalization mode

- `CultureInfo.CurrentCulture` (formatting and parsing) and `CurrentUICulture` (resources) flow per thread/async context; set them per request, not globally. `CultureInfo.DefaultThreadCurrentCulture` sets the default for new threads.
- Machine-readable data (JSON, logs for tooling, cache keys, file formats): `CultureInfo.InvariantCulture`.
- Parse user input with the user's culture and validate; parse protocol input with `InvariantCulture` and `NumberStyles` restricted to what the format allows.
- `DateTime.ToString("O")` and `"R"` are culture-invariant; `"d"`, `"G"` and default `ToString()` are not.

```xml
<PropertyGroup>
    <InvariantGlobalization>true</InvariantGlobalization>
</PropertyGroup>
```

| Setting | Name |
|---|---|
| MSBuild property | `InvariantGlobalization` |
| runtimeconfig | `System.Globalization.Invariant` |
| Environment variable | `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT` (`1` to enable) |
| Predefined cultures only (`.NET 6`; defaults to `true` in invariant mode, `false` otherwise) | `System.Globalization.PredefinedCulturesOnly` / `PredefinedCulturesOnly` |
| Use NLS instead of ICU on Windows (`.NET 5`) | `System.Globalization.UseNls` |

- Invariant mode removes culture-specific data: cultures other than invariant cannot be created (unless `PredefinedCulturesOnly=false`), and culture-aware comparison and casing behave invariantly. It also removes the ICU dependency.
- `.NET 5` and later use **ICU** on Windows 10 May 2019 Update and later, and on Linux and macOS; on Linux, minimal container images (for example Alpine) lack `libicu`: install it, or enable invariant mode. Missing ICU without invariant mode stops the app at startup.
- With ICU, `CultureInfo.GetCultureInfo("zz")` or `"xx-YY"` succeeds and returns a culture with placeholder data; only a malformed name throws `CultureNotFoundException`. It is no test for an unknown culture: use `CultureInfo.GetCultureInfo(name, predefinedOnly: true)` (`.NET 5`), which throws for a culture the platform does not know.
- Assemblies whose default-culture resources are embedded in the main assembly set `<NeutralLanguage>en</NeutralLanguage>` (it emits `[assembly: NeutralResourcesLanguage("en")]`): `ResourceManager` then uses the main assembly for that culture instead of searching for a satellite assembly, which speeds the first lookup.
- Behavior differs across platforms for culture-aware results (ICU version, Windows NLS); never persist culture-aware sort keys or rely on them for equality.
- Services that only process protocol data should enable invariant mode (smaller images, faster startup) and pass `Ordinal` comparers anyway.

## Normalization and ordering

```csharp
string composed = text.Normalize(NormalizationForm.FormC);
bool isNormalized = text.IsNormalized(NormalizationForm.FormC);

Span<char> destination = stackalloc char[64];
if (text.AsSpan().TryNormalize(destination, out int length, NormalizationForm.FormC))   // .NET 10
{
    ReadOnlySpan<char> result = destination[..length];
}

StringComparer numeric = StringComparer.Create(CultureInfo.CurrentCulture, CompareOptions.NumericOrdering);   // .NET 10
```

- Normalize both sides (usually `FormC`) before ordinal comparison of user-entered identifiers, then compare with `Ordinal`.
- `.NET 10` span overloads (`StringNormalizationExtensions.GetNormalizedLength`, `IsNormalized`, `TryNormalize` for `ReadOnlySpan<char>`) avoid allocating a string.
- `CompareOptions.NumericOrdering` (`.NET 10`) compares digit runs numerically (`"Windows 8"` before `"Windows 10"`, `"2"` equals `"02"`); it is not valid for `IndexOf`, `LastIndexOf`, `StartsWith`, `EndsWith`, `IsPrefix`, `IsSuffix`.
- Use `StringComparer.Create(culture, options)` for sorting and `HashSet`/`Dictionary` equality with `NumericOrdering`; `"007"` and `"7"` then collide as the same key.

## Additions in .NET 10 and .NET 11

| Release | Addition |
|---|---|
| `.NET 9` | `Base64Url`, `Regex.EnumerateSplits`, `[GeneratedRegex]` on properties, `Convert.ToHexStringLower`, `params ReadOnlySpan<T>` for `string.Join`/`Concat` |
| `.NET 10` | `CompareOptions.NumericOrdering`, span-based normalization, UTF-8 hex conversion overloads |
| `.NET 11` | `Rune` overloads on `string`/`TextInfo`, `Char.Equals(char, StringComparison)`, `StringBuilder.MoveChunks`, `RegexOptions.AnyNewLine`, `Utf16.IsValid`, `IndexOfInvalidSubsequence`, `Base64` span/allocating helpers, regex fixes for non-backtracking super-linear loops |

- Enumerate user-perceived text with grapheme clusters even on `.NET 11`; `Rune` overloads are code points, not clusters.

## Sources

- https://learn.microsoft.com/en-us/dotnet/standard/base-types/best-practices-strings
- https://learn.microsoft.com/en-us/dotnet/standard/base-types/regular-expression-source-generators
- https://learn.microsoft.com/en-us/dotnet/standard/base-types/regular-expression-language-quick-reference
- https://learn.microsoft.com/en-us/dotnet/core/runtime-config/globalization
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries
- https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries
- https://learn.microsoft.com/en-us/dotnet/api/system.buffers.text.base64url
- https://github.com/dotnet/runtime/blob/main/src/libraries/System.Private.CoreLib/src/System/Globalization/GlobalizationMode.cs
- https://learn.microsoft.com/en-us/dotnet/api/system.globalization.cultureinfo.getcultureinfo
- https://learn.microsoft.com/en-us/dotnet/standard/base-types/regular-expression-options
- https://learn.microsoft.com/en-us/dotnet/standard/base-types/best-practices-regex
- https://github.com/dotnet/runtime/blob/main/src/libraries/System.Text.RegularExpressions/src/System/Text/RegularExpressions/Symbolic/RegexNodeConverter.cs
- https://learn.microsoft.com/en-us/dotnet/api/system.resources.neutralresourceslanguageattribute
- https://learn.microsoft.com/en-us/dotnet/standard/assembly/set-attributes-project-file

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
