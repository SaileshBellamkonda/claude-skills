# Layouts, CSS Isolation and Static Assets

Layouts, CSS isolation, static assets and fingerprinting, head content, sections and component-library assets.
Applies to: .NET 8–10 (Blazor Web App); `.NET 9` and `.NET 10` changes tagged.

## Contents

- [Layouts](#layouts)
- [Layouts and render modes](#layouts-and-render-modes)
- [Sections](#sections)
- [Head content](#head-content)
- [CSS isolation](#css-isolation)
- [Static assets](#static-assets)
- [Fingerprinting, ImportMap and preloading](#fingerprinting-importmap-and-preloading)
- [Favicon and web fonts](#favicon-and-web-fonts)
- [Component library assets](#component-library-assets)
- [Theming contract of a component library](#theming-contract-of-a-component-library)
- [Visual defaults for data-dense UI](#visual-defaults-for-data-dense-ui)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Layouts

A layout inherits `LayoutComponentBase`; `Body` is the `RenderFragment` for the routed page.

```razor
@inherits LayoutComponentBase

<header><NavMenu /></header>
<main>@Body</main>

<div id="blazor-error-ui" data-nosnippet>An unhandled error has occurred. <a href="">Reload</a></div>
```

| Way to apply | Notes |
|---|---|
| `@layout MainLayout` in a page | compiled into a `LayoutAttribute`; applies to routable components (those with `@page`) only |
| `@layout` in a folder `_Imports.razor` | applies to every component in that folder and below |
| `<RouteView RouteData="routeData" DefaultLayout="typeof(Layout.MainLayout)" />` | app-wide default in `Routes.razor` (most general) |
| `<LayoutView Layout="typeof(ErrorLayout)">...</LayoutView>` | arbitrary content in a layout (error UI, `Found` fallbacks) |

- Precedence: `@layout` in the component, then `@layout` from a folder `_Imports.razor`, then `DefaultLayout`.
- Nested layouts: a layout declares `@layout Outer` and `@inherits LayoutComponentBase`; it renders inside the outer
  layout's `@Body`.
- Never put `@layout` in the root `_Imports.razor` (infinite layout loop); the loop also happens if the layout lives
  in the same folder tree as the importing `_Imports.razor`. Keep layouts in their own folder (`Layout/`).
- Add `@using MyApp.Components.Layout` in `_Imports.razor`, or fully qualify the type in `@layout`.
- Layouts support DI and data binding; `MainLayout.razor.css` is its CSS-isolation sibling (Flexbox in the template).
- `<PageTitle>` in a layout sets the default title for all pages that use it.
- Error handling in layouts: [errors-diagnostics.md](errors-diagnostics.md).

## Layouts and render modes

With per-page or per-component render modes (no render mode on `Routes`), layouts render **statically** on the server.
Putting `@rendermode InteractiveServer` on a layout throws `InvalidOperationException: Cannot pass the parameter 'Body' to
component 'MainLayout' with rendermode 'InteractiveServerRenderMode'` (`RenderFragment` cannot be serialized).

Options:

1. Global interactivity: `<Routes @rendermode="InteractiveServer" />` and `<HeadOutlet @rendermode="InteractiveServer" />`
   in `App.razor` (the root `App` cannot be interactive). With WebAssembly or Auto, move `Layout/`, `Pages/` and
   `Routes.razor` into `.Client`.
2. Keep the layout static; put interactive parts in child components with their own `@rendermode`.
3. Interactive wrapper that exposes a section the pages fill:

```razor
@* InteractiveShell.razor *@
@using Microsoft.AspNetCore.Components.Sections
@rendermode InteractiveServer

<div><SectionOutlet SectionName="top-bar" /></div>
@ChildContent

@code
{
    [Parameter]
    public RenderFragment? ChildContent { get; set; }
}
```

Details: [render-modes-and-hosting.md](render-modes-and-hosting.md).

## Sections

`.NET 8+`, namespace `Microsoft.AspNetCore.Components.Sections` (add to `_Imports.razor`). A page injects content into a
layout without extra parameters (a layout cannot receive `RenderFragment` parameters anyway).

```razor
@* MainLayout.razor *@
<header><SectionOutlet SectionName="page-actions" /></header>
@Body
```

```razor
@* any page *@
<SectionContent SectionName="page-actions"><button>Save</button></SectionContent>
```

- Match by `SectionName` (string, kebab-case by convention) or `SectionId` (a static `object`, immune to name
  collisions; prefer it in libraries). One outlet or content uses one of them, not both.
- Two outlets cannot share a name or id. With several `SectionContent`s of one name, the outlet renders the last one
  rendered.
- When the content's `RenderFragment` instance changes, the section is recreated rather than diffed.
- Cascading values flow from where `SectionContent` is declared; an `ErrorBoundary` around `SectionContent` catches its
  errors; streaming rendering applies. Interactive components inside a section of a static layout stay static.

## Head content

All three live in `Microsoft.AspNetCore.Components.Web`.

```razor
@* App.razor *@
<head>
    <base href="/" />
    <HeadOutlet />
</head>
```

```razor
<PageTitle>Orders</PageTitle>
<HeadContent>
    <meta name="description" content="@_description" />
</HeadContent>
```

- `HeadOutlet` renders the `<title>` from `PageTitle` and everything from `HeadContent`. Standalone WebAssembly:
  `builder.RootComponents.Add<HeadOutlet>("head::after");` (`::after` appends, so static `index.html` head content
  survives).
- In a globally interactive Blazor Web App, give `HeadOutlet` the same `@rendermode` as `Routes`.
- Default title: a `<PageTitle>` placed after `<HeadOutlet />` in `App.razor`, or in a layout.
- Disabling prerendering also stops prerendering of head content.

## CSS isolation

`Orders.razor.css` next to `Orders.razor` scopes its rules to that component's elements.

```css
h1 { color: brown; }
.card ::deep h3 { font-weight: 700; }   /* reaches h3 inside child components */
```

- At build time selectors are rewritten and each element gets an attribute like `b-3xxtam6d07`
  (`h1[b-3xxtam6d07]`). The scope id is unique per app. File base name matching is not case sensitive.
- Applies to HTML elements only, not to Razor components or tag helpers.
- A child component's elements are not affected unless you use `::deep` from a wrapper element carrying the parent's
  scope id (`.card ::deep h3`; without a wrapper there is no descendant relationship). The scope attaches to the
  rightmost selector: `div > a` becomes `div > a[b-X]`; `div ::deep > a` becomes `div[b-X] > a`.
- Bundle: `{PACKAGE ID or ASSEMBLY NAME}.styles.css`. Link it in the head:
  - Blazor Web App `.NET 9+`: `<link href="@Assets["MyApp.styles.css"]" rel="stylesheet" />`
  - Standalone WebAssembly and `.NET 8`: `<link href="MyApp.styles.css" rel="stylesheet" />`
- MSBuild: `<ScopedCssEnabled>false</ScopedCssEnabled>` turns isolation off; `<DisableScopedCssBundling>true</DisableScopedCssBundling>`
  opts out of bundling and runtime loading; `CssScope` on a `<None Update="X.razor.css" CssScope="shared-id" />` item
  sets a custom scope id (wildcards allowed; share one id between base and derived components).
- Preprocessors (Sass, Less) are not built in: compile them before the isolation step.
- Blazor Web App `.Client` project: leave `<StaticWebAssetProjectMode>Default</StaticWebAssetProjectMode>` alone; the
  `.Client` bundle is merged into the host's styles bundle (no `*.Client.styles.css`).
- Class libraries: isolated styles of library components are bundled and imported automatically
  (`@import '_content/ClassLib/ClassLib.bundle.scp.css';` at the top of the app's stylesheet).
- Importing CSS in `@code` blocks is not supported with bundling.

## Static assets

`.NET 9+`: `MapStaticAssets` replaces `UseStaticFiles` for assets known at build and publish time.

```csharp
app.UseHttpsRedirection();
app.UseAntiforgery();
app.MapStaticAssets();
```

| `MapStaticAssets` | `UseStaticFiles` |
|---|---|
| endpoint routing based (works with authorization and other endpoint features), serves from a build or publish manifest | files on disk not part of the build, custom `StaticFileOptions` / content types, default documents (`UseDefaultFiles`), path prefix for WebAssembly assets |
| build-time gzip (dev) and gzip plus Brotli (publish); already compressed images and fonts excluded | no build-time compression |
| content-hash `ETag`, fingerprinting, `immutable` cache headers for fingerprinted files | per-file ETag |

- Also replaces `UseBlazorFrameworkFiles`; `AddInteractiveWebAssemblyComponents` wires it implicitly. Files added after
  build are not served by it. `app.MapStaticAssets().ShortCircuit();` skips the rest of the pipeline.
- Compression knobs: `<CompressionEnabled>false</CompressionEnabled>`, `<CompressionExcludePatterns>$(CompressionExcludePatterns);**\*.js</CompressionExcludePatterns>`.
- Prefer `MapStaticAssets` over dynamic response compression (build-time, smaller, no server configuration).
- `.NET 8` and earlier: `UseStaticFiles` only.

## Fingerprinting, ImportMap and preloading

```razor
@* App.razor head, .NET 10 template shape *@
<base href="/" />
<ResourcePreloader />
<link rel="stylesheet" href="@Assets["app.css"]" />
<link rel="stylesheet" href="@Assets["MyApp.styles.css"]" />
<ImportMap />
<HeadOutlet />
```

| Feature | Version | Notes |
|---|---|---|
| `@Assets["path"]` (`ComponentBase.Assets`, a `ResourceAssetCollection`) | `.NET 9` | resolves the fingerprinted URL; Web App and Blazor Server use it, standalone WebAssembly uses plain paths |
| `<ImportMap />` | `.NET 9` | in `App.razor` `<head>`; generated from app assets; custom `ImportMapDefinition` (cache instances: expensive); renders an inline `importmap` script, so a strict CSP needs a nonce or SRI |
| `ResourceCollection` as JS module | `.NET 9` | for interactive WebAssembly and Auto; `_framework/resource-collection.js`, cached forever |
| `<ResourcePreloader />` | `.NET 10` | after `<base href>`; replaces `Link` headers so `<base>` finds the app root; template default; keep it out if `loadBootResource` rewrites URLs |
| `blazor.web.js` as static web asset | `.NET 10` | compressed and fingerprinted instead of embedded; included when the project has a `.razor` file (`<RequiresAspNetWebAssets>true</RequiresAspNetWebAssets>` forces it) |
| Standalone WebAssembly fingerprinting | `.NET 10`, opt in | below |

Standalone WebAssembly (`.NET 10`) opt-in:

```xml
<OverrideHtmlAssetPlaceholders>true</OverrideHtmlAssetPlaceholders>
<StaticWebAssetFingerprintPattern Include="JSModule" Pattern="*.js" Expression="#[.{fingerprint}]!" />
```

```html
<head>
    <script type="importmap"></script>
    <link rel="preload" id="webassembly" />
</head>
<body>
    <script src="_framework/blazor.webassembly#[.{fingerprint}].js"></script>
    <script type="module" src="js/scripts#[.{fingerprint}].js"></script>
</body>
```

- Use `Pattern="*.mjs"` for `.mjs` modules. In a Web App the import map resolves fingerprinted modules for JS interop
  imports ([js-interop.md](js-interop.md)).
- Other options: `AddInteractiveWebAssemblyRenderMode(o => o.PathPrefix = "/wasm")` (starts with `/`), standalone
  `<StaticWebAssetBasePath>`; serve extra folders by setting `app.Environment.WebRootFileProvider` to a
  `CompositeFileProvider` before `MapStaticAssets` / `UseStaticFiles`.
- Hard-code nothing fingerprinted: reference assets through `@Assets[...]` so cache busting works.
- Deployment and WebAssembly boot-file caching changes: [performance.md](performance.md).

## Favicon and web fonts

- A document with no `<link rel="icon">` lets the browser fall back to requesting `/favicon.ico` (the HTML standard
  allows it and browsers do it): a 404 in the logs, or a hit on a catch-all route. Link the app's icon, or declare none
  with `<link rel="icon" href="data:,">`.
- Google Fonts from Google's CDN: every visitor's browser connects to Google's servers, which see the visitor's IP
  address and request headers (user agent, referer). Self-host the font files so no third party sees the visit, or make
  the CDN an opt-in setting.
  If the CDN is used, a CSP allows `fonts.googleapis.com` under `style-src` and `fonts.gstatic.com` under `font-src`
  ([security.md](security.md#content-security-policy)).

## Component library assets

- Razor class library `wwwroot` files are served at `_content/{PACKAGE ID}/{path}`. In a Web App,
  `<link href="@Assets["_content/Lib/lib.css"]" rel="stylesheet" />` (`.NET 9+`); plain `href` in standalone
  WebAssembly and `.NET 8`.
- Library scripts load with `<script src="_content/Lib/lib.js"></script>` or as isolated modules
  (`./_content/Lib/Component.razor.js`).
- Prefer isolated CSS (bundled automatically) and JS modules over global assets.
- A host links a library's global stylesheet **after** the UI framework's stylesheet, so the library's rules win ties.
  To override a framework rule, repeat its selector with one more class rather than `!important` or relying on file
  order.
- More on libraries: [fundamentals.md](fundamentals.md).

## Theming contract of a component library

When a feature library must take on each host's theme (rather than ship its own, as a component library may), it
carries no theme of its own; the host (or its shell) supplies one.

- No hexadecimal or named colors, no `rgb()`/`hsl()` literals, no font families other than the generic ones
  (`monospace`, `system-ui`), no `@font-face` and no font files in the library. `inherit`, `currentColor` and
  `transparent` are fine.
- Take the look only from the UI framework's color and typography parameters (for example a `Color` or `Typo`
  enumeration) and from CSS custom properties.
- Every custom property the library reads has a neutral fallback, so a host that sets none still renders:

```css
.order-id { font-family: var(--contoso-font-mono, ui-monospace, monospace); }
.status-danger { color: var(--contoso-color-danger, currentColor); }
```

- Document the custom properties as the library's theming contract (name, purpose, fallback); the host's theme sets
  them. Building a theme object, choosing a palette or loading fonts belongs to the host.
- Consider a test that scans the library's `.razor`, `.razor.css`, `.css` and `.cs` files for color literals,
  `@font-face` and font files, so a hard-coded color fails the build instead of a later host.
- A component library that does ship default token values declares them under `:where(:root)` (specificity 0),
  including its dark-mode block, so a host `:root` rule overrides them in both color modes whatever the stylesheet
  order. Plain `:root` defaults linked after the host's sheet win the tie instead, in either mode (a media query adds
  no specificity).

```css
:where(:root) { --contoso-surface: #ffffff; }
@media (prefers-color-scheme: dark) { :where(:root) { --contoso-surface: #121212; } }
```

## Visual defaults for data-dense UI

Defaults for operational screens (tables, dashboards, detail panels); the project's design system overrides them.

- **Surfaces.** Pick one way to separate cards, panels and tables and use it everywhere; hairline borders suit dense
  tables. Keep stronger elevation for transient overlays (dialog, snackbar, menu).
- **Series and status colors.** When the app charts data, keep series colors distinct from status colors, so a series is
  never read as a status. A series drawn in a low-contrast color gets a direct text label.
- **Numbers.** `font-variant-numeric: tabular-nums` where digits must align (table columns) or update in place
  (counters, timers); leave other numbers proportional.
- **Spacing.** Hand-written CSS uses the framework's spacing scale or tokens, not ad-hoc pixel values.
- Contrast and status rules: [../accessibility.md](../accessibility.md).

## Pitfalls

- Interactive `@rendermode` on a layout (`Body` is not serializable).
- `@layout` in the root `_Imports.razor`.
- `::deep` without a wrapper element.
- Missing `@Assets[...]` on Web App (`.NET 9+`) stylesheets, losing fingerprinting.
- `HeadOutlet` without the matching render mode in a globally interactive app.
- Strict CSP without a nonce while using `<ImportMap />`.
- A component library that hard-codes colors or fonts, so a host theme cannot restyle it.
- `!important` to beat a framework rule instead of a selector with one more class.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/layouts?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/css-isolation?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/static-files?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/control-head-content?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/sections?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/class-libraries?view=aspnetcore-10.0
- https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Properties/font-variant-numeric
- https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Cascading_variables/Using_custom_properties
- https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/Selectors/:where
- https://html.spec.whatwg.org/multipage/links.html#rel-icon

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
