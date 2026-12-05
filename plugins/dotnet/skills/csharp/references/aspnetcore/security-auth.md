# Security: Authentication, Authorization, CORS, Antiforgery, Data Protection

Authentication schemes, authorization policies, Identity API endpoints, CORS, antiforgery, Data Protection, HTTPS and secrets for ASP.NET Core APIs.
Applies to: ASP.NET Core 6–11 (Razor-based Identity UI is out of scope; use the `razor` skill)

## Contents

- [Pipeline basics](#pipeline-basics)
- [JWT bearer](#jwt-bearer)
- [Cookies](#cookies)
- [OpenID Connect](#openid-connect)
- [Authorization policies](#authorization-policies)
- [Resource-based authorization](#resource-based-authorization)
- [Identity API endpoints and passkeys](#identity-api-endpoints-and-passkeys)
- [CORS](#cors)
- [Antiforgery](#antiforgery)
- [Data Protection](#data-protection)
- [HTTPS and HSTS](#https-and-hsts)
- [Secrets and BFF](#secrets-and-bff)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Pipeline basics

```csharp
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme).AddJwtBearer();
builder.Services.AddAuthorizationBuilder()
    .SetFallbackPolicy(new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build());   // secure by default

WebApplication app = builder.Build();
app.UseCors();
app.UseAuthentication();    // who is the caller
app.UseAuthorization();     // may the caller do this
```

- Authentication builds `HttpContext.User`; authorization decides using endpoint metadata. `UseCors` goes before both.
  `WebApplication` adds `UseAuthentication` and `UseAuthorization` automatically when services are registered, but call
  them explicitly once `UseCors` (or any ordering concern) is in play ([hosting-middleware-routing.md](hosting-middleware-routing.md#middleware-order)).
- Authentication does not reject anonymous requests; only authorization does. Without a fallback policy an endpoint
  with no `[Authorize]`/`RequireAuthorization()` is public. Set a fallback policy and opt endpoints out with
  `AllowAnonymous()`.
- Short-circuited endpoints (`ShortCircuit()`) skip auth and CORS and throw when authorization metadata is present.
- Never put authorization logic only in the client or in route constraints.

## JWT bearer

```csharp
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options =>
    {
        options.Authority = "https://login.example.com/";
        options.Audience = "orders-api";
        options.MapInboundClaims = false;                 // keep "sub", "role" as issued (.NET 8+ JsonWebToken handler)
        options.TokenValidationParameters.ValidateAudience = true;
        options.TokenValidationParameters.ValidateLifetime = true;
        options.TokenValidationParameters.ClockSkew = TimeSpan.FromSeconds(30);
    });
```

- An unset `Audience` does not turn audience checks off: `ValidateAudience` stays `true` with no valid audience, so
  every token fails with `IDX10208` (`ValidAudience is null or whitespace and ValidAudiences is null`). Set `Audience`
  (copied to `ValidAudience`) or `TokenValidationParameters.ValidAudiences`.
- Prefer `Authority` (metadata and key rotation) over a static signing key. Keep `RequireHttpsMetadata` at its default
  `true`. Never disable issuer, audience, lifetime or signature validation to "get it working".
- Validate scopes or roles with authorization policies, not by inspecting claims in handlers.
- For SignalR and WebSockets the token arrives in the `access_token` query string; read it in
  `JwtBearerEvents.OnMessageReceived` for hub paths only ([realtime-signalr-grpc.md](realtime-signalr-grpc.md#signalr-authentication)).
- Development tokens: `dotnet user-jwts create` (`.NET 7+`; `.NET 11` adds `--file app.cs` for file-based apps).
  They are for local use only.
- Issuing tokens is an identity-provider job (Entra ID, Keycloak, Duende IdentityServer, OpenIddict); do not hand-roll
  token issuance.

## Cookies

```csharp
builder.Services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme)
    .AddCookie(options =>
    {
        options.Cookie.HttpOnly = true;
        options.Cookie.SecurePolicy = CookieSecurePolicy.Always;
        options.Cookie.SameSite = SameSiteMode.Lax;
        options.SlidingExpiration = true;
        options.ExpireTimeSpan = TimeSpan.FromHours(8);
    });
```

- `ASP.NET Core 10+`: for known API endpoints, cookie authentication returns 401 or 403 instead of redirecting to the
  login page. API endpoints are recognized through `IApiEndpointMetadata`, applied to `[ApiController]` endpoints, minimal
  endpoints that read or write JSON, endpoints returning `TypedResults`, and SignalR endpoints. Restore redirects only
  for browser-navigation endpoints, by setting `Events.OnRedirectToLogin` and `Events.OnRedirectToAccessDenied` to redirect.
- Cookie-authenticated endpoints that accept state-changing browser requests need CSRF protection ([antiforgery](#antiforgery))
  and a deliberate `SameSite` choice.
- Do not put secrets or PII in the cookie payload; it is encrypted with Data Protection keys ([below](#data-protection)).

## OpenID Connect

```csharp
builder.Services.AddAuthentication(options =>
    {
        options.DefaultScheme = CookieAuthenticationDefaults.AuthenticationScheme;
        options.DefaultChallengeScheme = OpenIdConnectDefaults.AuthenticationScheme;
    })
    .AddCookie()
    .AddOpenIdConnect(options =>
    {
        options.Authority = "https://login.example.com/";
        options.ClientId = builder.Configuration["Oidc:ClientId"];
        options.ClientSecret = builder.Configuration["Oidc:ClientSecret"];   // from a secret store
        options.ResponseType = "code";                                        // authorization code with PKCE
        options.SaveTokens = true;
        options.MapInboundClaims = false;
    });
```

- Use the authorization code flow with PKCE (default). Avoid implicit and hybrid flows.
- `ASP.NET Core 9+`: Pushed Authorization Requests supported by the OIDC handler. `ASP.NET Core 11`: `max_age`
  validates `auth_time`.
- Multiple schemes: name each, choose per endpoint with `[Authorize(AuthenticationSchemes = "...")]`, or use a policy
  scheme with a `ForwardDefaultSelector` to route by request shape (for example bearer header vs cookie).
- For browser SPAs prefer the BFF pattern ([below](#secrets-and-bff)) over holding tokens in JavaScript.

## Authorization policies

```csharp
builder.Services.AddAuthorizationBuilder()                 // .NET 7+
    .AddPolicy("Admin", policy => policy.RequireRole("Admin"))
    .AddPolicy("OrdersWrite", policy => policy.RequireAssertion(context => HasScope(context.User, "orders.write")))
    .AddPolicy("Over18", policy => policy.AddRequirements(new MinimumAgeRequirement(18)));

// Entra "scp" is one space-separated string; split every scope claim, whether there is one or several.
static bool HasScope(ClaimsPrincipal user, string scope) =>
    user.FindAll(claim => claim.Type is "scope" or "scp")
        .SelectMany(claim => claim.Value.Split(' ', StringSplitOptions.RemoveEmptyEntries))
        .Contains(scope, StringComparer.Ordinal);

builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton<IAuthorizationHandler, MinimumAgeHandler>();

public sealed class MinimumAgeRequirement(int minimumAge) : IAuthorizationRequirement
{
    public int MinimumAge { get; } = minimumAge;
}

public sealed class MinimumAgeHandler(TimeProvider timeProvider) : AuthorizationHandler<MinimumAgeRequirement>
{
    protected override Task HandleRequirementAsync(AuthorizationHandlerContext context, MinimumAgeRequirement requirement)
    {
        string? birthDate = context.User.FindFirst("birthdate")?.Value;
        DateOnly today = DateOnly.FromDateTime(timeProvider.GetUtcNow().UtcDateTime);
        if (DateOnly.TryParse(birthDate, out DateOnly born) && today.AddYears(-requirement.MinimumAge) >= born)
        {
            context.Succeed(requirement);
        }

        return Task.CompletedTask;
    }
}

RouteGroupBuilder orders = app.MapGroup("/orders").RequireAuthorization("OrdersWrite");
orders.MapGet("/public", ListPublicAsync).AllowAnonymous();
```

- Entra's `scp` claim is one space-separated string, and `RequireClaim("scp", "orders.write")` compares the whole value,
  so it fails for a token carrying `"orders.read orders.write"`. Split the value as above, for `scope` claims too. The claim types assume `MapInboundClaims = false`; with mapping
  on, `scp` arrives as `http://schemas.microsoft.com/identity/claims/scope`.
- All requirements in a policy must succeed; within one requirement any handler may succeed. Call `context.Fail()` only
  to veto; not calling `Succeed` is already a failure.
- `[Authorize]`/`RequireAuthorization()` on groups and endpoints; `[AllowAnonymous]` overrides. The ASP0026 analyzer
  (`.NET 9`) warns when `[Authorize]` is overridden by an `[AllowAnonymous]` from farther away.
- `ASP.NET Core 8+`: implement `IAuthorizationRequirementData` on an attribute to get parameterized policies without a
  custom `IAuthorizationPolicyProvider`. `ASP.NET Core 11`: `IAuthorizeData`, `AuthorizationPolicy` and
  `IAuthorizationRequirementData` are applied consistently across MVC, SignalR hubs and components.
- Prefer policy names as constants and scope/claim-based policies over hard-coded roles in business code.
- Inject `TimeProvider` rather than reading `DateTime.UtcNow` in handlers you intend to test ([testing.md](testing.md)).

## Resource-based authorization

When the decision depends on the loaded resource, call `IAuthorizationService` inside the handler after loading it.

```csharp
app.MapPut("/documents/{id:int}", async (int id, UpdateDocument body, ClaimsPrincipal user,
    IAuthorizationService authorization, IDocumentStore store, CancellationToken cancellationToken) =>
{
    Document? document = await store.FindAsync(id, cancellationToken);
    if (document is null)
    {
        return Results.NotFound();
    }

    AuthorizationResult result = await authorization.AuthorizeAsync(user, document, "DocumentOwner");
    if (!result.Succeeded)
    {
        return Results.Forbid();
    }

    await store.UpdateAsync(document with { Title = body.Title }, cancellationToken);
    return Results.NoContent();
});
```

Return 404 instead of 403 when revealing existence is itself a leak. Register the matching
`AuthorizationHandler<TRequirement, TResource>`.

## Identity API endpoints and passkeys

`ASP.NET Core 8+`: `MapIdentityApi<TUser>()` adds JSON endpoints (`/register`, `/login`, `/refresh`, `/manage/...`) for
SPAs and non-browser clients instead of the Razor-based Identity UI.

```csharp
builder.Services.AddIdentityApiEndpoints<AppUser>().AddEntityFrameworkStores<AppDbContext>();
builder.Services.AddAuthorization();
// ...
app.MapGroup("/account").MapIdentityApi<AppUser>();
```

- `/login` returns an opaque bearer token pair (not a JWT) by default, or sets a cookie with `?useCookies=true`. The tokens
  are meant for your own first-party clients; use a real identity provider when other services must validate tokens.
- Configure password rules, lockout and email confirmation through `IdentityOptions`; enable account confirmation
  before exposing `/register` publicly, and rate limit these endpoints ([performance-caching-rate-limiting.md](performance-caching-rate-limiting.md#rate-limiting)).
- `ASP.NET Core 10+`: ASP.NET Core Identity supports passkeys (WebAuthn/FIDO2) for sign-in; the Blazor Web App template
  includes passkey management. `ASP.NET Core 11`: passkey sign-in enforces email/phone confirmation and lockout,
  authenticator display names are inferred from the AAGUID (extend through `PasskeyAuthenticators`), and Identity uses
  `TimeProvider` so tests can inject a fake clock.
- `ASP.NET Core 10+`: Identity emits metrics under the `Microsoft.AspNetCore.Identity` meter (user create/update/delete
  duration, sign-ins, password-check attempts, token generation).
- `.NET 11` ships the experimental `Microsoft.AspNetCore.Authentication.DeviceBoundSessions` package (device-bound
  session credentials); treat it as experimental.

## CORS

```csharp
builder.Services.AddCors(options =>
{
    options.AddPolicy("Spa", policy => policy
        .WithOrigins("https://app.example.com")
        .WithMethods("GET", "POST", "PUT", "DELETE")
        .WithHeaders("Content-Type", "Authorization")
        .WithExposedHeaders("X-Request-Id")
        .SetPreflightMaxAge(TimeSpan.FromMinutes(10)));
});

app.UseCors();                                       // before UseAuthentication
app.MapGroup("/api").RequireCors("Spa");
```

- Origins are exact scheme+host+port. `WithOrigins("*")`/`AllowAnyOrigin()` is acceptable only for truly public,
  credential-free APIs.
- `AllowCredentials()` cannot be combined with `AllowAnyOrigin()` (a wildcard origin never works with credentials);
  list explicit origins. Wildcard subdomains need `SetIsOriginAllowedToAllowWildcardSubdomains()` and are risky.
- No CORS policy is needed for same-origin callers: a page served from the API's own origin, a same-origin reverse
  proxy in front of the API, and server-side callers (services, BFF backends) never trigger the browser's CORS check.
  Add a policy only for browser origins that differ in scheme, host or port.
- CORS is enforced by browsers, not servers; it is not authentication. Preflight (`OPTIONS`) requests carry no
  credentials, so keep the CORS middleware before authentication and do not require auth on preflight.
- Place `UseCors` before response caching and output caching so cached responses keep CORS headers; with
  `UseStaticFiles`, order follows the CORS documentation.
- Endpoints using `ShortCircuit()` cannot carry CORS metadata (it throws).

## Antiforgery

`ASP.NET Core 8+`: antiforgery middleware for minimal APIs, controllers and forms.

```csharp
builder.Services.AddAntiforgery(options => options.HeaderName = "X-CSRF-TOKEN");
// ...
app.UseAuthentication();
app.UseAuthorization();
app.UseAntiforgery();          // after authn and authz

app.MapGet("/antiforgery", (IAntiforgery antiforgery, HttpContext context) =>
{
    AntiforgeryTokenSet tokens = antiforgery.GetAndStoreTokens(context);
    return TypedResults.Ok(new { token = tokens.RequestToken });
});
```

- The middleware does not short-circuit. It validates only when endpoint metadata requires it (endpoints binding `[FromForm]`
  or `IFormFile`, or `[ValidateAntiForgeryToken]`/`[AutoValidateAntiforgeryToken]` on MVC) and the method is not `GET`,
  `HEAD`, `OPTIONS` or `TRACE`.
- Bearer-token APIs are not CSRF-prone; opt them out with `.DisableAntiforgery()`. Cookie-authenticated, state-changing
  endpoints need tokens; for a JavaScript client send the request token in the configured header.
- Keep cookie `SameSite` at `Lax` or `Strict`; antiforgery is defense in depth, not a replacement.
- Antiforgery protects forms rendered by the app; Razor tag-helper token rendering belongs to the `razor` skill.

## Data Protection

Data Protection encrypts auth cookies, antiforgery tokens, TempData and Identity tokens. The key ring must be shared and
persisted when more than one instance runs, or after restarts in containers.

```csharp
builder.Services.AddDataProtection()
    .SetApplicationName("orders-api")                            // same value on every instance
    .PersistKeysToFileSystem(new DirectoryInfo("/var/keys"))     // or Redis, Azure Blob, EF Core
    .ProtectKeysWithCertificate(certificate)                     // encrypt keys at rest
    .SetDefaultKeyLifetime(TimeSpan.FromDays(90));
```

- Defaults are fine for a single machine with a persistent profile. In containers and clusters the default key ring is
  ephemeral: cookies and tokens become invalid on every restart and differ between instances. Always configure shared
  storage (`PersistKeysToStackExchangeRedis`, `PersistKeysToAzureBlobStorage`, `PersistKeysToDbContext<T>`, file share)
  plus key protection (certificate or Key Vault).
- Share the application name and key ring between services that must read each other's protected payloads.
- `ASP.NET Core 9+`: `IDeletableKeyManager.DeleteKeys(predicate)` can delete expired keys; deleting a key makes data
  protected with it permanently unreadable, so delete only old keys you are sure are unused.
- Rotate by letting keys expire; never copy production key rings to development machines.

## HTTPS and HSTS

```csharp
if (!app.Environment.IsDevelopment())
{
    app.UseHsts();                 // Strict-Transport-Security; never in Development
}

app.UseHttpsRedirection();
```

- `UseHttpsRedirection` needs to know the HTTPS port (`ASPNETCORE_HTTPS_PORT`, `HTTPS_PORT`, or a discoverable Kestrel
  HTTPS endpoint). Behind a TLS-terminating proxy, forward the scheme with forwarded headers and let the proxy handle
  redirection ([hosting-middleware-routing.md](hosting-middleware-routing.md#forwarded-headers-behind-proxies)).
- HSTS is cached by browsers (default `max-age` 30 days); raise it and add `includeSubDomains`/preload only when every
  subdomain serves HTTPS.
- Development certificate: `dotnet dev-certs https --trust` (Linux trust support needs the `.NET 9` SDK or later and covers Ubuntu and Fedora officially; inside WSL, recent SDKs also trust the certificate on the Windows host, which the `.NET 11` release notes list as new).
- `ASP.NET Core 11`: Kestrel exposes the TLS channel-binding token through `ITlsConnectionFeature.TryGetChannelBindingBytes`
  so apps can defend against relay attacks.

## Secrets and BFF

- Development: `dotnet user-secrets`. Production: environment variables from a secret store, Key Vault, or mounted
  secrets; never commit secrets, never put them in `appsettings.json`. Rules: [../style/security.md](../style/security.md).
- Browser SPA with an OIDC provider: use a backend-for-frontend. The API host owns the OIDC flow, keeps tokens
  server-side, issues a `HttpOnly`, `SameSite` cookie to the SPA and proxies API calls (YARP or a BFF library such as
  Duende BFF, third party). The SPA never sees an access token.
- Open redirects: validate return URLs with `Url.IsLocalUrl` or `RedirectHttpResult.IsLocalUrl` (`.NET 10`) before
  redirecting.

## Performance

- Authorization handlers run on every request to a protected endpoint. Keep them synchronous and in-memory (claims,
  cached lookups); do not query a database per request. Load permissions at sign-in into claims, or cache by user.
- Use `Authority` with the default metadata handling so signing keys are cached and refreshed on rotation instead of
  fetched per request.
- Antiforgery validates only endpoints whose metadata requires it and only for state-changing methods, so API endpoints
  that use bearer tokens (with `DisableAntiforgery()`) pay nothing for it.
- Serve health probes and other anonymous high-volume paths with `ShortCircuit()` so they skip authentication,
  authorization and CORS (it cannot be combined with `[Authorize]` or CORS metadata).
- Share one persisted Data Protection key ring across instances; an ephemeral ring forces re-authentication and
  re-issued tokens after each restart.
- Cache OIDC/JWT-derived claims transformations (`IClaimsTransformation` runs on every authenticate call) rather than
  recomputing expensive claims each time.
- Rate limit credential endpoints (login, register, token refresh) to protect the password hasher, which is deliberately
  expensive ([performance-caching-rate-limiting.md](performance-caching-rate-limiting.md#rate-limiting)).

## Pitfalls

- `UseAuthorization` before `UseAuthentication`, or `UseCors` after them, silently breaks preflight and bearer flows.
- A policy that always succeeds on missing claims (for example `RequireAssertion` returning true when the claim is
  absent) is an authorization bypass.
- Files served by `UseStaticFiles` placed before authentication are public; authorization applies to endpoints only.
- Sharing one signing key or Data Protection key ring across environments lets a development token reach production.
- Logging `Authorization` headers or tokens: see [errors-problem-details-health.md](errors-problem-details-health.md#http-logging).

## Sources

- [ASP.NET Core security overview](https://learn.microsoft.com/en-us/aspnet/core/security/)
- [Policy-based authorization](https://learn.microsoft.com/en-us/aspnet/core/security/authorization/policies)
- [Resource-based authorization](https://learn.microsoft.com/en-us/aspnet/core/security/authorization/resourcebased)
- [Enable CORS](https://learn.microsoft.com/en-us/aspnet/core/security/cors)
- [Prevent Cross-Site Request Forgery (XSRF/CSRF)](https://learn.microsoft.com/en-us/aspnet/core/security/anti-request-forgery)
- [ASP.NET Core Data Protection](https://learn.microsoft.com/en-us/aspnet/core/security/data-protection/introduction)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [Access token claims reference (scp: a space-separated list of scopes)](https://learn.microsoft.com/en-us/entra/identity-platform/access-token-claims-reference)
- [JwtBearerPostConfigureOptions source (Audience to ValidAudience)](https://github.com/dotnet/aspnetcore/blob/main/src/Security/Authentication/JwtBearer/src/JwtBearerPostConfigureOptions.cs)
- [IdentityModel inbound claim type map source (scp)](https://github.com/AzureAD/azure-activedirectory-identitymodel-extensions-for-dotnet/blob/dev/src/Microsoft.IdentityModel.JsonWebTokens/ClaimTypeMapping.cs)
- [IdentityModel audience validation source (IDX10208)](https://github.com/AzureAD/azure-activedirectory-identitymodel-extensions-for-dotnet/blob/dev/src/Microsoft.IdentityModel.Tokens/Validators.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
