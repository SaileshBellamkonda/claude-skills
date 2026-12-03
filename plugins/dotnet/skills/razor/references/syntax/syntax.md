# Razor syntax

Transitions between markup and C#: expressions, code blocks, control structures, comments, encoding, escaping,
whitespace, and where `.cshtml` and `.razor` parsing differ.

Applies to: ASP.NET Core 1.0 - 10 (syntax is stable; `@preservewhitespace` is `.NET 5+`)

## Contents

- [The `@` transition](#the--transition)
- [Implicit expressions](#implicit-expressions)
- [Explicit expressions](#explicit-expressions)
- [Generics in expressions](#generics-in-expressions)
- [Code blocks](#code-blocks)
- [Markup inside code: implicit, `<text>`, `@:`](#markup-inside-code-implicit-text-)
- [Control structures](#control-structures)
- [Comments](#comments)
- [Encoding and raw output](#encoding-and-raw-output)
- [Escaping `@` and email detection](#escaping--and-email-detection)
- [Conditional attributes](#conditional-attributes)
- [Whitespace](#whitespace)
- [Reserved keywords](#reserved-keywords)
- [`.cshtml` vs `.razor` parsing](#cshtml-vs-razor-parsing)
- [Common compile errors](#common-compile-errors)
- [Sources](#sources)

## The `@` transition

`@` switches from HTML to C#. If `@` is followed by a Razor reserved keyword it enters Razor-specific syntax (directive or
control structure); otherwise it is an expression. The default language outside a transition is HTML.

| Form | Example | Use |
|---|---|---|
| Implicit expression | `@Model.Title` | A single member chain or call |
| Explicit expression | `@(price * 1.2m)` | Anything with spaces, operators, generics |
| Code block | `@{ int n = 3; }` | Statements; nothing is rendered |
| Control structure | `@if (x) { ... }` | Branching and loops with markup bodies |
| Directive | `@using System.IO` | Changes how the file compiles |
| Comment | `@* ... *@` | Removed on the server |

## Implicit expressions

Start with `@` followed by C#. They end at the first character that cannot continue the expression.

```razor
<p>@DateTime.Now</p>
<p>@DateTime.IsLeapYear(2016)</p>
<p>@await DoSomething("hello", "world")</p>
```

- Except for `await`, an implicit expression must not contain spaces. `@DateTime.Now - TimeSpan.FromDays(7)` renders the
  date followed by the literal text ` - TimeSpan.FromDays(7)`.
- Implicit expressions cannot contain generics (see below).

## Explicit expressions

`@( ... )` with balanced parentheses. Everything inside is evaluated and rendered.

```razor
<p>Last week this time: @(DateTime.Now - TimeSpan.FromDays(7))</p>
<p>Age@(joe.Age)</p>
```

Prefer an explicit expression when:

- the expression has operators or spaces;
- text is concatenated directly onto the result (`Age@(joe.Age)` renders `Age33`; `Age@joe.Age` is read as an email
  address and renders unchanged);
- the expression contains generics (below);
- a C# keyword must be escaped (see [Reserved keywords](#reserved-keywords)).

## Generics in expressions

The `<` and `>` of a generic argument list are read as an HTML tag in an implicit expression.

```razor
@* Wrong: "The 'int' element wasn't closed" or "Cannot convert method group" *@
<p>@GenericMethod<int>()</p>

@* Right *@
<p>@(GenericMethod<int>())</p>

@{
    int value = GenericMethod<int>();
}
<p>@value</p>
```

Rule: wrap a generic call in `@( )` or call it from a code block, in both `.cshtml` and `.razor`.

## Code blocks

`@{ ... }` holds statements. Code is not rendered. Blocks and expressions in one file share a scope and run in order.

```razor
@{
    string quote = "The future depends on what you do today.";
}
<p>@quote</p>

@{
    quote = "Hate cannot drive out hate, only love can do that.";
}
<p>@quote</p>
```

Local functions in a code block can contain markup and act as templating methods:

```razor
@{
    void RenderName(string name)
    {
        <p>Name: <strong>@name</strong></p>
    }

    RenderName("Mahatma Gandhi");
    RenderName("Martin Luther King, Jr.");
}
```

In `.cshtml`, `@functions { ... }` members can also contain markup. In `.razor`, put members in `@code { ... }`.

## Markup inside code: implicit, `<text>`, `@:`

Inside a code block or control structure, a line that starts with an HTML tag switches back to markup (implicit
transition):

```razor
@{
    bool inCSharp = true;
    <p>Now in HTML, was in C# @inCSharp</p>
}
```

Use `<text>` or `@:` for output that has no enclosing tag. Without one of them a Razor runtime error occurs.

```razor
@for (int i = 0; i < people.Length; i++)
{
    Person person = people[i];
    <text>Name: @person.Name</text>
    @:Age: @person.Age
}
```

| Form | Scope | Whitespace |
|---|---|---|
| `<text>...</text>` | Delimited block, may span lines | Tag is not rendered; no whitespace before or after it appears in the output |
| `@:` | Rest of the current line | Line content is rendered as written |

Prefer `<text>` for multi-line fragments; prefer `@:` for a single line.

## Control structures

All aspects of code blocks (markup transitions, inline C#) apply. `else`, `else if`, `catch` and `finally` do not take `@`.

```razor
@if (value % 2 == 0)
{
    <p>The value was even.</p>
}
else if (value >= 1337)
{
    <p>The value is large.</p>
}
else
{
    <p>The value is odd and small.</p>
}

@switch (value)
{
    case 1:
        <p>The value is 1!</p>
        break;
}

@for (int i = 0; i < people.Length; i++)
{
    Person person = people[i];
    <p>Name: @person.Name</p>
}

@foreach (Person person in people)
{
    <p>Name: @person.Name</p>
}

@{ int j = 0; }
@while (j < people.Length)
{
    <p>@people[j].Name</p>
    j++;
}

@do
{
    j--;
} while (j > 0);

@using (Html.BeginForm())
{
    <button>Register</button>
}

@try
{
    throw new InvalidOperationException("You did something invalid.");
}
catch (Exception ex)
{
    <p>The exception message: @ex.Message</p>
}
finally
{
    <p>The finally statement.</p>
}

@lock (SomeLock)
{
    // Critical section.
}
```

- `@using (...) { }` is the compound statement (disposes the object, for example `Html.BeginForm`). The `@using Namespace`
  directive is a different construct; see
  [directives-and-directive-attributes.md](directives-and-directive-attributes.md).
- In `.razor`, loop bodies that render components over items with identity should add `@key`. Render only what is needed:
  page or virtualize long lists ([../components/performance.md](../components/performance.md#lists-key-virtualize-quickgrid)).

## Comments

```razor
@{
    /* C# comment */
    // Another C# comment
}
<!-- HTML comment: sent to the browser -->
@*
    Razor comment: removed on the server. It can wrap markup and code.
*@
```

Razor comments (`@* *@`) can wrap markup and code and are removed on the server. HTML comments are sent to the browser.

## Encoding and raw output

- A C# expression that evaluates to `string` is HTML-encoded.
- An expression that evaluates to `IHtmlContent` is rendered directly through `IHtmlContent.WriteTo`.
- Any other result is converted with `ToString` and encoded.

```razor
@("<span>Hello World</span>")          @* &lt;span&gt;Hello World&lt;/span&gt; *@
@Html.Raw("<span>Hello World</span>")  @* <span>Hello World</span> *@
```

| File kind | Raw markup API | Rule |
|---|---|---|
| `.cshtml` | `Html.Raw(string)`, `HtmlString`, `IHtmlContent` | Only for trusted or sanitized content |
| `.razor` | `(MarkupString)text` cast | Only for trusted or sanitized content |

```razor
@* .razor *@
<div>@((MarkupString)trustedHtml)</div>
```

Avoid raw output with user input. Sanitizing HTML is difficult; keep the default encoding. Details:
[../pages-and-views/filters-security-conventions.md](../pages-and-views/filters-security-conventions.md).

## Escaping `@` and email detection

- `@@` renders a single `@`: `<p>@@Username</p>` produces `<p>@Username</p>`.
- Email addresses in HTML attributes and content are not transitions: `<a href="mailto:Support@contoso.com">Support@contoso.com</a>`
  is untouched.
- Text glued to an expression is also read as an email address: use `Age@(joe.Age)`, not `Age@joe.Age`.
- CSS at-rules inside an inline `<style>` element start a Razor transition and must be doubled: write `@@media`,
  `@@keyframes` and `@@font-face`. Isolated CSS files (`.razor.css`) are plain CSS and need no escaping.

## Conditional attributes

If the value is `null` or `false` the attribute is omitted. `data-*` attributes are retained.

```razor
<div class="@false">False</div>                       @* <div>False</div> *@
<div class="@("active")">String</div>                 @* <div class="active"> *@
<input type="checkbox" checked="@true" />             @* checked="checked" *@
<input type="checkbox" checked="@false" />            @* attribute omitted *@
<div data-id="@null" data-active="@false"></div>      @* data-id="" data-active="False" *@
<button disabled="@(!canSave)">Save</button>
<div class="@(isActive ? "active" : null)"></div>
```

An SVG `<foreignObject>` element with Razor expressions inside is supported.

## Whitespace

- `.cshtml`: whitespace in markup is rendered as written. Use `<text>` or `@:` and tight layouts to control it.
- `.razor`: leading and trailing whitespace is removed when it is
  - leading or trailing within an element,
  - leading or trailing within a `RenderFragment` parameter (for example child content),
  - before or after a C# code block such as `@if` or `@foreach`.
- Whitespace removal is a rendering optimization (the default `@preservewhitespace` is `false`). Keep whitespace when a CSS
  rule such as `white-space: pre` depends on it: `@preservewhitespace true` (`.NET 5+`) at the top of the `.razor` file, or in
  `_Imports.razor` to cover a folder or the whole project.

```razor
@preservewhitespace true
```

## Reserved keywords

| Group | Keywords | Escape |
|---|---|---|
| Razor | `page`, `namespace`, `functions`, `inherits`, `model`, `section`, `helper` (not supported in ASP.NET Core) | `@(functions)` |
| C# (Razor-recognized) | `case`, `do`, `default`, `for`, `foreach`, `if`, `else`, `lock`, `switch`, `try`, `catch`, `finally`, `using`, `while` | `@(@case)` (first `@` escapes Razor, second escapes C#) |
| Reserved, unused | `class` | |

## .cshtml vs .razor parsing

Same transition rules, different compile targets. Differences that change what you can write:

| Topic | `.cshtml` | `.razor` |
|---|---|---|
| `await` in markup | `<p>@await GetAsync()</p>` works | Compiler error; await in `OnInitializedAsync` or an event handler |
| Attribute value mixing C# and text | `class="btn @extra"` works on HTML elements | Allowed on HTML elements; for a component parameter it fails ("complex content (mixed C# and markup)"). Compute the value in a property |
| Parameter name with `@` | n/a | Wrong: `@Title="@title"`. Right: `Title="@title"` |
| Member declarations | `@functions { }` | `@code { }` (alias; multiple blocks allowed) |
| Tag helpers | Yes, attribute-driven (`asp-for`) | None; components are tags, directive attributes drive behavior |
| Directive attributes (`@bind`) | Not available | Available |
| Whitespace | Preserved | Trimmed by default |
| Raw HTML | `Html.Raw` | `MarkupString` |
| C# in the tag declaration area | Not allowed with tag helpers: `<input asp-for="X" @(cond ? "disabled" : "") />` is invalid; use `disabled="@cond"` | Use attribute expressions or `@attributes` |
| Case | n/a | Directive attributes are case-sensitive: `@bind` and `@bind:event` are valid, `@Bind` and `@BIND` are invalid |

## Common compile errors

| Symptom | Cause | Fix |
|---|---|---|
| "The `int` element wasn't closed" | Generic call in an implicit expression | `@(GenericMethod<int>())` |
| "Cannot convert method group ... to non-delegate type" | Same, parsed differently | Same |
| Razor runtime error in a loop body | Text with no tag, `<text>` or `@:` | Wrap in `<text>` or prefix `@:` |
| Error reported far below the real mistake | Extra `@` inside a code block after mixing implicit and explicit expressions | Remove the stray `@` before the reported line |
| Date renders followed by ` - TimeSpan...` | Operator in an implicit expression | `@(a - b)` |
| `Age@joe.Age` renders literally | Email heuristic | `Age@(joe.Age)` |
| `@media` fails to compile in inline CSS | CSS at-rule read as a transition | `@@media` |
| "Component attributes do not support complex content" | Mixed text and `@expr` in a component parameter | Build the string in C# |
| `await` not allowed in component markup | Async call in a render expression | Move it to a lifecycle method |

## Sources

- [Razor syntax reference for ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/razor?view=aspnetcore-10.0)
- [ASP.NET Core Razor components](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/?view=aspnetcore-10.0)
- [Tag Helpers in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/intro?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
