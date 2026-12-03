# Blazor Security

Authentication state, authorization components and attributes, Server vs WebAssembly trust models, OIDC patterns,
WebAssembly auth-state serialization, antiforgery, XSS, CSP and interactive Server threat limits.
Applies to: .NET 8–10 (Blazor Web App); version tags where newer.

## Contents

- [Trust models](#trust-models)
- [Authentication state](#authentication-state)
- [Authorizing UI and pages](#authorizing-ui-and-pages)
- [Static SSR limits](#static-ssr-limits)
- [WebAssembly and Auto authentication state](#webassembly-and-auto-authentication-state)
- [OIDC and Entra patterns](#oidc-and-entra-patterns)
- [Revalidation and session lifetime](#revalidation-and-session-lifetime)
- [Antiforgery](#antiforgery)
- [XSS and raw markup](#xss-and-raw-markup)
- [Content Security Policy](#content-security-policy)
- [Interactive Server threat limits](#interactive-server-threat-limits)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Trust models

| Model | Trust boundary |
|---|---|
| Interactive Server / static SSR | all code runs on the server; the auth context is set when the circuit connects, lives for the connection and is re-evaluated on reconnect; the browser only sees diffs |
| WebAssembly (standalone, interactive WebAssembly, Auto on the client) | code and config are downloaded by the user: **client-side authorization is UX only and can be bypassed**; the API or server must enforce every rule |

- Never trust anything computed in the browser. Authorize and validate in the API or server-side service each time.
- Never ship secrets in WebAssembly (appsettings in `wwwroot`, constants, embedded keys).
- Interactive Auto runs in both places: authorize in the component (server render) **and** in the web API
  (`.RequireAuthorization()`); securing the API does not secure the server-side service used when the component renders on
  the server.

## Authentication state

`AuthenticationStateProvider.GetAuthenticationStateAsync()` returns an `AuthenticationState` whose `User` is a
`ClaimsPrincipal`. Components get it as a cascading `Task<AuthenticationState>`:

```csharp
builder.Services.AddCascadingAuthenticationState();     // .NET 8+, replaces <CascadingAuthenticationState>
```

```razor
@code
{
    [CascadingParameter]
    private Task<AuthenticationState>? AuthenticationState { get; set; }

    private async Task<string?> GetNameAsync()
    {
        AuthenticationState state = await AuthenticationState!;
        return state.User.Identity?.Name;
    }
}
```

- Do not wrap `Router` in `<CascadingAuthenticationState>` any more (`.NET 7` and earlier); a missing registration gives
  "Authorization requires a cascading parameter of type Task<AuthenticationState>".
- WebAssembly also needs `builder.Services.AddAuthorizationCore();` (server apps include it).
- Components are not notified of changes unless the provider raises `AuthenticationStateChanged`.
- Never resolve `AuthenticationStateProvider` from your own DI scope (it then has no circuit state): inject it in the
  component and pass it in (see `OwningComponentBase` in [state-and-persistence.md](state-and-persistence.md)).

## Authorizing UI and pages

```razor
<AuthorizeView Roles="Admin, Superuser" Policy="CanEdit">
    <Authorized>Hello, @context.User.Identity?.Name</Authorized>
    <NotAuthorized>You may not edit.</NotAuthorized>
    <Authorizing>Checking access...</Authorizing>
</AuthorizeView>
```

- `Roles="A, B"` means any listed role; `Policy` names a policy; when both are set **both** must pass. Do AND logic by
  nesting with `Context="inner"`. No parameters means the default policy (authenticated user). Role names are typically
  case sensitive; policy names are not. `Authorizing` content is normally relevant only on WebAssembly: server-side apps
  know the authentication state as soon as it is established.
- `AuthorizeView` hides UI only; it does not protect handlers. Authorize inside handlers and services.
- Pages: `@attribute [Authorize]`, `[Authorize(Roles = "Admin, Superuser")]`, `[Authorize(Policy = "Over21")]`. Use it
  **only on routable `@page` components** reached through the router; it is not applied to child components. Add
  `@using Microsoft.AspNetCore.Authorization` (and `...Components.Authorization`) to `_Imports.razor`.
- `AuthorizeRouteView` in `Routes.razor` enforces `[Authorize]` and renders `NotAuthorized` / `Authorizing`:

```razor
<Router AppAssembly="typeof(Program).Assembly" NotFoundPage="typeof(Pages.NotFound)">
    <Found Context="routeData">
        <AuthorizeRouteView RouteData="routeData" DefaultLayout="typeof(Layout.MainLayout)">
            <NotAuthorized><p>Not authorized.</p></NotAuthorized>
        </AuthorizeRouteView>
    </Found>
</Router>
```

- Resource authorization: `<AuthorizeRouteView Resource="routeData" RouteData="routeData" />`; policies read it with
  `context.Resource is RouteData`.
- Procedural checks:

```csharp
AuthorizationResult result = await AuthorizationService.AuthorizeAsync(user, "content-editor");
bool allowed = result.Succeeded || user.IsInRole("Admin");
```

## Static SSR limits

- During static SSR the ASP.NET Core pipeline authorizes the request and no component renders, so router `NotAuthorized`
  and `NotFound` content are **not operational** (`.NET 8+`). Handle unauthorized and unknown requests with middleware:
  challenge/forbid via authentication handlers (`LoginPath`) and
  `app.UseStatusCodePagesWithReExecute("/not-found", createScopeForStatusCodePages: true)`.
- Root-level interactivity (render mode on `Routes`) lets the router features work after the first request.
- `[ExcludeFromInteractiveRouting]` pages (cookie reads/writes, login) run as static SSR
  ([render-modes-and-hosting.md](render-modes-and-hosting.md)).
- `RazorComponentsServiceOptions.TemporaryRedirectionUrlValidityDuration` (default 5 minutes) governs redirect URLs.

## WebAssembly and Auto authentication state

`.NET 9+`: flow the server's auth state to the browser without custom providers:

```csharp
// server Program.cs
builder.Services.AddRazorComponents()
    .AddInteractiveWebAssemblyComponents()
    .AddAuthenticationStateSerialization(options => options.SerializeAllClaims = true);

// .Client Program.cs
builder.Services.AddAuthorizationCore();
builder.Services.AddCascadingAuthenticationState();
builder.Services.AddAuthenticationStateDeserialization();
```

- By default only the name and role claims are serialized; `SerializeAllClaims = true` includes all (they become visible
  to the browser: serialize only what the client needs).
- The state is fixed for the lifetime of the WebAssembly app, so login and logout need a full page reload.
- `.NET 8` used the template's `PersistingServerAuthenticationStateProvider` / `PersistentAuthenticationStateProvider`
  pair on `PersistentComponentState`.
- Prerender flicker of the logged-in UI: serialize the state (above), or disable prerendering on `Routes`
  (`new InteractiveServerRenderMode(prerender: false)`).

## OIDC and Entra patterns

Recommended shape for Blazor Web Apps with Interactive Auto: **backend-for-frontend (BFF)**.

- Cookie plus OpenID Connect on the server project; the access and refresh tokens live in the auth cookie
  (`SaveTokens = true`), never in the browser's JS-visible storage. The WebAssembly client only receives the serialized
  name and email.
- Core OIDC settings: `SignInScheme = CookieAuthenticationDefaults.AuthenticationScheme`, `ResponseType = Code`,
  `Scope.Add(OpenIdConnectScope.OfflineAccess)` (needed for the refresh token), `MapInboundClaims = false`, and
  `NameClaimType` / `RoleClaimType` set to match the identity provider. By default pushed authorization requests (PAR) are
  used only when the provider's discovery document advertises them; Entra ID does not support PAR.
- Silent refresh goes through a cookie refresher that renews the access token before it expires (see the sample).
  Default paths: `/signin-oidc`, `/signout-callback-oidc`, `/signout-oidc`.
- Calling APIs: a `DelegatingHandler` adds `Authorization: Bearer` from `HttpContext.GetTokenAsync("access_token")` (works in
  static SSR / on the server only), or a reverse proxy (YARP) forwards browser calls and attaches the token.
- The Entra variant uses Microsoft Identity Web. The reference sample's backend API (`MinimalApiJwt`) validates JWT bearer
  tokens.
- `.NET 10`: ASP.NET Core Identity supports passkeys (WebAuthn) and the Blazor Web App template includes passkey
  management and login.

## Revalidation and session lifetime

- `RevalidatingServerAuthenticationStateProvider` revalidates every 30 minutes by default; override
  `RevalidationInterval`. With Identity also set `SecurityStampValidatorOptions.ValidationInterval` slightly lower.
  The cookie itself is checked by the Identity security stamp validator; `UserManager<TUser>.UpdateSecurityStampAsync`
  invalidates existing cookies the next time they are checked.
- A long-lived circuit keeps its original principal until revalidation or reconnect; plan revocation accordingly.

## Antiforgery

- `AddRazorComponents` registers the services; call `app.UseAntiforgery()` explicitly after `UseAuthentication` /
  `UseAuthorization` (and after `UseHttpsRedirection`), before endpoint mapping.
- `EditForm` adds `<AntiforgeryToken />` itself; a plain `<form method="post">` needs it manually. A failed check returns
  400. Details: [forms-binding-validation.md](forms-binding-validation.md).
- Opt-out (`[RequireAntiforgeryToken(required: false)]`) is not recommended.

## XSS and raw markup

- Razor encodes `@value` output as text (also when prerendered); it is not an XSS vector.
- **Never** feed untrusted input to `MarkupString` or `AddMarkupContent`; use `builder.AddContent` for user data in
  hand-written render trees. Sanitize with an allow-list library if HTML must be shown.
- Never write user data into the DOM with `innerHTML` in JS interop ([js-interop.md](js-interop.md)).
- Validate `NavigationManager.NavigateTo` targets (open redirect): allow local URLs only.
- Do not render untrusted route or query data next to PII in a render batch when WebSocket compression is on
  (CRIME / BREACH style side channels; see below).

## Content Security Policy

Baseline directives (`.NET 8+`): `base-uri 'self'; default-src 'self'; img-src data: https:; object-src 'none';
connect-src 'self' http: ws: wss:; upgrade-insecure-requests`.

| Directive | Blazor notes |
|---|---|
| `script-src` | `'self'`; WebAssembly adds `'wasm-unsafe-eval'`; inline scripts need hashes with `'unsafe-hashes'` (the template `NavMenu` inline `onclick`; or move it into a JS module) |
| `style-src` | `'self'`; add `'unsafe-inline'` only if the app uses inline styles. The `.NET 10` `ReconnectModal` inserts no styles at runtime |
| `<ImportMap />` (`.NET 9+`) | renders an inline script: allow with integrity (`<ImportMap integrity="@integrity" />`, preferred) or a nonce (`<ImportMap nonce="@nonce" />`) |
| `frame-ancestors`, `report-to`, `report-uri`, `sandbox` | not supported in a `<meta>` CSP; send a header |

- Trial with `Content-Security-Policy-Report-Only`. Apply a strict CSP only outside Development (browser tooling and
  Hot Reload inject scripts).
- Interactive Server in a Blazor Web App sends `frame-ancestors 'self'` automatically (while WebSocket compression is
  configured, the default); plain Blazor Server (`AddServerSideBlazor`) does not, so add the header or `X-Frame-Options`
  for clickjacking protection.
- Configure it through `AddInteractiveServerRenderMode(o => o.ContentSecurityFrameAncestorsPolicy = "'none'")` (quotes
  required) or `null` to manage the policy centrally; avoid `'null'`.
- Standalone WebAssembly example: `script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; connect-src 'none'`.

## Interactive Server threat limits

State and resources:

- Circuit state lives in server memory. Never keep per-user data in singletons (cross-circuit leak); scoped services are
  per circuit.
- Limits (`CircuitOptions` unless noted): `DisconnectedCircuitMaxRetained` 100, `DisconnectedCircuitRetentionPeriod`
  3 minutes, `JSInteropDefaultCallTimeout` 1 minute, `MaxBufferedUnacknowledgedRenderBatches` 10 (rendering stops at the
  limit), `HubOptions.MaximumReceiveMessageSize` 32 KB.
- There are no per-user connection limits. Require authentication, track sessions in the app, or use Azure SignalR Service
  or a gateway (Application Gateway, Front Door).
- Page or virtualize lists, cap collection sizes, never use unbounded `List<T>` from user input
  ([performance.md](performance.md)).

Untrusted inputs:

- UI events are untrusted: validate in the handler, not only in the markup (`@if (count < 3)` does not stop a forged
  event). Guard re-entrancy with an `_isLoading` flag; cancel work with a `CancellationTokenSource` in `Dispose`; avoid
  data floods from `oninput` / `onscroll`.
- JS interop is untrusted: `try`/`catch`, validate returned values, treat `[JSInvokable]` as an endpoint, scope DI for
  `DotNetObjectReference` targets.
- Never expose detailed errors outside development (`CircuitOptions.DetailedErrors`); always use HTTPS; restrict CORS
  origins (or `DisableCorsAttribute` on the hub).
- WebSocket compression (`.NET 9+`, default on) can leak secrets through size side channels. Mitigate by not rendering PII
  in the same batch as untrusted data, or disable it:

```csharp
.AddInteractiveServerRenderMode(options => options.DisableWebSocketCompression = true)
```

Blazor blocks iframe embedding automatically when compression is configured (`frame-ancestors 'self'`).

## Pitfalls

- Relying on `AuthorizeView` / `[Authorize]` alone for WebAssembly data; the API must authorize.
- `[Authorize]` on a child component (ignored); use `AuthorizeView` or authorize in the service.
- Expecting router `NotAuthorized` content in static SSR (it never shows).
- Missing `app.UseAntiforgery()` or wrong middleware order.
- Singleton services holding user state; `static` fields.
- Serializing all claims to the client without need.
- Treating `MarkupString` as safe.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/interactive-server-side-rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/content-security-policy?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/blazor-web-app-with-oidc?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/signalr?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/dependency-injection?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
