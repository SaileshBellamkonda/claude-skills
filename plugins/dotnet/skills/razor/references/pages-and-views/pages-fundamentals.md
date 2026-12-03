# Razor Pages fundamentals

`@page`, route templates, `PageModel`, handler methods and return types, conventions, areas, `_ViewStart` and
`_ViewImports` placement, Razor Pages vs MVC, runtime compilation.

Applies to: ASP.NET Core 2.0 - 10 (`MapStaticAssets` / `WithStaticAssets` `.NET 9+`)

## Contents

- [Startup](#startup)
- [A page and its model](#a-page-and-its-model)
- [Route templates](#route-templates)
- [Handler methods](#handler-methods)
- [Handler return types](#handler-return-types)
- [Conventions and options](#conventions-and-options)
- [Areas](#areas)
- [`_ViewStart` and `_ViewImports` placement](#_viewstart-and-_viewimports-placement)
- [Razor Pages vs MVC](#razor-pages-vs-mvc)
- [Razor runtime compilation](#razor-runtime-compilation)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Startup

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);

builder.Services.AddRazorPages();

WebApplication app = builder.Build();

if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/Error");
    app.UseHsts();
}

app.UseHttpsRedirection();
app.UseRouting();
app.UseAuthorization();

app.MapStaticAssets();                 // .NET 9+, replaces UseStaticFiles in most apps
app.MapRazorPages().WithStaticAssets(); // .NET 9+, lets tag helpers emit fingerprinted URLs

app.Run();
```

- Before `.NET 9`: `app.UseStaticFiles();` and `app.MapRazorPages();`.
- `MapStaticAssets` serves assets known at build and publish time. Files from disk or embedded resources still need
  `UseStaticFiles`.
- Razor Pages and MVC can coexist: `AddRazorPages()` plus `AddControllersWithViews()`, `MapRazorPages()` plus
  `MapControllerRoute(...)`.

## A page and its model

A page is a `.cshtml` file with `@page`; the `PageModel` (code-behind) sits beside it as `<Name>.cshtml.cs`.

```razor
@page
@model EditModel

<h1>Edit @Model.Customer?.Name</h1>
<p>@Model.Message</p>
```

```csharp
public class EditModel : PageModel
{
    private readonly CustomerDbContext _context;

    public EditModel(CustomerDbContext context)
    {
        _context = context;
    }

    [BindProperty]
    public Customer? Customer { get; set; }

    [TempData]
    public string? Message { get; set; }

    public async Task<IActionResult> OnGetAsync(int? id, CancellationToken cancellationToken)
    {
        if (id is null)
        {
            return NotFound();
        }

        Customer = await _context.Customer.FirstOrDefaultAsync(c => c.Id == id, cancellationToken);

        return Customer is null ? NotFound() : Page();
    }

    public async Task<IActionResult> OnPostAsync(CancellationToken cancellationToken)
    {
        if (!ModelState.IsValid)
        {
            return Page();
        }

        _context.Attach(Customer!).State = EntityState.Modified;
        await _context.SaveChangesAsync(cancellationToken);
        Message = $"Customer {Customer!.Name} saved";

        return RedirectToPage("./Index");
    }
}
```

- Root folder is `/Pages`; the file path maps to the URL (`/Pages/Customers/Create.cshtml` is `/Customers/Create`;
  `Index` is the default document).
- The model class is `<PageName>Model` in the same namespace by convention. Inject services through the constructor.
- `[TempData]` survives the next request, so it fits redirect-after-post messages.
- Keep the model thin: validation attributes on a bound type, data access in services.

## Route templates

`@page` takes an optional template. It must be the first Razor directive on the page.

| Directive | Result |
|---|---|
| `@page` | Route from the file path |
| `@page "{id:int}"` | Required `int`; a non-`int` value returns 404 |
| `@page "{id:int?}"` | Optional |
| `@page "{slug}"`, `@page "{*path}"` | Required segment; catch-all |
| `@page "item"` | Appends a segment to the default route |
| `@page "{handler?}"` | Handler name in the path (`/Customers/Create/JoinList`) instead of `?handler=` |
| `@page "/Some/Other/Path"` | Overrides the default route (absolute) |
| `@page "~/Some/Other/Path"` | Same, root-relative |

Common constraints: `int`, `long`, `guid`, `bool`, `datetime`, `alpha`, `min(1)`, `range(1,100)`, `minlength(3)`, `regex(...)`.
Read route values as handler parameters (`OnGet(int id)`) or bind them with `[BindProperty(SupportsGet = true)]`.

A convention can add routes in code instead of the file: `options.Conventions.AddPageRoute("/Contact", "TheContactPage/{text?}")`.
Generated links to the page use the route you specify.

## Handler methods

A handler is `On{Verb}` or `On{Verb}{Handler}` with an optional `Async` suffix. The framework picks it from the HTTP
method and the optional `handler` value.

| Method | Verb | Notes |
|---|---|---|
| `OnGet` / `OnGetAsync` | GET | Runs when the page loads |
| `OnPost` / `OnPostAsync` | POST | Form submit |
| `OnPut`, `OnDelete`, `OnPatch` | PUT, DELETE, PATCH | `Async` variants allowed |
| `OnHead` | HEAD | Without one, HEAD falls back to `OnGet` |
| `OnPostDeleteAsync` | POST with `handler=Delete` | Named handler |

Named handlers and the tag helper:

```razor
<form method="post">
    <button type="submit" asp-page-handler="JoinList">Join</button>
    <button type="submit" asp-page-handler="Delete" asp-route-id="@Model.Contact.Id">Delete</button>
</form>
```

```csharp
public IActionResult OnPostJoinList()
{
    return RedirectToPage();
}

public async Task<IActionResult> OnPostDeleteAsync(int id, CancellationToken cancellationToken)
{
    await _service.DeleteAsync(id, cancellationToken);

    return RedirectToPage("./Index");
}
```

- `asp-page-handler` renders `?handler=JoinList`, or `/Create/JoinList` when the page declares `@page "{handler?}"`.
- `asp-route-{name}` adds route or query values; `asp-page` is omitted when linking to the current page.
- Handler parameters bind from route, query and form values. Add `CancellationToken cancellationToken` as the last parameter
  for async handlers.
- A page with several handlers for the same verb is the standard way to host multiple buttons; avoid hidden-field switches.

## Handler return types

| Return | Effect |
|---|---|
| `void` / `Task` | Renders the page |
| `Page()` -> `PageResult` | Renders the page |
| `RedirectToPage("./Index")` | 302 to another page (use after a successful POST) |
| `RedirectToPage("/Orders/Details", new { id })` | Redirect with route values |
| `LocalRedirect(url)` | Redirect, only to local URLs |
| `NotFound()`, `BadRequest()`, `Forbid()`, `Challenge()` | Status results |
| `Partial("_Row", model)` | Partial view result (for AJAX fragments) |
| `new JsonResult(data)`, `File(...)`, `StatusCode(n)` | Other results |
| `IActionResult` / `Task<IActionResult>` | Any of the above; use when branches return different results |

Relative page names: `"./Index"` (current folder), `"../Index"` (parent), `"Index"` (same as `./`), `"/Index"` (from the
Pages root). `Page()` after a failed POST re-renders with `ModelState` errors; `RedirectToPage()` after success follows
post-redirect-get. See [model-binding-forms-validation.md](model-binding-forms-validation.md).

Validate a redirect target from user input with `LocalRedirect` or `Url.IsLocalUrl(url)` (`.NET 10` adds
`RedirectHttpResult.IsLocalUrl(url)` for result helpers) to avoid open redirects.

## Conventions and options

```csharp
builder.Services.AddRazorPages(options =>
{
    options.RootDirectory = "/MyPages";
    options.Conventions.AuthorizeFolder("/Admin");
    options.Conventions.AddPageRoute("/Contact", "TheContactPage/{text?}");
});

// Alternatives for the pages root:
builder.Services.AddRazorPages().WithRazorPagesAtContentRoot();
builder.Services.AddRazorPages().WithRazorPagesRoot("/path/to/razor/pages");
```

| Convention | Effect |
|---|---|
| `AddFolderRouteModelConvention`, `AddPageRouteModelConvention` | Change route templates for a folder or a page |
| `AddPageRoute(page, route)` | Add a route to one page |
| `AddFolderApplicationModelConvention`, `AddPageApplicationModelConvention` | Modify the application model (for example add filters) |
| `ConfigureFilter(...)` | Apply a filter instance, lambda or factory to all pages |
| `AuthorizePage`, `AuthorizeFolder`, `AllowAnonymousToPage`, `AllowAnonymousToFolder` | Authorization; see [filters-security-conventions.md](filters-security-conventions.md) |

Route conventions run in order; several can affect one page, and a custom parameter transformer can rewrite page routes.
Conventions identify pages by their **view engine path**: the pages-root-relative path, no extension, forward slashes only
(`"/Private/PublicPage"`).

## Areas

Areas group pages: `Areas/<Area>/Pages/...`. Link with `asp-area`, or pass `area` when redirecting.

```razor
<a asp-area="Services" asp-page="/Index">Services</a>
```

```csharp
return RedirectToPage("/Index", new { area = "Services" });
```

Area conventions use `AuthorizeAreaPage("Identity", "/Manage/Accounts")` and `AuthorizeAreaFolder("Identity", "/Manage")`;
the page name is the path relative to that area's pages root.

## _ViewStart and _ViewImports placement

- Put `_ViewStart.cshtml` and `_ViewImports.cshtml` **directly in `/Pages`** (or `/Views`), not in `Shared`. They are
  hierarchical: add more in subfolders.
- `_ViewStart` runs before every full page (not layouts or partials) and normally sets `Layout`.
- `_ViewImports` carries shared directives (`@using`, `@namespace`, `@addTagHelper`, `@inject`).
- Layouts and partials live in `Pages/Shared` (Razor Pages) or `Views/Shared` (MVC).

```razor
@* Pages/_ViewStart.cshtml *@
@{
    Layout = "_Layout";
}

@* Pages/_ViewImports.cshtml *@
@namespace RazorPagesContacts.Pages
@using RazorPagesContacts
@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers
```

Details and merge rules: [layouts-partials-view-components.md](layouts-partials-view-components.md).

## Razor Pages vs MVC

| Decision | Razor Pages | MVC (controllers + views) |
|---|---|---|
| Unit of work | A page: one URL, one view, one model | An action: controller method plus view |
| Best for | Page-centric apps, forms, CRUD screens | Many actions per resource, shared action logic, REST plus views |
| Routing | By file path (plus `@page` template) | Conventional or attribute routing |
| Model binding | `[BindProperty]` on the model; handler parameters | Action parameters |
| Layout | `Pages/Shared`, `_ViewStart` | `Views/Shared`, `_ViewStart` |
| Mixed in one app | Yes | Yes |
| Native AOT | Not listed as supported (built on MVC) | MVC is documented as not supported |

Default to Razor Pages for new page-centric UI. Use MVC when the app is already controller-based or one controller serves
HTML and JSON. Razor components (Blazor) are the alternative for rich interactivity; see
[../syntax/versions.md](../syntax/versions.md).

## Razor runtime compilation

- Razor files compile at **build time** by default; publish output uses compiled views.
- `.NET 10`: Razor runtime compilation is **obsolete** (warning `ASPDEPR003`) and not recommended for production. Use .NET
  Hot Reload instead. Enabling runtime compilation disables Hot Reload and does not support global or implicit usings.
- Older apps: reference `Microsoft.AspNetCore.Mvc.Razor.RuntimeCompilation` and call it for **Development only** so the
  published app uses compiled views and starts no file watchers:

```csharp
IMvcBuilder mvcBuilder = builder.Services.AddRazorPages();

if (builder.Environment.IsDevelopment())
{
    mvcBuilder.AddRazorRuntimeCompilation();
}
```

Setting the `ASPNETCORE_HOSTINGSTARTUPASSEMBLIES` environment variable to the package name in a launch profile enables it
without code changes.

## Performance

- The Razor SDK compiles `.cshtml` at build and publish time; keep runtime compilation out of production.
- Make handlers `async` and never block with `Task.Wait` or `.Result`; blocked pool threads reduce throughput.
- `MapStaticAssets` gives build-time gzip and Brotli compression, fingerprinting and content ETags. It loads asset metadata
  eagerly, so with about 1,000 or more assets bundle them or combine it with `UseStaticFiles`.
- For server-side page caching use `[OutputCache]` on the page model class (see
  [filters-security-conventions.md](filters-security-conventions.md#output-caching-on-pages)).

## Pitfalls

- `@page` must come before every other directive, and a `.cshtml` without `@page` is a view, not a page.
- `[BindProperty]` binds only for non-GET verbs unless `SupportsGet = true`; opt in to GET binding only after validating
  input, and never bind a model that has properties a client must not set (overposting). Prefer a dedicated input type.
- The handler name in `asp-page-handler` is the method name without `On{Verb}` and `Async` (`Delete` maps to `OnPostDeleteAsync`).
- A page that renders after a POST with errors must call `Page()`; redirecting loses `ModelState`.
- Relative page names resolve against the current folder; use `/Folder/Page` when the caller moves.
- Razor Pages protect POST with antiforgery automatically; see
  [model-binding-forms-validation.md](model-binding-forms-validation.md).
- View lookups are case-sensitive on case-sensitive file systems; match file and folder case to page names and routes.

## Sources

- [Razor Pages architecture and concepts](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/?view=aspnetcore-10.0)
- [Razor Pages route and app conventions](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/razor-pages-conventions?view=aspnetcore-10.0)
- [Razor Pages authorization conventions](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/security/authorization/conventions?view=aspnetcore-10.0)
- [Layout in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/layout?view=aspnetcore-10.0)
- [Razor file compilation in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/view-compilation?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 9 (static asset delivery)](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0?view=aspnetcore-9.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [Breaking change: Razor runtime compilation is obsolete](https://learn.microsoft.com/en-us/dotnet/core/compatibility/aspnet-core/10/razor-runtime-compilation-obsolete)
- [Serve static files in ASP.NET Core apps](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/static-files?view=aspnetcore-10.0)
- [ASP.NET Core best practices](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/best-practices?view=aspnetcore-10.0)
- [ASP.NET Core support for Native AOT](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/native-aot?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
