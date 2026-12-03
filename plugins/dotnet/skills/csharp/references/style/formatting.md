# C# Formatting

Whitespace, braces, wrapping, blank lines, namespaces, `using` directives, file headers, and how editorconfig style
rules are enforced.

Applies to: C# 12+ / .NET 8+ (editorconfig-based style). These are defaults; a project's own .editorconfig wins.

## Contents

- [Where the rules live](#where-the-rules-live)
- [File shape](#file-shape)
- [Braces](#braces)
- [Indentation inside blocks](#indentation-inside-blocks)
- [Spacing](#spacing)
- [Line breaks inside expressions](#line-breaks-inside-expressions)
- [Blank lines](#blank-lines)
- [Namespaces](#namespaces)
- [Using directives](#using-directives)
- [File header](#file-header)
- [Enforcement](#enforcement)
- [Sources](#sources)

## Where the rules live

The shipped template (`assets/editorconfig.template`) goes at the repository root as the single `.editorconfig` authority. It uses `root = true`, so nothing above it applies.

| Section | Applies to | Carries |
|---|---|---|
| `[*]` | every file | `charset = utf-8` only |
| `[*.{csproj,sln,props,targets}]` | MSBuild files | the same whitespace settings as C# (tabs, width 4, CRLF, final newline) |
| `[*.cs]` | C# files | whitespace, code-style, formatting and naming rules |

Prose in this skill shows code indented with spaces so it renders predictably. Real `.cs` files use tabs.

## File shape

| Key | Value | Meaning |
|---|---|---|
| `indent_style` | `tab` | indent with tabs, never spaces |
| `indent_size` | `4` | indent width |
| `tab_width` | `4` | a tab renders as 4 columns |
| `end_of_line` | `crlf` | Windows line endings in the default config |
| `insert_final_newline` | `true` | every file ends with a newline |
| `trim_trailing_whitespace` | `true` | no trailing spaces or tabs on any line |
| `charset` | `utf-8` | UTF-8 (set once under `[*]`) |

- Pick one line-ending policy per repository. If the project's `.editorconfig` says `lf`, or a `.gitattributes` rule
  normalizes endings, follow it instead of CRLF.
- Never mix tabs and spaces for indentation. Alignment of continuation lines uses the indent unit, not manual spaces.

## Braces

| Key | Value | Rule |
|---|---|---|
| `csharp_new_line_before_open_brace` | `all` | Allman: the opening brace goes on its own line, for every construct |
| `csharp_new_line_before_else` | `true` | `else` starts a new line after the closing brace |
| `csharp_new_line_before_catch` | `true` | `catch` starts a new line |
| `csharp_new_line_before_finally` | `true` | `finally` starts a new line |
| `csharp_prefer_braces` | `true:suggestion` | braces on every block, including single statements (IDE0011) |
| `csharp_preserve_single_line_blocks` | `true` | the formatter leaves existing one-line blocks such as `{ get; init; }` alone |
| `csharp_preserve_single_line_statements` | `true` | the formatter does not split several statements on one line |

```csharp
// Correct
if (order.IsPaid)
{
    Ship(order);
}
else
{
    Hold(order);
}

try
{
    Process(order);
}
catch (InvalidOperationException)
{
    throw;
}
finally
{
    Release(order);
}

// Incorrect: no braces, K&R placement
if (order.IsPaid) Ship(order);
if (order.IsPaid) {
    Ship(order);
}
```

"Preserve" keys only stop the formatter from rewriting existing one-liners. Write new code with braces on their own
lines. Auto-property accessors (`{ get; init; }`) and empty bodies (`{ }`) are the accepted one-line forms.

## Indentation inside blocks

| Key | Value | Effect |
|---|---|---|
| `csharp_indent_block_contents` | `true` | indent the contents of a block |
| `csharp_indent_braces` | `false` | braces sit at the indent of the owning statement |
| `csharp_indent_case_contents` | `true` | statements under a `case` are indented |
| `csharp_indent_case_contents_when_block` | `true` | a `{ }` block under a `case` is indented too |
| `csharp_indent_switch_labels` | `true` | `case` labels are indented inside `switch` |
| `csharp_indent_labels` | `one_less_than_current` | a `goto` label sits one level left of the code |

```csharp
switch (status)
{
    case OrderStatus.Paid:
        Ship(order);
        break;
    case OrderStatus.Cancelled:
        {
            Refund(order);
            break;
        }
}
```

Prefer a `switch` expression where each arm yields a value ([language-preferences.md](language-preferences.md)).

## Spacing

| Key | Value | Result |
|---|---|---|
| `csharp_space_after_keywords_in_control_flow_statements` | `true` | `if (x)`, `for (...)`, `while (x)` |
| `csharp_space_between_parentheses` | `false` | `(x)` not `( x )` |
| `csharp_space_between_method_declaration_name_and_open_parenthesis` | `false` | `Run(int x)` not `Run (int x)` |
| `csharp_space_between_method_declaration_parameter_list_parentheses` | `false` | `Run(int x)` not `Run( int x )` |
| `csharp_space_between_method_declaration_empty_parameter_list_parentheses` | `false` | `Run()` |
| `csharp_space_between_method_call_name_and_opening_parenthesis` | `false` | `Run(x)` |
| `csharp_space_between_method_call_parameter_list_parentheses` | `false` | `Run(x)` |
| `csharp_space_between_method_call_empty_parameter_list_parentheses` | `false` | `Run()` |
| `csharp_space_after_comma` / `csharp_space_before_comma` | `true` / `false` | `Run(a, b)` |
| `csharp_space_after_dot` / `csharp_space_before_dot` | `false` / `false` | `a.b` |
| `csharp_space_after_semicolon_in_for_statement` | `true` | `for (int i = 0; i < n; i++)` |
| `csharp_space_before_semicolon_in_for_statement` | `false` | no space before `;` |
| `csharp_space_around_binary_operators` | `before_and_after` | `a + b`, `a && b` |
| `csharp_space_after_cast` | `false` | `(int)value` not `(int) value` |
| `csharp_space_before_open_square_brackets` | `false` | `items[0]` |
| `csharp_space_between_empty_square_brackets` | `false` | `int[]` |
| `csharp_space_between_square_brackets` | `false` | `items[0]` not `items[ 0 ]` |
| `csharp_space_before_colon_in_inheritance_clause` / `csharp_space_after_colon_in_inheritance_clause` | `true` / `true` | `class A : B` |
| `csharp_space_around_declaration_statements` | `ignore` | the formatter leaves spacing inside a declaration alone |

```csharp
for (int i = 0; i < items.Length; i++)
{
    total += (int)items[i].Price * items[i].Quantity;
}
```

## Line breaks inside expressions

| Key | Value | Rule |
|---|---|---|
| `csharp_new_line_before_members_in_object_initializers` | `true` | one member per line in a multi-line object initializer |
| `csharp_new_line_before_members_in_anonymous_types` | `true` | one member per line in a multi-line anonymous type |
| `csharp_new_line_between_query_expression_clauses` | `true` | each `from`, `where`, `select` clause on its own line |
| `dotnet_style_operator_placement_when_wrapping` | `beginning_of_line` | a wrapped expression starts the next line with the operator |

```csharp
Order order = new()
{
    Id = id,
    Customer = customer,
    Lines = lines,
};

bool eligible = order.IsPaid
    && order.Lines.Count > 0
    && !order.IsCancelled;
```

Wrapping conventions without an editorconfig key (follow them when the project is silent):

- Wrap a call with many arguments or a long signature one parameter per line, indented one level, with the closing
  parenthesis on the last parameter's line.
- Wrap a fluent chain with the leading dot on each continuation line, indented one level. Keep lines near 120 columns.

```csharp
public async Task<Order?> GetOrderAsync(
    string orderId,
    CancellationToken cancellationToken = default)
{
    return await _orders
        .Where(o => o.Id == orderId)
        .FirstOrDefaultAsync(cancellationToken)
        .ConfigureAwait(false);
}
```

## Blank lines

The `*_experimental` blank-line rules (IDE2000 to IDE2006) are all set to `true`, which means the formatter permits
the blank line instead of flagging it. They never fail a build. Follow these conventions anyway:

| Key | Value | Convention |
|---|---|---|
| `dotnet_style_allow_multiple_blank_lines_experimental` | `true` | use at most one blank line in a row |
| `dotnet_style_allow_statement_immediately_after_block_experimental` | `true` | a blank line after a closing `}` before the next statement reads better |
| `csharp_style_allow_blank_lines_between_consecutive_braces_experimental` | `true` | do not leave a blank line between two closing braces |
| `csharp_style_allow_embedded_statements_on_same_line_experimental` | `true` | still put the body of `if`, `foreach`, `while` on its own braced block |
| `csharp_style_allow_blank_line_after_colon_in_constructor_initializer_experimental` | `true` | no blank line after `:` in `: base(...)` or `: this(...)` |
| `csharp_style_allow_blank_line_after_token_in_conditional_expression_experimental` | `true` | no blank line after `?` or `:` of a ternary |
| `csharp_style_allow_blank_line_after_token_in_arrow_expression_clause_experimental` | `true` | no blank line after `=>` of an expression body |

- One blank line between members and between logical steps inside a method.
- No blank line directly after an opening `{` or before a closing `}`. A blank line follows a block of guard clauses.

## Namespaces

| Key | Value | Rule |
|---|---|---|
| `csharp_style_namespace_declarations` | `file_scoped:suggestion` | `namespace Contoso.Shop;` with no braces (IDE0161) |
| `dotnet_style_namespace_match_folder` | `true` | the namespace mirrors the folder path under the project root (IDE0130) |
| `csharp_style_prefer_top_level_statements` | `false` | an entry point uses a `Program` class with `Main`, not top-level statements |

```csharp
namespace Contoso.Shop.Orders;

public sealed class OrderService
{
}
```

One namespace per file. Declare it before any type and after the `using` directives.

## Using directives

| Key | Value | Rule |
|---|---|---|
| `csharp_using_directive_placement` | `outside_namespace:suggestion` | `using` goes above the namespace declaration (IDE0065) |
| `dotnet_sort_system_directives_first` | `true` | `System.*` directives come first |
| `dotnet_separate_import_directive_groups` | `true` | a blank line separates directive groups |

```csharp
using System.Globalization;
using System.Text.Json;

using Microsoft.Extensions.Logging;

using Contoso.Shop.Orders;

namespace Contoso.Shop.Billing;
```

- Alphabetize within a group. `System.*` always forms the first group; the IDE's "Remove and Sort Usings" command
  and `dotnet format` decide any finer grouping, so accept what they produce instead of hand-arranging.
- With `ImplicitUsings` enabled the SDK adds common namespaces globally (`System`, `System.Linq`,
  `System.Threading.Tasks`, and others). Do not repeat them.
- Remove unused directives (IDE0005). Prefer one `global using` file or project `<Using>` items for namespaces used
  nearly everywhere, instead of per-file repetition.
- Never use a fully qualified name to avoid a directive unless two types genuinely collide.

## File header

`file_header_template` (IDE0073) is a project-level choice.

- If the project defines a header, every `.cs` file starts with it, before any `using` directive.
- Write the header text once in the editorconfig value. The tooling adds the `//` comment prefix and inserts the
  header when it is missing.
- Write line breaks inside the editorconfig value as `\r\n` escape sequences. The value stays on one line.
- The template may contain the `{fileName}` placeholder, which the tooling replaces with the file's name.
- `file_header_template = unset` (or omitting the key) means no header is required or inserted.
- Never invent a header, a copyright owner or a license on your own. Copy the one the project already uses.

Shape of a generated header (placeholders, not real text):

```csharp
// Copyright (c) <year> <owner>. Licensed under the <license> License.

using System.Text.Json;
```

## Enforcement

How editorconfig style rules reach the developer, and which ones can fail a build.

**Who reads the file.** The compiler and Roslyn analyzers, IDEs (Visual Studio, VS Code, Rider), and
`dotnet format` all read `.editorconfig`. An option such as `csharp_prefer_braces = true` states the preference. Its
severity decides what happens when code disagrees.

**Setting severity.**

| Form | Example | Scope |
|---|---|---|
| Option suffix | `csharp_prefer_braces = true:suggestion` | the one rule behind the option |
| Rule ID | `dotnet_diagnostic.IDE0011.severity = warning` | one rule; wins over category and global entries |
| Category | `dotnet_analyzer_diagnostic.category-Style.severity = warning` | every rule of a category that is enabled by default |
| Global | `dotnet_analyzer_diagnostic.severity = suggestion` | every rule enabled by default |

An option written without `:severity` leaves the rule at its own default severity, which for most style rules is
hidden. The preference then only steers IDE code generation and cleanup, and the compiler reports nothing. On .NET 8
and older SDKs the option suffix may not be honored at build time; the rule-ID form always is.

**Severity values.**

| Value | Build behavior |
|---|---|
| `error` | build error; fails the build |
| `warning` | build warning; fails only when warnings are treated as errors |
| `suggestion` | build message and IDE hint; never fails a build |
| `silent` | not visible; still used by IDE code generation and cleanup |
| `none` | rule suppressed completely |
| `default` | the rule's built-in default severity |

**Build integration.**

- `EnforceCodeStyleInBuild=true` makes the build run the IDE (code-style) analyzers, so they report at their
  configured severity. Without it, style rules show only in the IDE. Set it in the project or a shared props file.
- `TreatWarningsAsErrors=true` (or `-warnaserror`) promotes warnings to errors. It does **not** raise a
  `suggestion`. A rule configured as `suggestion` fails no build, even in CI with warnings as errors.
- To make a style rule break the build, set its severity to `warning` (plus warnings-as-errors) or to `error`.
- Naming rules differ: the severity in a `dotnet_naming_rule` is honored by IDEs only. To enforce naming at build,
  set `dotnet_diagnostic.IDE1006.severity` ([naming.md](naming.md#enforcement)).
- Generated code (designer files, `*.g.cs`, `*.generated.cs`) is skipped by analyzers; `generated_code = true` marks
  more files.

**`dotnet format`.**

| Command | Does |
|---|---|
| `dotnet format` | whitespace, style and analyzer fixes in one run |
| `dotnet format whitespace` | only whitespace rules (indentation, spacing, new lines) |
| `dotnet format style` | only code-style rules (IDE rules) |
| `dotnet format analyzers` | only analyzer rules (CA rules and third-party) |
| `--severity info\|warn\|error` | minimum severity to fix; the default is `warn` |
| `--verify-no-changes` | report and exit non-zero instead of rewriting; use as a check |
| `--diagnostics IDE0011 ...` | restrict to listed rule IDs |
| `--include` / `--exclude` | limit to paths |

Because the default `--severity` is `warn`, rules set to `suggestion` are **not** fixed by a plain `dotnet format`.
Run `dotnet format style --severity info` to apply them. `dotnet format` may restore and compile the project; run it
only against trusted code. If no CI job runs `dotnet format --verify-no-changes`, style drift is invisible to the
build, so run the formatter before committing.

## Sources

- [Code-style rules overview](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/)
- [C# formatting options](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/csharp-formatting-options)
- [IDE0055 fix formatting](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/ide0055)
- [IDE0073 file header](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/ide0073)
- [IDE0160 and IDE0161 namespace declarations](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/ide0160-ide0161)
- [Configure code analysis rules (severity)](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/configuration-options)
- [dotnet format](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-format)
- [EditorConfig specification](https://editorconfig.org/)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
