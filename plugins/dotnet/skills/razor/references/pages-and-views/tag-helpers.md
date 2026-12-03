# Tag helpers

Built-in tag helper catalog, `asp-append-version`, authoring a tag helper, scope control, and tag helpers vs HTML helpers vs
view components.

Applies to: ASP.NET Core 1.0 - 10 (`.cshtml` only; tag helpers are not supported in Razor components)

## Contents

- [What tag helpers are](#what-tag-helpers-are)
- [Built-in catalog](#built-in-catalog)
- [Common usage](#common-usage)
- [asp-append-version](#asp-append-version)
- [Authoring a tag helper](#authoring-a-tag-helper)
- [Scope and opt-out](#scope-and-opt-out)
- [Tag helpers vs HTML helpers vs view components](#tag-helpers-vs-html-helpers-vs-view-components)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## What tag helpers are

Tag helpers let server-side C# participate in rendering HTML elements in `.cshtml`. They target elements by tag name,
attribute name or parent tag, and look like ordinary HTML (`<input asp-for="Email" />`). They are authored in C#, derive from
`TagHelper`, and expose only `Process` and `ProcessAsync`. They modify the element and its content but do not own it, and
several can act on one element.

They are **not supported in `.razor` files**. Razor components are tags that map to component classes.

## Built-in catalog

Register the built-in set once, in `_ViewImports.cshtml`:

```razor
@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers
```

| Tag helper | Targets | Key attributes |
|---|---|---|
| Anchor | `<a>` | `asp-page`, `asp-page-handler`, `asp-controller`, `asp-action`, `asp-area`, `asp-route`, `asp-route-{name}`, `asp-all-route-data`, `asp-fragment`, `asp-host`, `asp-protocol` |
| Cache | `<cache>` | `enabled`, `expires-after`, `expires-sliding`, `expires-on`, `vary-by`, `vary-by-header`, `vary-by-query`, `vary-by-route`, `vary-by-cookie`, `vary-by-user`, `vary-by-culture`, `priority` |
| Component | `<component>` | `type`, `render-mode`, `param-{Name}` |
| Distributed cache | `<distributed-cache>` | `name` (required), the cache attributes above; uses the registered `IDistributedCache` (in-memory fallback when none) |
| Environment | `<environment>` | `include`, `exclude`, `names` |
| Form | `<form>` | `asp-page`, `asp-page-handler`, `asp-controller`, `asp-action`, `asp-area`, `asp-route-{name}`, `asp-antiforgery`, `asp-fragment` |
| Form action | `<button>`, `<input type="submit">` | `asp-page`, `asp-page-handler`, `asp-action`, `asp-controller`, `asp-route-{name}`; emits `formaction` |
| Image | `<img>` | `asp-append-version` |
| Input | `<input>` | `asp-for`, `asp-format` |
| Label | `<label>` | `asp-for` |
| Link | `<link>` | `asp-append-version`, `asp-href-include`, `asp-href-exclude`, `asp-fallback-href`, `asp-fallback-test-*` |
| Partial | `<partial>` | `name`, `model` or `for`, `view-data` |
| Persist component state | `<persist-component-state />` | none (see [layouts-partials-view-components.md](layouts-partials-view-components.md)) |
| Script | `<script>` | `asp-src-include`, `asp-fallback-src`, `asp-fallback-test`, `asp-append-version` |
| Select | `<select>` | `asp-for`, `asp-items` |
| Textarea | `<textarea>` | `asp-for` |
| Validation message | `<span>` | `asp-validation-for` |
| Validation summary | `<div>` | `asp-validation-summary` (`All`, `ModelOnly`, `None`) |

Some built-in tag helpers are not listed in the docs because the Razor engine uses them internally; for example the tilde
(`~`) tag helper that expands to the site root path.

## Common usage

```razor
<a asp-page="/Products/Details" asp-route-id="@item.Id">@item.Name</a>
<a asp-controller="Home" asp-action="Index" asp-fragment="top">Home</a>

<form method="post" asp-page-handler="Save">
    <label asp-for="Input.Email"></label>
    <input asp-for="Input.Email" />
    <span asp-validation-for="Input.Email"></span>
    <button type="submit" asp-page-handler="Delete" asp-route-id="@Model.Id">Delete</button>
</form>

<environment include="Development">
    <script src="~/lib/jquery/dist/jquery.js"></script>
</environment>
<environment exclude="Development">
    <script src="~/lib/jquery/dist/jquery.min.js" asp-append-version="true"></script>
</environment>

<cache expires-after="@TimeSpan.FromMinutes(5)" vary-by="@Model.CategoryId">
    @await Component.InvokeAsync("TopProducts")
</cache>

<distributed-cache name="menu" expires-sliding="@TimeSpan.FromMinutes(10)">
    <partial name="_Menu" />
</distributed-cache>
```

- Tag helper attribute names are lowercase kebab-case; C# property names become `kebab-case` attributes.
- `asp-for` and `asp-validation-for` take a **model expression**, not a string. `<label asp-for="Movie.Title">` generates
  `<label for="Movie_Title">Title</label>`.
- `<cache>` stores in the **server's memory**, per server instance. Use `<distributed-cache>` with a registered
  `IDistributedCache` (SQL Server, Redis or a third-party store) for shared state; without one it also falls back to memory.
- `<environment>` compares against the hosting environment name.
- C# is not allowed in the tag declaration area. Use an attribute expression:

```razor
@* Invalid *@
<input asp-for="LastName" @(Model?.LicenseId is null ? "disabled" : string.Empty) />

@* Valid: a false result removes the attribute *@
<input asp-for="LastName" disabled="@(Model?.LicenseId is null)" />
```

## asp-append-version

`asp-append-version="true"` on `<img>`, `<link>` and `<script>` appends a version derived from the file content, so clients
receive a new URL when the file changes and can cache aggressively otherwise.

```razor
<link rel="stylesheet" href="~/css/site.css" asp-append-version="true" />
<script src="~/js/site.js" asp-append-version="true"></script>
<img src="~/images/logo.png" asp-append-version="true" alt="Logo" />
```

- `.NET 9+`: with `app.MapStaticAssets()` and `.WithStaticAssets()` on the endpoint, tag helpers generate fingerprinted URLs
  (`/css/site.<hash>.css`) and the assets get build-time compression and content-based ETags.
- A file outside `wwwroot` is only versioned when the static file provider serves it; see the "serve files from multiple
  locations" guidance.
- Set it for every project-owned static file; external CDN URLs are not versioned.
- Configure all instances of one tag helper at once with `ITagHelperInitializer<TTagHelper>`:

```csharp
public class AppendVersionTagHelperInitializer : ITagHelperInitializer<ScriptTagHelper>
{
    public void Initialize(ScriptTagHelper helper, ViewContext context)
    {
        helper.AppendVersion = true;
    }
}

builder.Services.AddSingleton<ITagHelperInitializer<ScriptTagHelper>, AppendVersionTagHelperInitializer>();
```

## Authoring a tag helper

Derive from `TagHelper`, override `Process` or `ProcessAsync` (override one; if you need `await`, override
`ProcessAsync`). The class name minus the `TagHelper` suffix, in kebab-case, is the element it targets (`EmailTagHelper`
targets `<email>`); public settable properties become attributes.

```csharp
using Microsoft.AspNetCore.Razor.TagHelpers;

namespace MyApp.TagHelpers;

[HtmlTargetElement("email")]
public class EmailTagHelper : TagHelper
{
    private const string Domain = "contoso.com";

    [HtmlAttributeName("subject")]
    public string? Subject { get; set; }

    public override async Task ProcessAsync(TagHelperContext context, TagHelperOutput output)
    {
        TagHelperContent child = await output.GetChildContentAsync();
        string address = $"{child.GetContent()}@{Domain}";

        output.TagName = "a";
        output.TagMode = TagMode.StartTagAndEndTag;
        output.Attributes.SetAttribute("href", $"mailto:{address}");
        output.Content.SetContent(address);
    }
}
```

```razor
@addTagHelper *, MyApp

<email subject="Hello">support</email>
@* <a href="mailto:support@contoso.com">support@contoso.com</a> *@
```

Authoring API:

| Item | Role |
|---|---|
| `[HtmlTargetElement("tag", Attributes = "a,b", ParentTag = "x", TagStructure = ...)]` | Choose elements by name, required attributes, parent, structure |
| `[HtmlAttributeName("name")]` | Explicit attribute name; `DictionaryAttributePrefix` binds `asp-route-*` style prefixes |
| `[HtmlAttributeNotBound]` | Property is not settable from markup (for example an injected `ViewContext`) |
| `[ViewContext]` | Receives the `ViewContext` (combine with `[HtmlAttributeNotBound]`) |
| `ModelExpression` property | Binds `asp-for` style attributes; gives metadata (`For.Name`, `For.Metadata`) |
| `output.TagName`, `Attributes`, `Content`, `PreContent`, `PostContent`, `SuppressOutput()` | Shape the rendered element |
| `Content.SetContent(string)` / `SetHtmlContent(string)` | Encoded text vs raw HTML (raw only for trusted markup) |
| `[RestrictChildren("li")]` | Limit allowed child tags |
| `Order` | Run order when several tag helpers target one element |
| `TagMode.SelfClosing` / `StartTagAndEndTag` / `TagStructure.WithoutEndTag` | Self-closing behavior |

- Tag helpers are created per request through DI: inject `IUrlHelperFactory`, `ILogger<T>` or application services by
  constructor.
- Register the assembly that contains the class: `@addTagHelper *, MyApp` (assembly name, not namespace).
- Several tag helpers can target one element; give attributes distinct names, and use `Order` when output depends on
  sequence.
- A self-closed element (`<email />`) produces self-closed output unless the helper sets `output.TagMode`; self-closed `<a />`
  is invalid HTML, so set `TagMode.StartTagAndEndTag` (as above) when the output needs content.
- Prefer a tag helper over an HTML helper when the result is HTML markup tied to an element. Prefer a view component when the
  work needs its own view and data access.

## Scope and opt-out

| Tool | Effect |
|---|---|
| `@addTagHelper *, Assembly` | All tag helpers in the assembly |
| `@addTagHelper Ns.EmailTagHelper, Assembly` | One tag helper by full name |
| `@addTagHelper Ns.E*, Assembly` | Wildcard suffix on the full name |
| `@removeTagHelper ...` | Same two parameters; removes a previously added one |
| `@tagHelperPrefix th:` | Only elements that start with the prefix are tag-helper-enabled |
| `<!span asp-validation-for="Email"></!span>` | `!` opt-out on **both** the opening and closing tag |

```razor
@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers
@addTagHelper *, MyApp
@tagHelperPrefix th:
```

With a prefix: `<th:label asp-for="Email"></th:label>`, while a plain `<label>` is left alone.

Scope rules:

- Directives in `_ViewImports.cshtml` apply to every view in the folder and below. `_ViewImports` is additive: a file in a
  subfolder adds to, not replaces, the root file's `@addTagHelper` set.
- `@addTagHelper` or `@removeTagHelper` in a single view limits the change to that view.
- `@tagHelperPrefix` follows the same hierarchy rules; the closest file wins.

## Tag helpers vs HTML helpers vs view components

| | Tag helper | HTML helper | View component |
|---|---|---|---|
| Syntax | HTML-like attributes on elements | `@Html.Method(...)` C# call | `<vc:name>` or `Component.InvokeAsync` |
| Authoring | Class deriving from `TagHelper` | Extension on `IHtmlHelper` | Class plus its own `.cshtml` view |
| Output | Modifies an existing element | Returns `IHtmlContent` | Renders a full view |
| IntelliSense | Rich, attribute-aware | Arguments are mostly strings | Parameters as attributes |
| Typical use | Forms, links, caching, small markup helpers | Existing code, no tag helper available | Reusable block with logic or data access |

Tag helpers do not replace HTML helpers; there is not a tag helper for every HTML helper. Mixed use is normal. Compared with
ASP.NET Web Forms server controls, tag helpers have no lifecycle, no DOM and no browser detection, and cannot reach other
parts of the page.

## Performance

- `<cache>` and `<distributed-cache>` skip re-rendering their content until it expires or is evicted. Add `vary-by-*` for every
  dimension that changes the output (`vary-by-user`, `vary-by-culture`, `vary-by`), or one visitor sees another's content.
- `priority` only hints eviction order under memory pressure; it never guarantees retention.
- `asp-append-version` lets clients cache static files for a long time and still pick up changes.

## Pitfalls

- A tag helper attribute in a `.razor` file does nothing; use components and directive attributes there.
- `@addTagHelper` missing: `asp-*` attributes render literally as unknown HTML attributes and nothing is bound.
- `asp-for="@Model.Name"` or a string literal instead of `asp-for="Name"`: the attribute takes a model expression.
- A tag helper that rewrites a self-closed element into a non-void tag (such as `<a />`) emits invalid HTML; set
  `TagMode.StartTagAndEndTag`.
- Using `SetHtmlContent` with user input: it skips encoding. Use `SetContent` unless the markup is trusted.
- Registering by namespace (`@addTagHelper *, MyApp.TagHelpers`) instead of assembly name.
- `<cache>` assumed to be shared across servers: it is per-process memory.
- Forgetting `asp-append-version` on first-party scripts and styles: clients keep stale files.

## Sources

- [Tag Helpers in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/intro?view=aspnetcore-10.0)
- [ASP.NET Core built-in Tag Helpers](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/?view=aspnetcore-10.0)
- [Author Tag Helpers in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/authoring?view=aspnetcore-10.0)
- [Tag Helpers in forms in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/working-with-forms?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 9 (static asset delivery)](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0?view=aspnetcore-9.0)
- [Razor syntax reference for ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/razor?view=aspnetcore-10.0)
- [Cache Tag Helper in ASP.NET Core MVC](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/cache-tag-helper?view=aspnetcore-10.0)
- [Distributed Cache Tag Helper in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/distributed-cache-tag-helper?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
