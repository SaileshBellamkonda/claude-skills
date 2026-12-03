# Strings and literals

String interpolation, verbatim and raw string literals, UTF-8 literals, escape sequences, char and numeric literals.

Applies to: C# 1–15

## Contents

- [Choosing a string form](#choosing-a-string-form)
- [String interpolation](#string-interpolation)
- [Verbatim strings](#verbatim-strings)
- [Raw string literals](#raw-string-literals)
- [UTF-8 literals](#utf-8-literals)
- [Escape sequences](#escape-sequences)
- [Char literals](#char-literals)
- [Numeric literals](#numeric-literals)
- [Pitfalls](#pitfalls)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Choosing a string form

| Need | Use | Since |
|---|---|---|
| short text, few escapes | regular `"text"` | 1 |
| Windows path, regex with many backslashes | verbatim `@"c:\dir"` | 1 |
| values embedded in text | interpolated `$"Hello {name}"` | 6 |
| multi-line text, JSON, XML, SQL, regex, quotes inside | raw `"""..."""` | 11 |
| interpolation plus braces in the text (JSON) | `$$"""..."""` | 11 |
| fixed UTF-8 bytes (protocol tokens, HTTP headers) | `"text"u8` | 11 |
| a compile-time constant composed of other constants | `const string` with interpolation of constants | 10 |

Strings are immutable UTF-16 sequences; `==` compares content. Many concatenations in a loop belong in a `StringBuilder`; `string.Create` and span
APIs for allocation-free work are covered in the runtime reference `runtime/text-strings-regex-globalization.md`.

## String interpolation

`C# 6` `$"..."` evaluates `{expression[,alignment][:format]}` holes.

```csharp
string name = "Ada";
DateTime now = DateTime.Now;

string greeting = $"Hello, {name}! It is {now:HH:mm} on {now.DayOfWeek}.";
string table = $"|{"Left",-7}|{"Right",7}|";            // alignment: negative = left, positive = right
string money = $"{12345.678,12:N2}";                     // width 12, format N2
string quoted = $"He said \"{name}\" {{literal braces}}"; // {{ and }} escape braces
string plural = $"{count} item{(count == 1 ? string.Empty : "s")}";   // conditional needs parentheses (colon starts the format)
```

| Part | Rule |
|---|---|
| hole value `null` | formats as an empty string |
| alignment | constant expression: minimum width; sign sets alignment |
| format string | whatever the value's type supports (`N2`, `yyyy-MM-dd`, `D5`, `X2`) |
| `$` and `"` | no space between them |
| `$@"..."` or `@$"..."` | interpolated verbatim; both orders are valid (`@$` since C# 8) |

- **Culture**: formatting uses `CultureInfo.CurrentCulture`. For invariant or specific cultures use `string.Create(CultureInfo.InvariantCulture, $"...")` (.NET 6+)
  or `FormattableString.Invariant($"...")`. Never build machine-readable text (numbers, dates sent to a protocol) with the current culture.
- `C# 10` `const string` may be initialized by an interpolated string when every hole is itself a constant string:
  `const string PATH = $"{ROOT}/api";`.
- `C# 11` Holes can span lines, which keeps long expressions (a `switch` expression, a chained call) readable:

```csharp
string message = $"The policy for {score} is {
    score switch
    {
        > 90 => "Unlimited",
        > 70 => "Daily check",
        _ => "Review required",
    }
    }.";
```

- `C# 10` The compiler lowers `string` interpolation to an interpolated string **handler** (`DefaultInterpolatedStringHandler`, or a custom one on an API parameter
  marked `[InterpolatedStringHandlerArgument]`), so APIs such as `Debug.Assert` and `StringBuilder.Append($"...")` avoid intermediate strings.
  A custom handler may not evaluate every hole, so side effects in holes are not guaranteed; keep holes pure. Authoring handlers:
  [attributes-and-compiler-features.md](attributes-and-compiler-features.md#interpolated-string-handlers).
- Interpolating into `IFormattable` or `FormattableString` targets defers formatting; `string.Format` is the older composite form.

Prefer / avoid:

- Prefer interpolation over `string.Format` and `+` concatenation for readability; for logging use structured message templates (`"Order {OrderId} failed"`)
  rather than interpolation, so the log keeps the properties.
- Never build SQL, shell commands, URLs or HTML by interpolating untrusted values. Use parameterized APIs. Interpolation is safe only where the API takes a
  `FormattableString` and parameterizes it (for example EF Core `FromSql`).
- A hole containing `:` needs parentheses; one containing `{` needs `{{` or a raw interpolated literal with extra `$`.

## Verbatim strings

`C# 1` `@"..."` turns off escape processing; a double quote is written `""`. Newlines in the source are newlines in the value.

```csharp
string path = @"C:\Docs\Source\a.txt";
string quote = @"""Ahoy!"" cried the captain.";
string sql = @"
    SELECT Id
    FROM Orders";                       // the leading spaces and line breaks are part of the value
```

- The `@` prefix on an identifier (`@class`, `@event`) is a different feature: it allows keywords as names.
- Verbatim strings keep source indentation inside the value; use a raw string literal when the text is indented in the source (raw literals strip it).
- Prefer `Path.Combine` or `Path.Join` over concatenated path text.

## Raw string literals

`C# 11` Three or more `"` open and the same number close. No escapes, no `\"`.

```csharp
string json = """
    {
        "name": "Ada",
        "tags": ["a", "b"]
    }
    """;                                  // closing quotes on their own line: that column is the indentation to remove

string oneLine = """He said "hello!" this morning.""";   // single line: must not start or end with a quote

string withTriple = """"
    Contains """ three quotes inside, so the delimiter uses four.
    """";
```

| Rule | Detail |
|---|---|
| delimiter | at least three `"`; use more than the longest quote run inside the text |
| multi-line form | the newline after the opening quotes and before the closing quotes is **not** part of the value |
| indentation | the whitespace to the left of the closing quotes is removed from every line; a line indented less than that is a compile error |
| content right of the closing column | preserved (JSON, YAML, XML keep their shape) |
| single-line form | opening and closing on one line; the text cannot start or end with a quote character |

Interpolated raw strings:

```csharp
int x = 2;
int y = 3;

string point = $"""The point "{x}, {y}" is {Math.Sqrt((x * x) + (y * y)):F3} from the origin""";

string jsonBody = $$"""
    {
        "x": {{x}},
        "y": {{y}}
    }
    """;                                  // $$ : holes use {{ }}, single braces are literal text
```

- The number of leading `$` is the number of braces needed for a hole; shorter brace runs are literal text. Use `$$` or `$$$` for JSON, CSS, templates.
- Add `// lang=json` or `// lang=regex` above a declaration, or put `[StringSyntax(StringSyntaxAttribute.Json)]` on a parameter, so editors validate and color the content.
- Closing delimiter column rules mean the literal can be indented to match surrounding code without changing the value.

## UTF-8 literals

`C# 11` The `u8` suffix produces a `ReadOnlySpan<byte>` of UTF-8 bytes, stored in the assembly's data section (no allocation).

```csharp
ReadOnlySpan<byte> auth = "AUTH "u8;
byte[] copy = "AUTH "u8.ToArray();                     // allocates a mutable array
private static ReadOnlySpan<byte> ContentType => "application/json"u8;   // static property, zero allocation
```

- A UTF-8 literal is a **runtime constant**, not a compile-time constant: it cannot be a `const`, an attribute argument or an optional parameter default.
- `$` and `u8` cannot be combined on one expression; for dynamic text use `Encoding.UTF8.GetBytes` or `Utf8.TryWrite` with a UTF-8 interpolation handler on supported APIs.
- Type: `ReadOnlySpan<byte>`, not `byte[]`. A span cannot be a field of a class; expose a static property (above) or copy once with `.ToArray()`.
- Use for protocol constants, JSON property names compared against `Utf8JsonReader`, and HTTP headers.

## Escape sequences

| Escape | Character |
|---|---|
| `\'`, `\"`, `\\` | quote, double quote, backslash |
| `\0` | null (U+0000) |
| `\a`, `\b`, `\f`, `\v` | alert, backspace, form feed, vertical tab |
| `\n`, `\r`, `\t` | line feed, carriage return, tab |
| `\uXXXX` | UTF-16 code unit, exactly four hex digits |
| `\UXXXXXXXX` | Unicode code point, exactly eight hex digits (can yield a surrogate pair) |
| `\xH[H][H][H]` | variable-length hex (one to four digits); avoid |
| `\e` | ESCAPE, U+001B (`C# 13`) |

- `C# 13` `\e` replaces `\u001b` and `\x1b`. `\x1b` is hazardous: if the next characters are valid hex digits they become part of the escape (`"\x1bAB"`).
- Prefer `\u` or `\U` over `\x` when a hex escape is needed.
- `Environment.NewLine` vs `"\n"`: use `"\n"` in text with fixed line endings (protocols, generated files) and `Environment.NewLine` only for user-facing OS-specific output.
- Verbatim and raw literals do not process escapes.

```csharp
const string RESET = "\e[0m";
const string RED = "\e[31m";
Console.WriteLine($"{RED}error{RESET}");
```

## Char literals

`char` is one UTF-16 code unit. A character outside the Basic Multilingual Plane needs two `char` values (a surrogate pair) or a `string`/`Rune`.

```csharp
char letter = 'A';
char tab = '\t';
char alpha = '\u03B1';
char quote = '\'';
int code = letter;                // implicit char to int
char next = (char)(letter + 1);   // arithmetic yields int; cast back
```

- Use `System.Text.Rune` when iterating code points, not `char`.
- `char` comparisons are ordinal; culture-aware work belongs in string APIs with an explicit `StringComparison`.

## Numeric literals

| Form | Example | Since |
|---|---|---|
| decimal / hex | `42`, `0x2A`, `0XFF` | 1 |
| binary | `0b0010_1010` | 7 |
| digit separators | `1_000_000`, `0xFF_EC_DE_5E`, `3.141_592` | 7 |
| leading underscore after the prefix | `0x_FF`, `0b_1010` | 7.2 |
| exponent | `1.5e3`, `2E-4` | 1 |

Suffixes:

| Suffix | Type | Note |
|---|---|---|
| none | `int`, then `uint`, `long`, `ulong` by value; `double` when a decimal point or exponent is present | |
| `L` / `l`, `U` / `u`, `UL` / `ul` | `long`, `uint`, `ulong` | prefer uppercase `L`: `l` looks like `1` |
| `F` / `f` | `float` | |
| `D` / `d` | `double` | |
| `M` / `m` | `decimal` | `0.1m`; `0.1` is a `double` and does not convert implicitly |

```csharp
const int MAX_RETRIES = 3;
const long ONE_MILLION = 1_000_000L;
const uint FLAGS = 0b1010_0001;
const decimal TAX_RATE = 0.0825m;
float ratio = 1.5f;
double mixed = 10 / 4;          // 2: integer division happens first
double exact = 10 / 4.0;        // 2.5
```

- There is no literal suffix for `byte`, `sbyte`, `short`, `ushort`; use an implicit constant conversion (`byte b = 255;`) or a cast.
- Constants use `UPPER_SNAKE_CASE` in this style guide; separators group by thousands (decimal) or nibbles/bytes (hex, binary).
- `nint` and `nuint` have no suffix; see [memory-ref-and-unsafe.md](memory-ref-and-unsafe.md).
- Monetary values: `decimal` with the `m` suffix; never `double`.
- Overflow of a constant expression is a compile error even in unchecked context unless the expression is wrapped in `unchecked(...)`.

## Pitfalls

- `$"..."` with a ternary and no parentheses: the `:` is read as the format separator.
- A single `$` raw literal containing `{` and `}` (JSON) breaks: use `$$` or put the JSON in a non-interpolated raw literal and fill values with a serializer.
- Raw literal where a content line is indented less than the closing quotes: compile error; align or move the closing delimiter.
- `"\x1b" + "[0m"` style bugs: prefer `\e`.
- Appending to a string in a loop is O(n^2): use `StringBuilder` or `string.Join`.
- Comparing strings: use `StringComparison.Ordinal` or `OrdinalIgnoreCase` for identifiers and protocol text, culture comparison only for user-facing text.

## Performance notes

- Interpolation (`$"..."`) is compiled to an interpolated string handler with a pooled buffer: it is usually cheaper than `string.Format` and `+` chains, and it avoids boxing value-type holes.
- Concatenating in a loop allocates a new string each time: use `StringBuilder`, `string.Join`, or `string.Create`; for one expression `$"..."` or `string.Concat` is fine.
- `"text"u8` is stored in the assembly and costs no allocation; keep protocol and JSON-name constants as `ReadOnlySpan<byte>` instead of encoding strings at run time.
- Compare with `StringComparison.Ordinal`/`OrdinalIgnoreCase` (cheaper than culture comparison); do not call `ToLower()`/`ToUpper()` just to compare.
- Do not format values you will not use: a log call with an interpolated string formats even when the level is disabled; use a message template or a handler that checks `IsEnabled`.

## Sources

- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/tokens/interpolated
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/reference-types
- https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/integral-numeric-types
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-13
- https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-version-history

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
