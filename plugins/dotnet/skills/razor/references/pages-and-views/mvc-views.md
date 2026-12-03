# MVC views

Controllers returning views, view discovery, strongly typed views, `ViewData` / `ViewBag` / `TempData`, HTML helpers,
display and editor templates, view localization, static assets for views.

Applies to: ASP.NET Core 1.0 - 10 (`MapStaticAssets` / `WithStaticAssets` `.NET 9+`)

## Contents

- [Startup](#startup)
- [Controller to view](#controller-to-view)
- [View discovery](#view-discovery)
- [Strongly typed views](#strongly-typed-views)
- [ViewData, ViewBag and TempData](#viewdata-viewbag-and-tempdata)
- [HTML helpers](#html-helpers)
- [Display and editor templates](#display-and-editor-templates)
- [View localization](#view-localization)
- [Static assets for views and pages](#static-assets-for-views-and-pages)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Startup

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);

builder.Services.AddControllersWithViews();

WebApplication app = builder.Build();

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/Error");
    app.UseHsts();
}

app.UseHttpsRedirection();
app.UseRouting();
app.UseAuthorization();

app.MapStaticAssets();
app.MapControllerRoute(
        name: "default",
        pattern: "{controller=Home}/{action=Index}/{id?}")
    .WithStaticAssets();

app.Run();
```

Razor Pages and MVC coexist: add `AddRazorPages()` and `MapRazorPages()` next to the controller registration.

## Controller to view

```csharp
public class ProductsController : Controller
{
    private readonly IProductService _service;

    public ProductsController(IProductService service)
    {
        _service = service;
    }

    public async Task<IActionResult> Details(int id, CancellationToken cancellationToken)
    {
        ProductViewModel? model = await _service.FindAsync(id, cancellationToken);

        return model is null ? NotFound() : View(model);
    }

    [HttpPost]
    [ValidateAntiForgeryToken]
    public async Task<IActionResult> Edit(int id, ProductInput input, CancellationToken cancellationToken)
    {
        if (!ModelState.IsValid)
        {
            return View(input);
        }

        await _service.UpdateAsync(id, input, cancellationToken);
        TempData["Status"] = "Saved.";

        return RedirectToAction(nameof(Details), new { id });
    }
}
```

| Call | Result |
|---|---|
| `View()` | View named after the action, no model |
| `View(model)` | Same view, with a model |
| `View("Other", model)` | Named view |
| `View("~/Views/Other/Page.cshtml", model)` | Explicit path |
| `PartialView("_Row", model)` | Partial view result (no layout) |
| `ViewComponent("Name", args)` | View component result |
| `RedirectToAction`, `RedirectToRoute`, `LocalRedirect` | Redirects (use after a successful POST) |

Return `IActionResult` or `Task<IActionResult>` when branches return different results. Add `[ValidateAntiForgeryToken]` per
POST action, or `[AutoValidateAntiforgeryToken]` globally (see
[model-binding-forms-validation.md](model-binding-forms-validation.md)).

## View discovery

The engine searches in order and uses the first match. `View()` looks for the action name.

1. `/Views/{Controller}/{View}.cshtml`
2. `/Views/Shared/{View}.cshtml`
3. For areas: `/Areas/{Area}/Views/{Controller}/{View}.cshtml`, then `/Areas/{Area}/Views/Shared/{View}.cshtml`, then the
   global `Views/Shared`

- Razor Pages resolve under `/Pages` (current folder, parents, `/Shared`, `/Pages/Shared`, then `/Views/Shared`).
- Lookups are **case-sensitive** at the engine level, but the file system decides. On Windows a lookup that differs only in
  case still matches; on Linux and macOS it does not. Match file and folder case to controller, action, area and page names
  so a deployment finds its views on any OS.
- Precompiled views are looked up case-insensitively on all OS; two precompiled views differing only in case are
  non-deterministic.
- Customize the search with `RazorViewEngineOptions.ViewLocationFormats` (`{0}` is the view name, `{1}` the controller,
  `{2}` the area).

## Strongly typed views

`@model` declares the type of `Model` (the `T` in `RazorPage<T>`). Without it `Model` is `dynamic`.

```razor
@model ProductViewModel

<h1>@Model.Name</h1>
<p>@Model.Price.ToString("C")</p>
```

- Pass a **view model** shaped for the view, not a persistence entity. This prevents overposting and keeps the view free of
  navigation logic.
- `@model` and `@inherits` can combine; `@inherits` and `@model` can also come from `_ViewImports.cshtml`.
- Use `@inject` for services needed only in a view (localizers, feature flags). Keep data access in the controller.
- One `@model` per view. For a list use `@model IReadOnlyList<ProductViewModel>`.

## ViewData, ViewBag and TempData

| Mechanism | Scope | Type | Use |
|---|---|---|---|
| Model (`@model`) | One view render | Strong | Primary data. Prefer it |
| `ViewData` | Current request, controller to view, view to layout | `ViewDataDictionary` of `object?`; cast on read | Title, small side values for the layout |
| `ViewBag` | Same storage as `ViewData` | `dynamic` wrapper | Same; no compile-time checking |
| `[ViewData]` attribute on a property | Same as `ViewData` | Property type | Controller or `PageModel` property exposed to the view |
| `TempData` | Next request (survives a redirect) | Simple values (strings, numbers) | Flash messages |

```csharp
ViewData["Title"] = "Products";
ViewBag.Title = "Products";           // identical entry
TempData["Status"] = "Saved.";
```

```razor
@{
    ViewData["Title"] = "Products";
}

@if (TempData["Status"] is string status)
{
    <div class="alert alert-success" role="alert">@status</div>
}
```

- `ViewData["x"]` returns `object?`; cast or pattern-match. `ViewBag` is `dynamic`, so typos fail at run time.
- `TempData.Keep()` and `TempData.Peek()` read without deleting. TempData is for redirect-after-post only.
- Avoid `ViewBag` for domain data; use the model.

## HTML helpers

HTML helpers are methods on `IHtmlHelper` (`Html`). Prefer tag helpers for forms and links (see
[tag-helpers.md](tag-helpers.md)); helpers remain useful in code and where no tag helper exists.

| Helper | Purpose | Tag helper equivalent |
|---|---|---|
| `Html.BeginForm(...)` (`@using`) | Opens and closes a `<form>` | `<form asp-action>` |
| `Html.AntiForgeryToken()` | Antiforgery hidden field | Form tag helper adds it |
| `Html.LabelFor(m => m.X)` | Label | `<label asp-for>` |
| `Html.TextBoxFor`, `Html.PasswordFor`, `Html.HiddenFor`, `Html.CheckBoxFor`, `Html.TextAreaFor` | Inputs | `<input asp-for>`, `<textarea asp-for>` |
| `Html.DropDownListFor`, `Html.ListBoxFor` | Selects | `<select asp-for asp-items>` |
| `Html.ValidationMessageFor`, `Html.ValidationSummary` | Validation output | `asp-validation-for`, `asp-validation-summary` |
| `Html.ActionLink(...)` | Link to an action | `<a asp-action>` |
| `Html.DisplayFor`, `Html.DisplayNameFor`, `Html.DisplayForModel` | Read-only rendering | none |
| `Html.EditorFor`, `Html.EditorForModel` | Template-based editor | none |
| `Html.PartialAsync`, `Html.RenderPartialAsync` | Partial views | `<partial>` |
| `Html.Raw(...)` | Unencoded output | none; trusted content only |
| `Html.Encode`, `Html.IdFor`, `Html.NameFor` | Encoding and name/id generation | none |

```razor
@using (Html.BeginForm("Edit", "Products", FormMethod.Post))
{
    @Html.AntiForgeryToken()
    <div>@Html.LabelFor(m => m.Name) @Html.TextBoxFor(m => m.Name)</div>
    <div>@Html.ValidationMessageFor(m => m.Name)</div>
    <button type="submit">Save</button>
}
```

An anonymous object supplies HTML attributes: `new { @class = "form-control" }` (the `@` makes `class` a property name).
`Url.Action(...)` and `Url.Page(...)` generate URLs in code.

## Display and editor templates

Templates render a type consistently across the app.

- `Views/Shared/DisplayTemplates/{TypeName}.cshtml`: used by `Html.DisplayFor` and `DisplayForModel`.
- `Views/Shared/EditorTemplates/{TypeName}.cshtml`: used by `Html.EditorFor` and `EditorForModel`.
- A controller's `Views/{Controller}/DisplayTemplates` or `EditorTemplates` folder overrides the shared one.
- The template is chosen by `[UIHint("Name")]`, then by the data type (`[DataType(DataType.Date)]`), then by the CLR type
  name (`DateTime`, `String`, or your type).

```csharp
public class ProductInput
{
    [DataType(DataType.Date)]
    public DateTime Released { get; set; }

    [UIHint("Money")]
    public decimal Price { get; set; }
}
```

```razor
@* Views/Shared/EditorTemplates/Money.cshtml *@
@model decimal

<div class="input-group">
    <span class="input-group-text">$</span>
    @Html.TextBox("", Model, new { @class = "form-control" })
</div>
```

```razor
@Html.EditorFor(m => m.Price)
```

## View localization

```csharp
builder.Services.AddLocalization(options => options.ResourcesPath = "Resources");
builder.Services.AddControllersWithViews()
    .AddViewLocalization()
    .AddDataAnnotationsLocalization();

app.UseRequestLocalization(new RequestLocalizationOptions()
    .SetDefaultCulture("en")
    .AddSupportedCultures("en", "fr")
    .AddSupportedUICultures("en", "fr"));
```

```razor
@using Microsoft.AspNetCore.Mvc.Localization
@inject IViewLocalizer Localizer
@inject IHtmlLocalizer<SharedResource> SharedLocalizer

<h1>@Localizer["Welcome"]</h1>
<p>@Localizer["Hello {0}", Model.Name]</p>
<p>@SharedLocalizer["Terms"]</p>
```

| Type | Behavior |
|---|---|
| `IViewLocalizer` | Resources keyed to the view path (`Resources/Views.Products.Details.fr.resx` or `Resources/Views/Products/Details.fr.resx`) |
| `IHtmlLocalizer<T>` | Resource strings may contain HTML; format **arguments** are HTML-encoded, the resource text is not (`IViewLocalizer` behaves the same) |
| `IStringLocalizer<T>` | Plain strings; Razor encodes the output |

- Put HTML in a resource only for trusted strings; never put user input in a resource.
- `UseRequestLocalization` must run before the middleware that renders views.
- Add `AddDataAnnotationsLocalization()` to localize validation attribute messages.

## Static assets for views and pages

`.NET 9+`: `MapStaticAssets()` plus `.WithStaticAssets()` on the endpoint builder (`MapControllerRoute`, `MapRazorPages`).

- It replaces `UseStaticFiles` in most apps and serves assets known at **build and publish time**: build-time compression
  (gzip in development, gzip and Brotli on publish) and content-based ETags (a SHA-256 hash of the content).
- `.WithStaticAssets()` lets tag helpers (`asp-append-version`, `<link>`, `<script>`, `<img>`) emit fingerprinted URLs such as
  `/css/site.<hash>.css`.
- Assets from disk, embedded resources or other locations still need `UseStaticFiles`. `MapStaticAssets` serves no default
  documents; use `UseDefaultFiles` plus `UseStaticFiles` for those.
- Do not rely on `MapStaticAssets().RequireAuthorization()` to protect files in `wwwroot`; keep authorized files out of it.
- Before `.NET 9`: `app.UseStaticFiles()` with `asp-append-version="true"`.

## Performance

- Views compile at build and publish time (Razor SDK); runtime compilation is obsolete in `.NET 10` and off by default.
- Cache rendered HTML on the server with `[OutputCache]` on the action or controller; response caching is rarely useful
  for UI apps. See [filters-security-conventions.md](filters-security-conventions.md#output-caching-on-pages).
- Wrap expensive fragments in `<cache>` or `<distributed-cache>` ([tag-helpers.md](tag-helpers.md)).
- `Html.RenderPartialAsync` streams to the response and can be faster than `Html.PartialAsync` in some pages; benchmark.
  Avoid the synchronous `Html.Partial` (deadlock risk).

## Pitfalls

- A view returning data from the persistence layer as `@model`: use view models.
- Case mismatch in view names works on Windows and fails on Linux.
- `ViewBag`/`ViewData` misspellings fail only at run time or render empty.
- `TempData` read twice: the first read removes the value unless `Peek` or `Keep` is used.
- `Html.Raw` on user-supplied text.
- Forgetting `[ValidateAntiForgeryToken]` (or a global filter) on POST actions of a controller.
- Mixing `View()` after a successful POST: refresh re-submits; redirect instead.

## Sources

- [Razor syntax reference for ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/razor?view=aspnetcore-10.0)
- [Views in ASP.NET Core MVC](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/overview?view=aspnetcore-10.0)
- [Tag Helpers in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/intro?view=aspnetcore-10.0)
- [View components in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-components?view=aspnetcore-10.0)
- [Globalization and localization in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/localization/make-content-localizable?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 9 (static asset delivery)](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0?view=aspnetcore-9.0)
- [Serve static files in ASP.NET Core apps](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/static-files?view=aspnetcore-10.0)
- [Razor file compilation in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-compilation?view=aspnetcore-10.0)
- [Partial views in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/partial?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
