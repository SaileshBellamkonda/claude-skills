# Localization and Globalization for Razor and Blazor

Localizers, resource files, request culture, culture selection UI, and culture behavior per hosting model (Razor Pages,
MVC, Blazor Server, Blazor WebAssembly).
Applies to: ASP.NET Core 8–10; tags mark .NET 10 specifics

## Contents

- [Support matrix](#support-matrix)
- [Services and middleware](#services-and-middleware)
- [Localizers in code and markup](#localizers-in-code-and-markup)
- [Resource files: naming and placement](#resource-files-naming-and-placement)
- [Request culture providers](#request-culture-providers)
- [Culture selection UI: Razor Pages and MVC](#culture-selection-ui-razor-pages-and-mvc)
- [Culture selection UI: Blazor Web App and Blazor Server](#culture-selection-ui-blazor-web-app-and-blazor-server)
- [Blazor WebAssembly culture](#blazor-webassembly-culture)
- [Culture-sensitive binding and formatting](#culture-sensitive-binding-and-formatting)
- [Time zones](#time-zones)
- [Data annotations localization](#data-annotations-localization)
- [Pluralization limits](#pluralization-limits)
- [Right-to-left layouts and the lang attribute](#right-to-left-layouts-and-the-lang-attribute)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Support matrix

| API | Razor Pages / MVC | Blazor (Server, WebAssembly, Web App) |
|---|---|---|
| `IStringLocalizer`, `IStringLocalizer<T>` | yes | yes |
| `IHtmlLocalizer<T>` | yes | **no** (MVC feature) |
| `IViewLocalizer` (`@inject` in `.cshtml`) | yes | **no** |
| `AddViewLocalization` (suffix `Index.fr.cshtml` views) | yes | no |
| `AddDataAnnotationsLocalization` | yes | no; use `ErrorMessageResourceType` / `DisplayAttribute.ResourceType` (.NET 10) |
| `RequestLocalizationMiddleware` | yes | yes (server-side hosts) |
| Cookie / query string / `Accept-Language` providers | yes | yes on the server; WebAssembly sets culture in code |

- Package `Microsoft.Extensions.Localization` supplies `AddLocalization` and `IStringLocalizer`; Blazor WebAssembly and
  class libraries add it explicitly.
- Two culture values exist: `CultureInfo.CurrentCulture` drives number, date, currency formatting, sorting and casing;
  `CultureInfo.CurrentUICulture` drives which `.resx` satellite resources load. Supported lists are separate:
  `SupportedCultures` and `SupportedUICultures`.
- Always give users a way to choose the culture; `Accept-Language` is a default, not a preference.

## Services and middleware

Razor Pages and MVC:

```csharp
builder.Services.AddLocalization(options => options.ResourcesPath = "Resources");

builder.Services.AddRazorPages()
    .AddViewLocalization(LanguageViewLocationExpanderFormat.Suffix)
    .AddDataAnnotationsLocalization();

builder.Services.Configure<RequestLocalizationOptions>(options =>
{
    string[] supported = ["en-US", "fr-FR", "ar-SA"];

    options.SetDefaultCulture(supported[0])
        .AddSupportedCultures(supported)
        .AddSupportedUICultures(supported);
});

WebApplication app = builder.Build();

app.UseStaticFiles();
app.UseRouting();
app.UseRequestLocalization();   // before middleware and endpoints that read the culture
app.MapRazorPages();
```

Blazor Web App (or Blazor Server):

```csharp
builder.Services.AddLocalization();

string[] supportedCultures = ["en-US", "es-CR"];
RequestLocalizationOptions localizationOptions = new RequestLocalizationOptions()
    .SetDefaultCulture(supportedCultures[0])
    .AddSupportedCultures(supportedCultures)
    .AddSupportedUICultures(supportedCultures);

app.UseRequestLocalization(localizationOptions);   // immediately before MapRazorComponents
app.MapRazorComponents<App>().AddInteractiveServerRenderMode();
```

| Rule | Detail |
|---|---|
| Order | register `UseRequestLocalization` before any middleware that may read the culture; Blazor guidance: right before `MapRazorComponents` |
| With the route-data provider | call it **after** `UseRouting` so route values exist |
| Formatting vs UI cultures | a broad `SupportedCultures` (all specific cultures) with a narrow `SupportedUICultures` (languages you translated) formats correctly for everyone and translates only what exists |
| Extras | `ApplyCurrentCultureToResponseHeaders = true` sends `Content-Language`; `CultureInfoUseUserOverride = false` ignores the user's format overrides (default `true`) |

## Localizers in code and markup

```csharp
public class IndexModel : PageModel
{
    private readonly IStringLocalizer<IndexModel> _localizer;

    public IndexModel(IStringLocalizer<IndexModel> localizer)
    {
        _localizer = localizer;
    }

    public string Greeting { get; private set; } = string.Empty;

    public void OnGet()
    {
        Greeting = _localizer["Hello, {0}!", User.Identity?.Name ?? "guest"];
    }
}
```

```cshtml
@using Microsoft.AspNetCore.Mvc.Localization
@inject IViewLocalizer Localizer
@inject IHtmlLocalizer<SharedResource> SharedLocalizer

@{
    ViewData["Title"] = Localizer["Orders"];
}

<h1>@ViewData["Title"]</h1>
<p>@Localizer["Showing <b>{0}</b> orders", Model.Count]</p>
<footer>@SharedLocalizer["All rights reserved"]</footer>
```

Blazor component: `@inject IStringLocalizer<Orders> Loc`, then `@Loc["Orders"]` or `@Loc["Showing {0} orders", _orders.Count]`.

| Type | Behavior |
|---|---|
| `IStringLocalizer<T>` | looks up `T`'s resource; the indexer returns the **key itself** when no entry exists, so literal default-language strings can stay in code and the `.resx` for the default language is optional |
| `IHtmlLocalizer<T>` | HTML-encodes the **arguments** but not the resource string; resources are trusted, arguments are not |
| `IViewLocalizer` | an `IHtmlLocalizer` bound to the view path; no shared-file option, so inject `IHtmlLocalizer<SharedResource>` for shared text |
| `IStringLocalizerFactory.Create(type)` / `Create(baseName, location)` | lowest level; used for shared marker classes |
| `LocalizedString.ResourceNotFound` | `true` when a key had no translation; log or test on it |

- Localize text, not markup: `IHtmlLocalizer` and `IViewLocalizer` render the resource string as raw HTML, so a
  translator can inject markup; keep HTML out of resource values.
- A shared marker class (`public class SharedResource { }`, no members) groups common strings. In Blazor do not combine
  `ResourcesPath` with `IStringLocalizerFactory.Create`; do not use an autogenerated `.Designer.cs` for it
  (namespace collision).
- Avoid string concatenation of translated fragments; use one key with `{0}` placeholders so word order can change.

## Resource files: naming and placement

Resource names are the full type name minus the assembly name, plus the culture, plus `.resx`.

| Type | Dot naming | Path naming (with `ResourcesPath = "Resources"`) |
|---|---|---|
| `MyApp.Pages.IndexModel` (assembly `MyApp`) | `Resources/Pages.IndexModel.fr.resx` | `Resources/Pages/IndexModel.fr.resx` |
| `MyApp.Controllers.HomeController` | `Resources/Controllers.HomeController.fr.resx` | `Resources/Controllers/HomeController.fr.resx` |
| View `Views/Home/About.cshtml` (`IViewLocalizer`) | `Resources/Views.Home.About.fr.resx` | `Resources/Views/Home/About.fr.resx` |
| Razor Page `Pages/Index.cshtml` (`IViewLocalizer`) | `Resources/Pages.Index.fr.resx` | `Resources/Pages/Index.fr.resx` |
| Shared marker `MyApp.SharedResource` | `Resources/SharedResource.fr.resx` | same |
| Blazor component `MyApp.Components.Pages.Orders`, no `ResourcesPath` | `Components/Pages/Orders.fr.resx` next to the component | |

- Without `ResourcesPath` the `.resx` sits next to the class (or view); with it, under that folder.
- Culture fallback: `fr-CA`, then `fr`, then the default resource (`Welcome.resx`) or the key. To get the key back for
  missing translations, ship no default `.resx`.
- Add the culture to the file name (`Welcome.fr.resx`); a neutral `.resx` in Visual Studio generates a designer class
  that you usually do not want in ASP.NET Core.
- If the assembly name differs from the root namespace (project name not a valid identifier), add
  `[assembly: RootNamespace("My.Root")]` and `[assembly: ResourceLocation("Resources")]` (namespace
  `Microsoft.Extensions.Localization`), or lookups silently fail.
- `.resx` files compile to satellite assemblies at build time; renaming a type without renaming its files breaks lookup.

## Request culture providers

`UseRequestLocalization` runs providers in order; the first that yields a supported culture wins, else
`DefaultRequestCulture`.

| Order | Provider | Source |
|---|---|---|
| 1 | `QueryStringRequestCultureProvider` | `?culture=es-MX&ui-culture=es-MX`; a single value sets both |
| 2 | `CookieRequestCultureProvider` | cookie `.AspNetCore.Culture` (`DefaultCookieName`) written with `MakeCookieValue`; value format `c=en-UK` + `\|` + `uic=en-US` (culture, then UI culture) |
| 3 | `AcceptLanguageHeaderRequestCultureProvider` | browser `Accept-Language` |
| optional | `RouteDataRequestCultureProvider` | `{culture}` route value; insert at index 0 and place the middleware after `UseRouting` |
| optional | `CustomRequestCultureProvider` via `AddInitialRequestCultureProvider` | e.g. read the user's stored preference from a database; runs first |

- Culture in the URL path or query string does not survive Blazor's WebSocket connection; use a **cookie** for
  Interactive Server so the circuit picks up the culture.
- Razor Pages route prefix: `options.Conventions.AddPageRoute("/Index", "{culture}/Index")` (relative `@page "{culture?}"`
  appends instead of prefixing).
- Model binding of route values and query strings uses the invariant culture; form values use the current culture.

## Culture selection UI: Razor Pages and MVC

A form posts the choice to a handler that writes the culture cookie and redirects back to a **local** URL.

```csharp
// Pages/Culture.cshtml.cs   (Pages/Culture.cshtml contains only: @page and @model CultureModel)
public class CultureModel : PageModel
{
    public IActionResult OnPost(string culture, string returnUrl)
    {
        Response.Cookies.Append(
            CookieRequestCultureProvider.DefaultCookieName,
            CookieRequestCultureProvider.MakeCookieValue(new RequestCulture(culture)),
            new CookieOptions { Expires = DateTimeOffset.UtcNow.AddYears(1), IsEssential = true });

        return LocalRedirect(returnUrl);   // LocalRedirect rejects off-site URLs (open redirect)
    }
}
```

```cshtml
@using Microsoft.AspNetCore.Builder
@using Microsoft.AspNetCore.Localization
@using Microsoft.Extensions.Options
@inject IOptions<RequestLocalizationOptions> LocOptions

@{
    IRequestCultureFeature? feature = Context.Features.Get<IRequestCultureFeature>();
    string returnUrl = $"{Context.Request.Path}{Context.Request.QueryString}";
}

<form method="post" asp-page="/Culture" asp-route-returnUrl="@returnUrl">
    <label for="culture">Language</label>
    <select id="culture" name="culture" asp-for="@feature!.RequestCulture.UICulture.Name"
            asp-items="@LocOptions.Value.SupportedUICultures!.Select(c => new SelectListItem(c.NativeName, c.Name))">
    </select>
    <button type="submit">Apply</button>
</form>
```

- MVC: the same cookie code in a controller action marked `[HttpPost]` (the Learn sample names it `SetLanguage`) with
  `[ValidateAntiForgeryToken]` or a global auto-validation filter.
- Do not auto-submit on `onchange` without a visible button alternative: it is an unexpected context change
  ([accessibility.md](accessibility.md), WCAG 3.2.2).
- Show each language in its own language (`NativeName`) and set `lang` on those options.

## Culture selection UI: Blazor Web App and Blazor Server

Cookie plus redirect: a component navigates (full load) to an endpoint that writes the cookie and redirects back.

```csharp
// Program.cs, after app.UseRequestLocalization(...)
app.MapGet("/Culture/Set", (string? culture, string redirectUri, HttpContext context) =>
{
    if (!string.IsNullOrWhiteSpace(culture))
    {
        context.Response.Cookies.Append(
            CookieRequestCultureProvider.DefaultCookieName,
            CookieRequestCultureProvider.MakeCookieValue(new RequestCulture(culture, culture)));
    }

    return Results.LocalRedirect(redirectUri);   // never Results.Redirect with user input
});
```

```razor
@using System.Globalization
@inject NavigationManager Navigation

<label for="culture">Language</label>
<select id="culture" @bind="_selected" @bind:after="ApplyAsync">
    @foreach (CultureInfo culture in _supported)
    {
        <option value="@culture.Name">@culture.NativeName</option>
    }
</select>

@code {
    private readonly CultureInfo[] _supported = [new("en-US"), new("es-CR")];
    private string _selected = CultureInfo.CurrentCulture.Name;

    private Task ApplyAsync()
    {
        string uri = new Uri(Navigation.Uri).GetComponents(UriComponents.PathAndQuery, UriFormat.Unescaped);
        Navigation.NavigateTo(
            $"Culture/Set?culture={Uri.EscapeDataString(_selected)}&redirectUri={Uri.EscapeDataString(uri)}",
            forceLoad: true);
        return Task.CompletedTask;
    }
}
```

| Hosting | Persist the choice in | Applied by |
|---|---|---|
| Static SSR, Interactive Server | cookie | `UseRequestLocalization` on every request and on circuit start |
| Interactive WebAssembly / Auto client side | browser `localStorage` (or a cookie read by JS) | `Program.cs` of the client project before `RunAsync` |
| Mixed Web App (SSR + CSR) | cookie for SSR, `localStorage` for CSR; keep both in sync | both paths; see the Learn section "Dynamically set the culture in a Blazor Web App by user preference" |

- The Learn sample also appends the cookie from the `App` component (`HttpContext` cascading parameter) so the culture
  negotiated from `Accept-Language` is stored on first visit; prefer your own endpoint when you control the choice.
- The circuit takes its culture from the cookie of the request that creates it, so a change needs a full page load
  (`forceLoad: true`), not an in-circuit navigation.
- With per-page interactivity put `@rendermode InteractiveServer` on the selector component.
- For WebAssembly components set the client culture explicitly (next section).

## Blazor WebAssembly culture

Standalone WebAssembly or the `.Client` project of a Blazor Web App:

```xml
<PropertyGroup>
  <BlazorWebAssemblyLoadAllGlobalizationData>true</BlazorWebAssemblyLoadAllGlobalizationData>
</PropertyGroup>
```

```csharp
// Client Program.cs
builder.Services.AddLocalization();

WebAssemblyHost host = builder.Build();

const string defaultCulture = "en-US";
IJSRuntime js = host.Services.GetRequiredService<IJSRuntime>();
string? stored = await js.InvokeAsync<string?>("blazorCulture.get");
CultureInfo culture = CultureInfo.GetCultureInfo(stored ?? defaultCulture);

CultureInfo.DefaultThreadCurrentCulture = culture;
CultureInfo.DefaultThreadCurrentUICulture = culture;   // set both to the same culture

await host.RunAsync();
```

| Topic | Detail |
|---|---|
| Globalization data | by default a subset covering the app's culture loads; `BlazorWebAssemblyLoadAllGlobalizationData=true` loads all (larger download) |
| ICU file | `BlazorIcuDataFileName` selects one: `icudt.dat` (all), `icudt_EFIGS.dat` (`en-*`, `fr-FR`, `es-ES`, `it-IT`, `de-DE`), `icudt_CJK.dat` (`en-*`, `ja`, `ko`, `zh-*`), `icudt_no_CJK.dat` (all but `ja`, `ko`, `zh-*`); unset means chosen from the app culture |
| Invariant globalization | `<InvariantGlobalization>true</InvariantGlobalization>` drops ICU data (smaller, faster start) but formats like the invariant culture, and by default (`PredefinedCulturesOnly` true) the app cannot create other cultures: do not combine with a culture picker |
| Static culture | `Blazor.start({ applicationCulture: 'en-US' })` after `autostart="false"` (Web App: inside `webAssembly: { ... }`), or set both `DefaultThreadCurrent*` properties in `Program.cs` |
| Culture properties | set `DefaultThreadCurrentCulture` and `DefaultThreadCurrentUICulture` to the **same** culture |
| Selector | the client selector writes `localStorage` through a JS function, then `Navigation.NavigateTo(Navigation.Uri, forceLoad: true)` |

- Size trade-offs (ICU data and satellite assemblies grow the download; load only the cultures you ship):
  [components/webassembly-aot-trimming.md](components/webassembly-aot-trimming.md); JS helpers:
  [components/js-interop.md](components/js-interop.md).

## Culture-sensitive binding and formatting

- `@bind` formats and parses with the current culture; `@bind:culture="culture"` supplies a specific `CultureInfo`.
- `<input type="date">` and `type="number"` always use `CultureInfo.InvariantCulture` for the value (the browser shows
  its own format); do not add `@bind:culture` to them.
- `datetime-local`, `month` and `week` inputs are not supported by Blazor `@bind` (browser-support reasons).
- Route constraints (`{id:int}`, `{when:datetime}`) always parse with the invariant culture: URLs are non-localizable.
- jQuery validation in Razor Pages needs extra setup for decimal commas and non-US dates
  ([pages-and-views/model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md));
  binding details: [components/forms-binding-validation.md](components/forms-binding-validation.md).

## Time zones

Culture decides how a time is written; the time zone decides which time it is. By default show the user's zone: a saved preference,
otherwise the browser's.

- Store and transmit instants as UTC (`DateTimeOffset`); convert only for display.
- On the server (static SSR, Interactive Server, prerendering) `TimeZoneInfo.Local` is the **server's** zone. In
  WebAssembly it is the browser's zone, unless the app sets `InvariantTimezone` (then it is UTC).
- Read the browser's IANA zone once with JS interop (`Intl.DateTimeFormat().resolvedOptions().timeZone`) from
  `OnAfterRenderAsync(firstRender)`, and share it through a small provider component around the layout (a cascading
  value). `TimeZoneInfo.FindSystemTimeZoneById` accepts IANA ids on every platform (`.NET 6+`).
- Until the zone is known (prerender, static SSR) render UTC with the zone named, or render the instant in a
  `<time datetime="...">` element and let a script format it; never present server-local time as the user's.

```js
// BrowserTimeZone.razor.js
export function timeZone() { return Intl.DateTimeFormat().resolvedOptions().timeZone; }
```

```razor
@* BrowserTimeZone.razor, placed around @Body in the layout *@
@implements IAsyncDisposable
@inject IJSRuntime JS

<CascadingValue Value="_zone">@ChildContent</CascadingValue>

@code {
    private TimeZoneInfo _zone = TimeZoneInfo.Utc;
    private IJSObjectReference? _module;

    [Parameter] public RenderFragment? ChildContent { get; set; }

    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender)
        {
            _module = await JS.InvokeAsync<IJSObjectReference>("import", "./Layout/BrowserTimeZone.razor.js");
            string id = await _module.InvokeAsync<string>("timeZone");
            if (TimeZoneInfo.TryFindSystemTimeZoneById(id, out TimeZoneInfo? zone))
            {
                _zone = zone;
                StateHasChanged();
            }
        }
    }

    public async ValueTask DisposeAsync()
    {
        if (_module is not null)
        {
            await _module.DisposeAsync();
        }
    }
}
```

- The provider only re-renders after the first interactive render; it needs an interactive render mode.

## Data annotations localization

| Host | How |
|---|---|
| Razor Pages / MVC | `AddDataAnnotationsLocalization()`; `[Required(ErrorMessage = "The Email field is required.")]` uses the message text as the key in `Resources/ViewModels.Account.RegisterViewModel.fr.resx` (or the path form); `[Display(Name = "Email")]` is localized the same way |
| Shared messages | `options.DataAnnotationLocalizerProvider = (type, factory) => factory.Create(typeof(SharedResource));` |
| Blazor (.NET 8–10) | static resource path: `[Required(ErrorMessageResourceType = typeof(Resources.Validation), ErrorMessageResourceName = "Required")]` and `[Display(ResourceType = typeof(Resources.Labels), Name = "Email")]`; the `.resx` files need a public generated class (Visual Studio "Public" access modifier) |

## Pluralization limits

- `IStringLocalizer` has no plural rules: it only does `string.Format` with positional arguments. Languages with more
  than two plural forms (Arabic, Polish, Russian) cannot be expressed with one key.
- Pattern: one key per form plus a selector you own, for example `Items_One` / `Items_Other`, chosen with the
  language's CLDR rule; for rich cases use an ICU MessageFormat or SmartFormat style library (third party, not covered by
  Learn).
- Avoid "{0} item(s)"; it is wrong in many languages and is read poorly by screen readers.

## Right-to-left layouts and the lang attribute

```razor
@using System.Globalization
<html lang="@CultureInfo.CurrentUICulture.Name"
      dir="@(CultureInfo.CurrentUICulture.TextInfo.IsRightToLeft ? "rtl" : "ltr")">
```

- The Blazor globalization article does not set `<html lang>`; do it in `App.razor` (or `_Layout.cshtml`) as above.
  On Blazor WebAssembly set `document.documentElement.lang` and `dir` through JS interop after the culture is chosen.
- Use CSS logical properties (`margin-inline-start`, `padding-inline`, `inset-inline-end`, `text-align: start`) and
  `float`-free flex layouts so one stylesheet serves both directions; mirror directional icons (arrows, chevrons) with
  `[dir="rtl"] .icon-directional { transform: scaleX(-1); }`.
- Numbers, Latin brand names and code stay left-to-right inside RTL text: wrap with `<bdi>` or `dir="ltr"`.
- Test an RTL culture (`ar`, `he`) in the visual pass; component libraries have their own RTL switch.

## Pitfalls

| Pitfall | Fix |
|---|---|
| `IViewLocalizer` / `IHtmlLocalizer` in a `.razor` file | use `IStringLocalizer<T>` |
| Culture only in URL or query string with Interactive Server | cookie provider |
| `UseRequestLocalization` after `MapRazorPages` / `MapRazorComponents` | register before endpoints |
| Only `Accept-Language`, no selector | provide the choice and persist it |
| Culture set only through `DefaultThreadCurrentCulture` in WebAssembly | set both culture properties to the same culture |
| `InvariantGlobalization=true` plus a language picker | keep ICU data (`BlazorWebAssemblyLoadAllGlobalizationData`) |
| Concatenating translated fragments or HTML in `.resx` values | one key with placeholders, text only |
| `TimeZoneInfo.Local` or `DateTime.Now` used for display on the server | browser zone from a provider component; UTC until known |

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/fundamentals/localization/make-content-localizable?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/fundamentals/localization/provide-resources?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/fundamentals/localization/select-language-culture?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/globalization-localization?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/dotnet/core/runtime-config/globalization
- https://learn.microsoft.com/en-us/dotnet/api/system.timezoneinfo.findsystemtimezonebyid
- https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/DateTimeFormat/resolvedOptions

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
