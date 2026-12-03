# Security Review: OWASP Top 10 for Razor Pages, MVC Views and Blazor

The OWASP Top 10:2025 categories mapped to concrete checks and fixes for `.cshtml` and `.razor` apps.
Applies to: ASP.NET Core 8–10; OWASP Top 10:2025 (2021 mapping noted)

## Contents

- [Scope and edition mapping](#scope-and-edition-mapping)
- [A01 Broken Access Control](#a01-broken-access-control)
- [A02 Security Misconfiguration](#a02-security-misconfiguration)
- [A03 Software Supply Chain Failures](#a03-software-supply-chain-failures)
- [A04 Cryptographic Failures](#a04-cryptographic-failures)
- [A05 Injection (XSS, redirects, overposting)](#a05-injection-xss-redirects-overposting)
- [A06 Insecure Design](#a06-insecure-design)
- [A07 Authentication Failures](#a07-authentication-failures)
- [A08 Software or Data Integrity Failures](#a08-software-or-data-integrity-failures)
- [A09 Security Logging and Alerting Failures](#a09-security-logging-and-alerting-failures)
- [A10 Mishandling of Exceptional Conditions](#a10-mishandling-of-exceptional-conditions)
- [Blazor Server limits and clickjacking](#blazor-server-limits-and-clickjacking)
- [Review checklist](#review-checklist)
- [Sources](#sources)

## Scope and edition mapping

This file covers the **UI layer**: Razor markup, page models, components, render modes, headers and hosting
choices. API-level ASP.NET Core security (minimal APIs, JWT bearer, rate limiting, data access, SQL injection) lives in
the csharp skill. Component-level details: [components/security.md](components/security.md); Razor Pages filters,
authorization conventions, antiforgery settings, CSP and HSTS: [pages-and-views/filters-security-conventions.md](pages-and-views/filters-security-conventions.md).

| 2025 category | Relation to the 2021 edition | Main surface in Razor / Blazor |
|---|---|---|
| A01 Broken Access Control | same rank; SSRF (A10:2021) folded in | `[Authorize]`, resource checks, `AuthorizeView`, antiforgery, server-side fetches |
| A02 Security Misconfiguration | up from A05 | CSP, HSTS, error pages, detailed errors, cookies |
| A03 Software Supply Chain Failures | widens A06:2021 Vulnerable and Outdated Components | NuGet and npm packages, CDN scripts, build pipeline |
| A04 Cryptographic Failures | down from A02 | HTTPS, data protection keys, secrets in WebAssembly |
| A05 Injection | down from A03; XSS belongs here | `Html.Raw`, `MarkupString`, JS interop, open redirects, overposting |
| A06 Insecure Design | down from A04 | validation on the server, event re-entrancy, upload design |
| A07 Authentication Failures | same rank; renamed from Identification and Authentication Failures | cookies, OIDC, BFF, revalidation |
| A08 Software or Data Integrity Failures | unchanged | SRI, deserialization, persisted state |
| A09 Security Logging and Alerting Failures | renamed (logs must lead to alerts) | no secrets in logs, security events |
| A10 Mishandling of Exceptional Conditions | **new** | error pages, `ErrorBoundary`, fail closed |

- Denial of service is not one of the ten 2025 categories; the Blazor Server limits are in
  [Blazor Server limits and clickjacking](#blazor-server-limits-and-clickjacking).
- Re-read https://owasp.org/Top10/ when the edition changes; keep the mapping column current.

## A01 Broken Access Control

| Check | Fix |
|---|---|
| Page or component reachable without sign-in | Razor Pages: `[Authorize]` on the `PageModel`, `Conventions.AuthorizeFolder("/Admin")`, or a **fallback policy** (`options.FallbackPolicy = new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build()`) with `[AllowAnonymous]` opt-outs; Blazor: `@attribute [Authorize]` on `@page` components plus `AuthorizeRouteView` |
| `AuthorizeView` used as the only protection | it is UI only; authorize in handlers, services and the API |
| Object-level access (IDOR: `/orders/42`) | load the resource, then `IAuthorizationService.AuthorizeAsync(User, order, Policies.CanEdit)`; never trust an id from the route, form or event |
| WebAssembly code, config and strings are public | every rule is enforced by the API or server; never ship secrets or role logic as the only gate |
| `[Authorize]` on a child component | ignored; only routable components via the router; authorize in the service |
| Static SSR | router `NotAuthorized` never renders; use middleware, `LoginPath`, `UseStatusCodePagesWithReExecute` |
| CSRF on cookie-authenticated posts | Razor Pages validate automatically for unsafe methods; MVC needs `[ValidateAntiForgeryToken]` or a global `AutoValidateAntiforgeryToken` filter; Blazor Web Apps need `app.UseAntiforgery()` (after authentication and authorization middleware), and `EditForm` renders `<AntiforgeryToken />` itself |
| Plain `<form method="post">` in a component | add `<AntiforgeryToken />` |
| `[IgnoreAntiforgeryToken]` / `DisableAntiforgery()` | only for token-authenticated APIs, never for cookie-authenticated UI posts |
| SSRF (server fetches a user-supplied URL) | allow-list hosts and schemes; reject private, loopback and link-local addresses **after** DNS resolution; `AllowAutoRedirect = false`; validate in `SocketsHttpHandler.ConnectCallback`; never return fetched bodies unfiltered |
| Forced browsing of uploaded files | store outside `wwwroot`, serve through an authorized endpoint |
| CORS | restrict origins; for Interactive Server consider disabling CORS on the hub (`DisableCorsAttribute`) |

```csharp
public async Task<IActionResult> OnGetAsync(int id, CancellationToken cancellationToken)
{
    Order? order = await _orders.FindAsync(id, cancellationToken);
    if (order is null)
    {
        return NotFound();
    }

    AuthorizationResult result = await _authorization.AuthorizeAsync(User, order, "CanViewOrder");
    if (!result.Succeeded)
    {
        return Forbid();
    }

    Order = order;
    return Page();
}
```

- Return `404` for resources the user may not know about when existence itself is sensitive.
- Do not make authorization decisions from UI state; re-check inside every event handler (events can be forged).
- Interactive Auto runs your component on the server **and** in the browser: secure the server-side service and the web
  API; securing only one leaves the other path open.

## A02 Security Misconfiguration

| Item | Setting |
|---|---|
| CSP | send a header; `<meta>` CSP cannot carry `frame-ancestors`, `report-to`, `report-uri`, `sandbox` |
| Blazor WebAssembly CSP | `script-src 'self' 'wasm-unsafe-eval'`; baseline `base-uri 'self'; default-src 'self'; img-src data: https:; object-src 'none'; upgrade-insecure-requests` |
| Blazor server-side CSP | add `connect-src 'self' http: ws: wss:`; the template `NavMenu` inline `onclick` needs a hash with `'unsafe-hashes'` (.NET 10 template) or a script move |
| `<ImportMap />` (.NET 9+) | inline script: `<ImportMap integrity="@integrity" />` (recommended) or `nonce` |
| `Virtualize` and CSP (.NET 10) | it writes inline `style` attributes on spacer elements; a CSP that blocks inline styles stops virtualization from working (see the Learn virtualization article, CSP section) |
| HSTS | `app.UseHsts()` outside Development plus `UseHttpsRedirection()` |
| Error pages | `UseExceptionHandler("/Error")`; developer exception page and `CircuitOptions.DetailedErrors` only in Development |
| Security headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, CSP `frame-ancestors` |
| Cookies | `HttpOnly`, `Secure` (`CookieSecurePolicy.Always`), `SameSite=Lax` or `Strict`, short lifetime for auth cookies |
| `AllowedHosts` | restrict from `*` in production; configure forwarded headers behind proxies |
| Sample or default pages left enabled | remove the demo pages, `/weatherforecast` samples, Swagger UI where not intended |

```csharp
app.Use(async (context, next) =>
{
    context.Response.Headers["X-Content-Type-Options"] = "nosniff";
    context.Response.Headers["Referrer-Policy"] = "strict-origin-when-cross-origin";
    context.Response.Headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()";
    await next();
});
```

- Trial a CSP with `Content-Security-Policy-Report-Only` first; apply it outside Development because hot reload and
  browser link inject scripts.
- WebAssembly `appsettings*.json` in `wwwroot` is downloaded by every visitor.
- Interactive Server Web Apps send `frame-ancestors 'self'` automatically (when WebSocket compression is configured,
  the default); tune it with `AddInteractiveServerRenderMode(o => o.ContentSecurityFrameAncestorsPolicy = "'none'")`.
  Plain Blazor Server (`AddServerSideBlazor`) sends none.

## A03 Software Supply Chain Failures

| Check | Action |
|---|---|
| Vulnerable NuGet packages | NuGet Audit runs on restore: `NuGetAudit` (default true), `NuGetAuditMode` (`all` is the default for `net10.0` and later, `direct` before), `NuGetAuditLevel` (default `low`); warnings NU1901 (low) to NU1904 (critical) |
| Fail the build on high severity | `<WarningsAsErrors>$(WarningsAsErrors);NU1903;NU1904</WarningsAsErrors>`, ideally only in a dedicated audit pipeline |
| Manual report | `dotnet list package --vulnerable --include-transitive` (transitive packages are not included unless asked) |
| Transitive fixes | update the closest direct package, pin with central package management transitive pinning, or suppress with `NuGetAuditSuppress` as a last resort |
| Reproducible restore | lock files (`RestorePackagesWithLockFile`), one trusted feed, package source mapping |
| npm dependencies (React front end, Razor library assets) | `npm audit`, lock file committed, `npm ci` in CI |
| CDN scripts and styles | prefer self-hosting; otherwise Subresource Integrity (`integrity` + `crossorigin`) and a CSP allow-list |
| Third-party Razor class libraries | review what static assets and JS modules they ship; they run with your origin's privileges |
| Out-of-support runtime | stay on a supported .NET release; apply servicing updates |

## A04 Cryptographic Failures

- HTTPS everywhere (`UseHttpsRedirection`, `UseHsts`); Blazor does not protect the circuit transport itself, so always
  use TLS.
- Data Protection keys must be persisted and shared across instances (`AddDataProtection().PersistKeysTo...`,
  protected at rest), or antiforgery tokens, auth cookies and persisted component state break on restart or scale-out.
- Never hold secrets, connection strings or API keys in WebAssembly assemblies, `wwwroot` config or JS.
- Persisted component state travels to the browser during prerender: never persist secrets or tokens there
  ([components/state-and-persistence.md](components/state-and-persistence.md)).
- Passwords: ASP.NET Core Identity hashing; no home-grown hashing; no password or token in URLs or `localStorage`.
- Mark sensitive pages `Cache-Control: no-store`.

## A05 Injection (XSS, redirects, overposting)

| Vector | Rule |
|---|---|
| Razor `@value` in HTML and attributes | encoded automatically (`.cshtml` and `.razor`, also in prerendered output); not an XSS vector by itself |
| `@Html.Raw(x)` / `new HtmlString(x)` | never with user data; sanitize with an allow-list HTML sanitizer if HTML must be shown |
| `MarkupString`, `RenderTreeBuilder.AddMarkupContent` | same; use `builder.AddContent` for user text in hand-written trees |
| Server data inside `<script>` | do not interpolate into JavaScript; emit JSON with `System.Text.Json` into a `data-` attribute or `<script type="application/json">` and parse it |
| URLs from users in `href`, `src`, `action` | validate with `Uri.TryCreate` and allow only `http`/`https` (or relative); `javascript:` URLs are not blocked by encoding |
| JS interop with untrusted strings | never write them with `innerHTML`, `insertAdjacentHTML`, `eval`, `new Function`; use `textContent`; treat `[JSInvokable]` methods as public endpoints |
| Open redirect | `LocalRedirect`, `Url.IsLocalUrl`, `Results.LocalRedirect`; validate `NavigationManager.NavigateTo` targets |
| Overposting / mass assignment | bind to dedicated view or input models; `[BindProperty]` on the model, not the entity; `[BindNever]` for server-owned fields; list fields explicitly with `TryUpdateModelAsync` |
| Blazor static SSR forms | `[SupplyParameterFromForm]` binds to the posted model: same overposting rules |
| SQL / command injection | parameterized queries only (csharp skill) |
| Template and header injection | never build raw headers or file paths from input; use `Path.GetFileName`, `Content-Disposition` helpers |
| CSP as the second layer | strict `script-src` limits the damage of a missed encoding bug |

```razor
@* Unsafe: untrusted markup *@
@((MarkupString)comment.Html)

@* Safe: encoded text *@
<p>@comment.Text</p>

@* Safe link: scheme checked before render *@
@if (Uri.TryCreate(profile.Website, UriKind.Absolute, out Uri? site)
    && (site.Scheme == Uri.UriSchemeHttps || site.Scheme == Uri.UriSchemeHttp))
{
    <a href="@site.AbsoluteUri" rel="noopener noreferrer nofollow">Website</a>
}
```

- Blazor sends diffs via DOM text APIs for normal Razor output; only `MarkupString`, `AddMarkupContent` and JS you write
  create HTML from strings.
- File uploads: check size (`IBrowserFile.OpenReadStream(maxAllowedSize)`; `RequestSizeLimit` on pages), sniff content,
  ignore the client file name, scan if required.

## A06 Insecure Design

- Validate on the server always; client validation (`DataAnnotationsValidator`, unobtrusive jQuery) is UX only.
- Events are untrusted input: enforce limits **inside** the handler, not by hiding the button; guard re-entrancy
  (`_isSaving`) and cancel work on dispose (`CancellationTokenSource`).
- Cap collections and page size from user input (`Take(Math.Min(size, 100))`); page or virtualize large lists.
- Abuse cases: add rate limits, lockouts and quotas to forms, login, search and export (API-level middleware, csharp
  skill); add CAPTCHA only with an accessible alternative ([accessibility.md](accessibility.md), WCAG 3.3.8).
- Multi-tenant data: filter by tenant in the query layer (global query filters), not in markup.
- Threat-model the render mode: Interactive Server holds state in memory, WebAssembly exposes everything,
  static SSR is stateless. See [decision-guides.md](decision-guides.md).
- Do not keep per-user data in singletons or `static` fields (cross-circuit leak); scoped services are per circuit.

## A07 Authentication Failures

| Topic | Guidance |
|---|---|
| Cookie auth | `HttpOnly`, `Secure`, `SameSite`, sliding expiration with an absolute cap; sign out invalidates server-side session data |
| Passwords and MFA | ASP.NET Core Identity: lockout, strong hashing, 2FA; .NET 10 Identity supports passkeys (WebAuthn) and the Blazor Web App template includes passkey management |
| OIDC | authorization code flow with PKCE, `MapInboundClaims = false`, validate `iss` and `aud`; request `offline_access` only when you need refresh tokens |
| Blazor Web App (Auto, WebAssembly) | prefer a **backend for frontend**: cookie plus OIDC on the server project, tokens stay in the auth cookie, the client gets only serialized name and role claims |
| Standalone WebAssembly | the authentication library keeps tokens in browser storage readable by script (XSS exposure): restrict scopes, use short lifetimes, strong CSP; consider a BFF for sensitive data |
| Session lifetime | `RevalidatingServerAuthenticationStateProvider` revalidates every 30 minutes by default; a long-lived circuit keeps its original principal until then |
| Login and logout pages | static SSR (`[ExcludeFromInteractiveRouting]`) so cookies can be written |
| Password fields | `autocomplete="current-password"` / `"new-password"`, allow paste (WCAG 3.3.8) |
| Account enumeration | identical responses and timing for unknown user and wrong password; generic reset messages |

- WebAssembly auth state is fixed for the app's lifetime; login and logout need a full reload.
- Details and code: [components/security.md](components/security.md).

## A08 Software or Data Integrity Failures

- Subresource Integrity for any third-party `<script>` or `<link>`; fingerprinted static assets (`MapStaticAssets`,
  `@Assets["app.css"]`) for first-party files.
- Never deserialize untrusted data into polymorphic types (`TypeNameHandling`, `BinaryFormatter` removed); bind to
  concrete DTOs.
- Treat persisted component state, query strings, hidden fields and cookies as client-controlled; hidden form fields
  are not secret or tamper-proof (price, role, owner id).
- Antiforgery and data protection tokens guarantee integrity of forms and cookies: keep keys stable (A04).
- CI: protect the pipeline, sign packages and images where possible, pin action and image versions (A03).

## A09 Security Logging and Alerting Failures

| Do | Do not |
|---|---|
| Log authentication success and failure, authorization denials, antiforgery failures, validation floods, circuit errors, with user id and correlation id | log passwords, tokens, cookies, full request bodies, PII, antiforgery tokens |
| Use message templates: `_logger.LogWarning("Access denied for {UserId} to {Resource}", id, resource)` | interpolate user text into the template (log forging) |
| Send security events to a store with alerts (rate and anomaly rules) that someone owns | write only to local files |
| Keep Blazor's default of not logging event payloads and JS interop arguments | enable detailed errors or sensitive data logging in production |

- Blazor logs JS interop interactions without payloads; client-reported render errors are untrusted (never act on them).
- See [components/errors-diagnostics.md](components/errors-diagnostics.md) for logging and metrics in components.

## A10 Mishandling of Exceptional Conditions

| Condition | Fail-safe behavior |
|---|---|
| Unhandled exception in a page | `UseExceptionHandler("/Error")` with a generic page, correlation id shown, details only in logs |
| Status codes (404, 403) | `UseStatusCodePagesWithReExecute("/error/{0}")` or the Blazor `NotFoundPage`; no stack traces |
| Unhandled exception in Interactive Server | the circuit ends and the user must reload; do not catch and continue with half-updated state |
| `ErrorBoundary` | show a safe message; use `Recover()` only when state is reset; do not display `Exception.Message` to users |
| Authorization or policy failure, parse failure, null identity | deny by default (fail closed), never treat an exception as "allowed" |
| JS interop failure or disconnect | `try`/`catch` (`JSException`, `JSDisconnectedException`, `OperationCanceledException`); validate returned values |
| Dependency timeout | timeouts, cancellation tokens, bounded retries; user-visible error, no hang |
| Validation exceptions | return field errors, not exception text |

- Do not swallow exceptions in `catch { }`; log and surface a safe result.
- Prefer returning results (`Result<T>` patterns) over exceptions for expected failures in handlers.
- Test failure paths: forged event, expired antiforgery token (400), missing resource, disconnected circuit.

## Blazor Server limits and clickjacking

```csharp
builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents(options =>
    {
        options.DisconnectedCircuitMaxRetained = 100;
        options.DisconnectedCircuitRetentionPeriod = TimeSpan.FromMinutes(3);
        options.JSInteropDefaultCallTimeout = TimeSpan.FromMinutes(1);
        options.MaxBufferedUnacknowledgedRenderBatches = 10;
    })
    .AddHubOptions(options => options.MaximumReceiveMessageSize = 32 * 1024);
```

| Limit | Meaning (defaults) |
|---|---|
| `CircuitOptions.DisconnectedCircuitMaxRetained` | disconnected circuits kept for reconnect (100) |
| `CircuitOptions.DisconnectedCircuitRetentionPeriod` | how long they are kept (3 minutes) |
| `CircuitOptions.JSInteropDefaultCallTimeout` | .NET to JS call timeout (1 minute) |
| `CircuitOptions.MaxBufferedUnacknowledgedRenderBatches` | rendering stops when the client does not acknowledge (10) |
| `HubOptions.MaximumReceiveMessageSize` | incoming message cap (32 KB) |

- There is no per-user connection limit: require authentication, track sessions per user, or front the app with a gateway
  or Azure SignalR Service.
- CPU, memory and connection exhaustion are application problems: bound lists, page results, limit work per event.
- WebSocket compression (default on, .NET 9+) enables CRIME/BREACH-style side channels: do not render secrets in the
  same batch as untrusted data, or set `DisableWebSocketCompression = true`.
- Clickjacking: CSP `frame-ancestors` (header) and `X-Frame-Options`; never use `'null'` for `frame-ancestors` with
  compression enabled.
- Performance cost of limits: raising retention increases server memory per abandoned circuit; measure before raising.

## Review checklist

1. Every `@page` and `PageModel` has an authorization decision (attribute, convention or fallback policy).
2. Every object lookup by id checks ownership or a policy.
3. No `Html.Raw`, `MarkupString` or `innerHTML` with untrusted input; user URLs scheme-checked.
4. Antiforgery on every cookie-authenticated unsafe request; `UseAntiforgery()` order correct.
5. CSP header present outside Development; WebAssembly adds `'wasm-unsafe-eval'`; `frame-ancestors` set.
6. HSTS, HTTPS redirect, generic error pages, no detailed errors in production.
7. NuGet Audit clean; npm audit clean; CDN assets have SRI.
8. Data Protection keys persisted; no secrets in WebAssembly or persisted state.
9. Input models are separate from entities; server validation present.
10. Logs hold security events and no secrets; alerts exist.
11. Failures deny by default; `ErrorBoundary` and exception handler show safe messages.
12. Blazor Server limits reviewed; no singleton holds user state.

## Sources

- https://owasp.org/Top10/
- https://top10.owasp.org/2025/0x00_2025-Introduction/
- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/interactive-server-side-rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/security/content-security-policy?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/virtualization?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/security/anti-request-forgery?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/security/cross-site-scripting?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/security/preventing-open-redirects?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
