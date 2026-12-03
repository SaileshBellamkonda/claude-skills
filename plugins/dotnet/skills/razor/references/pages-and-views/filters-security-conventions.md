# Filters, authorization conventions, security headers and caching for pages and views

Page filters, `[Authorize]` and authorization conventions, antiforgery settings, XSS rules, CSP and security headers, HTTPS and
HSTS, output caching on pages, Razor Pages options.

Applies to: ASP.NET Core 2.1 - 10 (`AddAuthorizationBuilder` `.NET 7+`; output caching `.NET 7+`)

## Contents

- [Page filters](#page-filters)
- [Authorization](#authorization)
- [Antiforgery settings](#antiforgery-settings)
- [XSS and output encoding](#xss-and-output-encoding)
- [CSP and security headers](#csp-and-security-headers)
- [HTTPS and HSTS](#https-and-hsts)
- [Output caching on pages](#output-caching-on-pages)
- [Razor Pages options](#razor-pages-options)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Page filters

`IPageFilter` and `IAsyncPageFilter` run code around a Razor Page handler. They are like MVC action filters, but cannot be
applied to individual handler methods; they apply to a page or globally.

| Sync (`IPageFilter`) | Async (`IAsyncPageFilter`) | When |
|---|---|---|
| `OnPageHandlerSelected` | `OnPageHandlerSelectionAsync` | After a handler is selected, before model binding |
| `OnPageHandlerExecuting` | `OnPageHandlerExecutionAsync` | Before the handler runs, after model binding |
| `OnPageHandlerExecuted` | (after `await next()`) | After the handler, before the action result |

Implement **either** the sync or the async interface, not both: if both exist only the async methods run. The same rule
applies to overrides on a `PageModel`.

```csharp
public class AuditPageFilter : IAsyncPageFilter
{
    private readonly ILogger<AuditPageFilter> _logger;

    public AuditPageFilter(ILogger<AuditPageFilter> logger)
    {
        _logger = logger;
    }

    public Task OnPageHandlerSelectionAsync(PageHandlerSelectedContext context)
    {
        return Task.CompletedTask;
    }

    public async Task OnPageHandlerExecutionAsync(PageHandlerExecutingContext context, PageHandlerExecutionDelegate next)
    {
        if (context.HttpContext.Request.Headers.ContainsKey("X-Blocked"))
        {
            context.Result = new StatusCodeResult(StatusCodes.Status403Forbidden); // short-circuit

            return;
        }

        _logger.LogInformation("Running {Page}", context.ActionDescriptor.DisplayName);
        await next();
    }
}
```

Registration:

```csharp
// Globally
builder.Services.AddRazorPages().AddMvcOptions(options => options.Filters.Add<AuditPageFilter>());

// One folder, through a convention
builder.Services.AddRazorPages(options =>
{
    options.Conventions.AddFolderApplicationModelConvention("/Movies", model => model.Filters.Add(new AuditPageFilter(/* ... */)));
});
```

Other ways to hook in:

- Override on the page: `public override Task OnPageHandlerSelectionAsync(...)` and `OnPageHandlerExecutionAsync(...)` of
  `PageModel` (no registration needed).
- Subclass `ResultFilterAttribute` and put it on a `PageModel`:

```csharp
public class AddHeaderAttribute : ResultFilterAttribute
{
    private readonly string _name;
    private readonly string _value;

    public AddHeaderAttribute(string name, string value)
    {
        _name = name;
        _value = value;
    }

    public override void OnResultExecuting(ResultExecutingContext context)
    {
        context.HttpContext.Response.Headers[_name] = _value;
    }
}

[AddHeader("X-Page-Group", "reports")]
public class ReportModel : PageModel
{
    public void OnGet()
    {
    }
}
```

- Filters with constructor dependencies: register as above (DI creates the instance), or reference them with
  `ServiceFilterAttribute` or `TypeFilterAttribute`.
- Set `context.Result` to short-circuit; order can be overridden with an `Order` value.
- Filters see the page context (page and model instances); middleware and constructors do not.

## Authorization

Authentication and authorization middleware must be in the pipeline: `UseAuthentication()` (when using an authentication
scheme), then `UseAuthorization()`, after `UseRouting()` and before the endpoints.

### Conventions (startup, no attributes needed)

```csharp
builder.Services.AddRazorPages(options =>
{
    options.Conventions.AuthorizePage("/Contact");
    options.Conventions.AuthorizePage("/Contact", "AtLeast21");        // policy
    options.Conventions.AuthorizeFolder("/Private");
    options.Conventions.AllowAnonymousToPage("/Private/PublicPage");
    options.Conventions.AllowAnonymousToFolder("/Private/PublicPages");
    options.Conventions.AuthorizeAreaPage("Identity", "/Manage/Accounts");
    options.Conventions.AuthorizeAreaFolder("Identity", "/Manage");
});
```

- Paths are the **view engine path**: pages-root-relative, no extension, forward slashes only.
- A convention adds an `AuthorizeFilter` (or `AllowAnonymousFilter`) to the page. Overloads take a policy name.
- Combining: `AuthorizeFolder("/Private").AllowAnonymousToPage("/Private/Public")` works. The reverse
  (`AllowAnonymousToFolder("/Public").AuthorizePage("/Public/Private")`) does **not**: when both filters apply,
  `AllowAnonymousFilter` wins.

### Attributes and endpoints

```csharp
[Authorize]
public class AccountModel : PageModel
{
    public IActionResult OnGet() => Page();
}

[Authorize(Roles = "Admin")]
public class AdminModel : PageModel
{
}

[AllowAnonymous]
public class LoginModel : PageModel
{
}
```

- `[Authorize]` on a `PageModel` is an authorization filter. It cannot be applied to a single handler method.
- Policy-based: `[Authorize(Policy = "AtLeast21")]` after `AddAuthorizationBuilder().AddPolicy(...)` (`.NET 7+`).
- Deny by default: set a fallback policy so unmarked pages require sign-in, then opt out with `[AllowAnonymous]`.

```csharp
builder.Services.AddAuthorizationBuilder()
    .SetFallbackPolicy(new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build());

app.MapRazorPages().RequireAuthorization();
```

- In MVC controllers use `[Authorize]` on the controller or action; the fallback policy above covers unmarked ones.
- In a view, hide UI conditionally with `User.Identity?.IsAuthenticated` or an injected `IAuthorizationService`, but never rely
  on hiding as the access control: the server checks always run.

## Antiforgery settings

Antiforgery is automatic for Razor Pages and for the form tag helper. Tuning (see
[model-binding-forms-validation.md](model-binding-forms-validation.md) for usage):

```csharp
builder.Services.AddAntiforgery(options =>
{
    options.HeaderName = "X-CSRF-TOKEN";
    options.Cookie.Name = "__Host-af";
    options.Cookie.SecurePolicy = CookieSecurePolicy.Always;
});
```

- Razor Pages and `[AutoValidateAntiforgeryToken]` require a token for unsafe methods (not GET, HEAD, OPTIONS, TRACE);
  `[ValidateAntiForgeryToken]` requires it for every method it covers.
- `[IgnoreAntiforgeryToken]` overrides `[ValidateAntiForgeryToken]` and `[AutoValidateAntiforgeryToken]` set above it. Use it
  only for endpoints that do not depend on ambient cookie credentials.
- The antiforgery system marks a response that issues a token `Cache-Control: no-cache` and `Pragma: no-cache`. Do not
  override that, and do not output-cache form pages for anonymous users without understanding the token implications.

## XSS and output encoding

- Razor **HTML-encodes** every `string` expression automatically; do not turn that off.
- `Html.Raw`, `HtmlString` and `IHtmlContent` bypass encoding; `MarkupString` does the same in `.razor`. Use them only on
  trusted content you produced or sanitized. Avoid them with user input; sanitizing HTML is difficult.
- Encoding depends on context. Razor encodes for HTML. For other contexts encode explicitly or avoid the context:

| Context | Safe approach |
|---|---|
| HTML text and quoted attribute values | `@value` |
| JavaScript data | Put data in `data-*` attributes or JSON from `Json.Serialize(...)`; do not concatenate into script text |
| URLs | `Url.Action`, `Url.Page`, `asp-*` tag helpers; check redirects with `Url.IsLocalUrl` or `LocalRedirect` |
| CSS | Do not interpolate user values into styles |
| Anywhere else | Inject `HtmlEncoder`, `JavaScriptEncoder` or `UrlEncoder` and encode explicitly |

- Validate redirect targets from user input: `LocalRedirect(url)` or `Url.IsLocalUrl(url)`. `.NET 10` adds
  `RedirectHttpResult.IsLocalUrl(url)` for minimal API results.
- Resource strings that contain HTML (`IHtmlLocalizer`) are not encoded; keep them developer-controlled.
- Set `HttpOnly` and `Secure` on authentication cookies, and pair encoding with a CSP.

## CSP and security headers

ASP.NET Core adds none of these by default; add them with middleware (or a package) in front of the endpoints.

```csharp
app.Use(async (HttpContext context, RequestDelegate next) =>
{
    IHeaderDictionary headers = context.Response.Headers;
    headers["Content-Security-Policy"] =
        "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'";
    headers["X-Content-Type-Options"] = "nosniff";
    headers["Referrer-Policy"] = "strict-origin-when-cross-origin";
    headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()";

    await next(context);
});
```

| Header | Purpose |
|---|---|
| `Content-Security-Policy` | Restricts script, style and frame sources; the main XSS mitigation |
| `X-Content-Type-Options: nosniff` | Stops MIME sniffing |
| `Referrer-Policy` | Limits referrer leakage |
| `Permissions-Policy` | Disables unneeded browser features |
| `Strict-Transport-Security` | HTTPS only (see below) |

- A strict CSP forbids inline script and style. Prefer external files; for unavoidable inline script, generate a per-request
  nonce, put it in the header (`script-src 'nonce-...'`) and on the element (`<script nonce="@nonce">`).
- The antiforgery system sets `X-Frame-Options: SAMEORIGIN` on pages that emit tokens; `frame-ancestors` in the CSP is the
  modern equivalent.
- Blazor Web Apps need a CSP that allows the framework scripts; see
  [../components/security.md](../components/security.md).

## HTTPS and HSTS

```csharp
if (!app.Environment.IsDevelopment())
{
    app.UseHsts();   // production only
}

app.UseHttpsRedirection();
```

```csharp
builder.Services.AddHsts(options =>
{
    options.MaxAge = TimeSpan.FromDays(365);
    options.IncludeSubDomains = true;
});
```

- HSTS is not applied in development (the template guards it with `IsDevelopment`), because browsers cache the policy.
- Use `Secure` cookies and an HTTPS redirect in production. Behind a reverse proxy configure forwarded headers so redirects
  and absolute links use the public scheme.

## Output caching on pages

Output caching (`.NET 7+`) stores generated responses on the server.

```csharp
builder.Services.AddOutputCache(options =>
{
    options.AddPolicy("Expire20", policy => policy.Expire(TimeSpan.FromSeconds(20)));
});

app.UseRouting();
app.UseAuthentication();
app.UseAuthorization();
app.UseOutputCache();        // after UseRouting, UseCors, UseAuthentication, UseAuthorization
app.MapRazorPages();
```

```csharp
[OutputCache(PolicyName = "Expire20")]
public class IndexModel : PageModel
{
    public void OnGet()
    {
    }
}
```

- Apply `[OutputCache]` to the **page model class** (the docs name the page class, not handler methods). Controller apps
  place it on the action or controller.
- `AddOutputCache` plus `UseOutputCache` only makes caching available; a policy or the attribute switches it on.
- A bare `[OutputCache]` adds the default policy to the endpoint; avoid it where a custom base policy should apply.
- Authentication and authorization middleware must run first, or a response cached for an anonymous visitor can reach a
  signed-in user. Do not cache personalized pages without varying the cache.
- Pages that issue antiforgery tokens should not be cached for shared audiences.
- Defaults: only `200` responses to GET or HEAD are cached; responses that set cookies and responses to authenticated
  requests are not. Entries expire after 60 seconds unless a policy says otherwise. Resource locking limits cache stampedes
  (`SetLocking(false)` turns it off).
- The store is in-process memory, so each server has its own cache and loses it on restart. For a shared cache use
  `AddStackExchangeRedisOutputCache` (not `IDistributedCache`, which lacks the atomic features tagging needs).
- `[ResponseCache]` on a `PageModel` only sets HTTP caching headers for clients and proxies (class level; not handler
  methods); it is separate from the server-side output cache. For UI apps it is rarely beneficial because browsers send
  headers that prevent caching, so prefer output caching.

## Razor Pages options

| Setting | Where | Effect |
|---|---|---|
| `RootDirectory` | `AddRazorPages(o => o.RootDirectory = "/MyPages")` | Pages root (default `/Pages`) |
| `Conventions` | `AddRazorPages(o => o.Conventions...)` | Routes, authorization, filters, model changes |
| `WithRazorPagesAtContentRoot()`, `WithRazorPagesRoot(path)` | Builder extensions | Alternate pages root |
| `AddMvcOptions(o => ...)` | After `AddRazorPages()` | MVC options such as `Filters`, model binding settings |
| `AddRazorOptions(o => ...)` | After `AddRazorPages()` | `RazorViewEngineOptions`, for example `ViewLocationFormats` |
| `AddViewLocalization()` / `AddDataAnnotationsLocalization()` | After `AddRazorPages()` | Localization for views and validation messages |

## Pitfalls

- Implementing both the sync and async page filter interfaces: only the async methods run.
- Applying `[Authorize]` or a filter to a handler method: filters apply to the page, not the handler.
- `AllowAnonymousToFolder` plus `AuthorizePage` on a page inside it: anonymous wins.
- Using `UseAuthorization` before `UseRouting`: policies cannot see the endpoint.
- Output caching before authentication or authorization middleware.
- Concatenating user data into script blocks or URLs by hand.
- Sending a CSP that blocks the app's own inline scripts and not testing it in a report-only header first.

## Sources

- [Filter methods for Razor Pages in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/filter?view=aspnetcore-10.0)
- [Razor Pages authorization conventions in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/security/authorization/conventions?view=aspnetcore-10.0)
- [Razor Pages route and app conventions](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/razor-pages-conventions?view=aspnetcore-10.0)
- [Prevent Cross-Site Request Forgery attacks in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/security/anti-request-forgery?view=aspnetcore-10.0)
- [Prevent Cross-Site Scripting (XSS) in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/security/cross-site-scripting?view=aspnetcore-10.0)
- [Output caching middleware in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/output?view=aspnetcore-10.0)
- [Response caching in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/performance/caching/response?view=aspnetcore-10.0)
- [Enforce HTTPS in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/security/enforcing-ssl?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
