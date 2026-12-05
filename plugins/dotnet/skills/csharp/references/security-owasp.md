# OWASP Top 10 for ASP.NET Core and .NET

Maps each OWASP Top 10:2025 category to concrete ASP.NET Core and .NET controls, with the API names to reach for.
Applies to: C# 1–15, .NET 8–11, ASP.NET Core 8–11

## Contents

- [Edition and scope](#edition-and-scope)
- [Baseline host hardening](#baseline-host-hardening)
- [A01:2025 Broken Access Control](#a012025-broken-access-control)
- [A02:2025 Security Misconfiguration](#a022025-security-misconfiguration)
- [A03:2025 Software Supply Chain Failures](#a032025-software-supply-chain-failures)
- [A04:2025 Cryptographic Failures](#a042025-cryptographic-failures)
- [A05:2025 Injection](#a052025-injection)
- [A06:2025 Insecure Design](#a062025-insecure-design)
- [A07:2025 Authentication Failures](#a072025-authentication-failures)
- [A08:2025 Software or Data Integrity Failures](#a082025-software-or-data-integrity-failures)
- [A09:2025 Security Logging and Alerting Failures](#a092025-security-logging-and-alerting-failures)
- [A10:2025 Mishandling of Exceptional Conditions](#a102025-mishandling-of-exceptional-conditions)
- [Testing the controls](#testing-the-controls)
- [Sources](#sources)

## Edition and scope

- The current edition is **OWASP Top 10:2025**: the project site serves the 2025 list at its canonical address and the 2021
  list is the previous edition. Verify the edition on the project site before quoting a category id.
- Changes from 2021: A01 Broken Access Control stays first and now includes SSRF; Security Misconfiguration moved from fifth
  to second; Cryptographic Failures is A04, Injection A05, Insecure Design A06; Vulnerable and Outdated Components widened
  into A03 Software Supply Chain Failures; A07 to A09 keep their places (A07 and A09 renamed); A10 is new.
- Scope: HTTP, API, host and library layers. Razor views, Razor Pages and Blazor components have their own encoding,
  antiforgery rendering and circuit concerns; use the `razor` skill when it is installed.
- Rules of thumb: [style/security.md](style/security.md). ASP.NET Core feature reference:
  [aspnetcore/security-auth.md](aspnetcore/security-auth.md). Cryptography: [runtime/security-cryptography.md](runtime/security-cryptography.md).
  This file maps risks to those controls. Tests named here are for the user (or the `msbuild` skill's runner); this skill
  never runs build or test commands.

## Baseline host hardening

A starting `Program.cs` that several categories build on; middleware order matters
([aspnetcore/hosting-middleware-routing.md](aspnetcore/hosting-middleware-routing.md#middleware-order)).

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);

builder.WebHost.ConfigureKestrel(static (KestrelServerOptions options) =>
{
    options.AddServerHeader = false;
    options.Limits.MaxRequestBodySize = 1_048_576;      // 1 MiB; raise per endpoint
});
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<GlobalExceptionHandler>();
builder.Services.AddAuthorizationBuilder()
    .SetFallbackPolicy(new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build());
builder.Services.AddRateLimiter(static (RateLimiterOptions options) =>
    options.RejectionStatusCode = StatusCodes.Status429TooManyRequests);   // add named limiters here

WebApplication app = builder.Build();

app.UseExceptionHandler();
if (!app.Environment.IsDevelopment())
{
    app.UseHsts();
}

app.UseHttpsRedirection();
app.Use(static async (HttpContext context, RequestDelegate next) =>
{
    context.Response.Headers["X-Content-Type-Options"] = "nosniff";
    context.Response.Headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'";
    await next(context);
});
app.UseRateLimiter();
app.UseAuthentication();
app.UseAuthorization();
```

- The fallback policy makes every endpoint require an authenticated user; opt out per endpoint with `AllowAnonymous()`.
- The sample CSP suits a JSON API; pages that load scripts or styles need a tailored policy. ASP.NET Core ships no CSP
  middleware: set the header yourself.

## A01:2025 Broken Access Control

Risk: users act outside their permissions (object-level and function-level gaps, forced browsing, CORS mistakes). SSRF
(CWE-918) belongs to this category in 2025.

| Control | API and practice |
|---|---|
| Deny by default | `AddAuthorizationBuilder().SetFallbackPolicy(...)`; explicit `AllowAnonymous()` for public endpoints |
| Policies over roles | `RequireAuthorization("OrdersWrite")` on `MapGroup`; claim or scope policies; constants for names |
| Object-level checks | Load the resource, then `IAuthorizationService.AuthorizeAsync(user, resource, requirement)`; or scope the query: `Where(o => o.OwnerId == userId)` |
| Tenant isolation | EF Core global query filters keyed to the tenant, plus tests that cross tenants |
| No mass assignment | Bind to request DTOs with `required` and `init`, never to persistence entities |
| CORS | `WithOrigins("https://app.example.com")`; never `AllowAnyOrigin()` with credentials; CORS is not authorization |
| Open redirect | `LocalRedirect`, `Url.IsLocalUrl`, `RedirectHttpResult.IsLocalUrl` (`.NET 10`) for return URLs |
| CSRF | Antiforgery for cookie-authenticated state-changing endpoints: `AddAntiforgery`, `UseAntiforgery` (`ASP.NET Core 8+`) |
| Automation limits | `AddRateLimiter` and `RequireRateLimiting` on sensitive and enumerable endpoints |

Resource-based check pattern: [aspnetcore/security-auth.md](aspnetcore/security-auth.md#resource-based-authorization).

SSRF guards for outbound `HttpClient` calls built from user input: accept only allow-listed schemes and hosts; validate the
address actually connected to (defeats DNS rebinding); disable automatic redirects or re-validate each hop.

```csharp
private static readonly IPNetwork[] _blocked =
[
    IPNetwork.Parse("10.0.0.0/8"), IPNetwork.Parse("172.16.0.0/12"), IPNetwork.Parse("192.168.0.0/16"),
    IPNetwork.Parse("169.254.0.0/16"), IPNetwork.Parse("127.0.0.0/8"), IPNetwork.Parse("::1/128"),
    IPNetwork.Parse("fc00::/7"), IPNetwork.Parse("fe80::/10")
];

private static SocketsHttpHandler CreateGuardedHandler()
{
    return new SocketsHttpHandler
    {
        AllowAutoRedirect = false,
        ConnectCallback = static async (SocketsHttpConnectionContext context, CancellationToken cancellationToken) =>
        {
            IPAddress[] addresses = await Dns.GetHostAddressesAsync(context.DnsEndPoint.Host, cancellationToken);
            foreach (IPAddress address in addresses)
            {
                IPAddress candidate = address.IsIPv4MappedToIPv6 ? address.MapToIPv4() : address;
                if (_blocked.Any((IPNetwork network) => network.Contains(candidate)))
                {
                    throw new HttpRequestException("The destination address is not allowed.");
                }
            }

            // Connect to the addresses just validated (Socket.ConnectAsync), dispose the socket on failure,
            // and return new NetworkStream(socket, ownsSocket: true).
            return await ConnectValidatedAsync(addresses, context.DnsEndPoint.Port, cancellationToken);
        }
    };
}
```

- The block list is illustrative: extend it (cloud metadata ranges, carrier-grade NAT, unspecified addresses) and unit-test
  it. Behind an egress proxy, enforce the policy at the proxy too. `ConnectValidatedAsync` is your own small helper.
- Use `System.Net.IPNetwork`; `Microsoft.AspNetCore.HttpOverrides.IPNetwork` is obsolete since `ASP.NET Core 10`.
- Register with `AddHttpClient(...).ConfigurePrimaryHttpMessageHandler(CreateGuardedHandler)`
  ([runtime/networking-http.md](runtime/networking-http.md#ihttpclientfactory)).

## A02:2025 Security Misconfiguration

Risk: insecure defaults, unnecessary features, verbose errors, missing headers, secrets in config, drift between
environments.

| Control | API and practice |
|---|---|
| Environment-aware pipeline | Developer exception page only in `Development`; `UseExceptionHandler` and `UseHsts` elsewhere; never ship `ASPNETCORE_ENVIRONMENT=Development` |
| HTTPS | `UseHttpsRedirection`, `AddHsts`, `UseHsts`; behind a proxy, forwarded headers with `KnownProxies` or `KnownIPNetworks` (`.NET 10`) |
| Security headers | `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`; framing control through CSP `frame-ancestors`; set in middleware |
| Host filtering | `AllowedHosts` set to real host names, not `*`; `AddServerHeader = false` hides the server banner |
| Secrets | `dotnet user-secrets` in development; environment or vault in production; never in `appsettings.json` or the image |
| Surface reduction | No public `MapOpenApi`, Scalar or Swagger UI in production unless authorized; health endpoints expose no detail publicly; remove samples and unused middleware |
| Safe defaults | Cookies `HttpOnly`, `Secure`, `SameSite`; Data Protection keys persisted and encrypted; Kestrel limits set; non-root container user (the SDK default is the rootless `app` user) |
| Config validation | `ValidateDataAnnotations().ValidateOnStart()` so a bad setting fails the deploy, not the first request |
| Drift control | The same configuration in every environment apart from secrets; infrastructure as code; security analyzers as errors (`dotnet_analyzer_diagnostic.category-Security.severity = error`) |

- Forwarded headers: [aspnetcore/hosting-middleware-routing.md](aspnetcore/hosting-middleware-routing.md#forwarded-headers-behind-proxies).
  OpenAPI exposure: [aspnetcore/openapi.md](aspnetcore/openapi.md#serving-securing-and-caching-the-document).
- Detail: [aspnetcore/security-auth.md](aspnetcore/security-auth.md#https-and-hsts), [runtime/hosting-di-configuration.md](runtime/hosting-di-configuration.md#secrets),
  [runtime/deployment-publishing.md](runtime/deployment-publishing.md#container-publishing).

## A03:2025 Software Supply Chain Failures

Risk: vulnerable, malicious or unmaintained dependencies, and compromised build tools or distribution channels.

| Control | Setting or command |
|---|---|
| Vulnerability audit | `<NuGetAudit>true</NuGetAudit>`, `<NuGetAuditMode>all</NuGetAuditMode>`, `<NuGetAuditLevel>moderate</NuGetAuditLevel>`; `NU1901` to `NU1904` as errors in CI |
| Find and fix | `dotnet package list --vulnerable --include-transitive`, `dotnet package list --deprecated`, `dotnet package update --vulnerable` |
| Version control | Central package management (`ManagePackageVersionsCentrally`), lock files (`RestorePackagesWithLockFile`, `dotnet restore --locked-mode`) |
| Source control | `packageSourceMapping` so each package id comes from one intended source (and `<clear />` the default sources) |
| Signed packages | `signatureValidationMode` set to `require` plus `trustedSigners` in `nuget.config` |
| Package age (`.NET 11` SDK) | `dotnet nuget add source ... --min-publish-age-hours 24` delays adoption of brand-new releases |
| Prune the graph | Remove unused references; NU1510 flags references the framework already provides |
| Tools and builds | Committed local tool manifest (`.config/dotnet-tools.json`); `ContinuousIntegrationBuild` and deterministic output in CI |
| SBOM | Generate a software bill of materials in CI (Microsoft sbom-tool or CycloneDX) and store it with the artifact |
| Containers | Official base images, pinned by digest, scanned before push (`ContainerArchiveOutputPath`) |
| CI/CD | Least-privilege tokens, protected branches, third-party actions pinned to a commit, MFA, staged rollouts |

```xml
<configuration>
  <packageSourceMapping>
    <packageSource key="nuget.org"><package pattern="*" /></packageSource>
    <packageSource key="internal"><package pattern="Contoso.*" /></packageSource>
  </packageSourceMapping>
  <config>
    <add key="signatureValidationMode" value="require" />
  </config>
</configuration>
```

- With `require`, a package whose signer is not trusted fails restore (NU3034): add the repository or author signers under
  `trustedSigners`. Verification runs when a package is extracted into the global packages folder, so a warm CI cache
  skips it.
- The most specific mapping pattern wins; keep your internal prefix reserved on the public feed to stop dependency
  confusion.
- Detail: [runtime/sdk-tooling-testing.md](runtime/sdk-tooling-testing.md#nuget-audit-and-package-hygiene), [style/security.md](style/security.md#dependencies-and-analyzers).

## A04:2025 Cryptographic Failures

Risk: missing or weak protection of data in transit and at rest; weak algorithms, keys and randomness.

| Control | API and practice |
|---|---|
| Transport | TLS everywhere; leave `SslProtocols` at the OS default; HSTS; `RequireHttpsMetadata` for OIDC and JWT metadata |
| App secrets and tokens | Data Protection: `AddDataProtection()` with a persisted, encrypted key ring shared across instances |
| Symmetric encryption | `AesGcm` or `ChaCha20Poly1305` with a unique nonce per message; never ECB; never a home-made format |
| Randomness | `RandomNumberGenerator` for tokens, keys and salts; never `Random` or `Guid.NewGuid()` for secrets |
| Passwords | Identity `PasswordHasher<TUser>`, or `Rfc2898DeriveBytes.Pbkdf2` (static) with a modern cost and a per-user salt |
| Comparison | `CryptographicOperations.FixedTimeEquals` for MACs, tokens and hashes |
| Hashing | SHA-256 or better for integrity; no MD5 or SHA-1 for security; no DES, 3DES or RC2 |
| Certificates | `X509CertificateLoader`, not the obsolete `X509Certificate2` constructors |
| Keys and data | Keys in a vault or HSM, rotated, never in source or logs; collect and retain only what is needed; redact sensitive fields in logs |

- Post-quantum algorithms (ML-KEM, ML-DSA, SLH-DSA) exist from `.NET 10`; adopt them per platform support.
- `SecureString` is not a control for new code ([deprecations.md](deprecations.md)).
- Detail: [runtime/security-cryptography.md](runtime/security-cryptography.md), [aspnetcore/security-auth.md](aspnetcore/security-auth.md#data-protection),
  [style/security.md](style/security.md#hashing-and-encryption).

## A05:2025 Injection

Risk: untrusted data interpreted as code or commands (SQL, OS, LDAP, script in a browser, XML entities, regex).

| Sink | Control |
|---|---|
| SQL | EF Core LINQ, or `FromSql($"...")` and `ExecuteSql($"...")` (interpolation becomes parameters); `FromSqlRaw` only with `DbParameter`; ADO.NET and Dapper parameters; never concatenate |
| OS commands | `ProcessStartInfo.ArgumentList`, no shell, allow-listed executables and arguments |
| LDAP, XPath, NoSQL | Parameterized or escaped query builders; allow-listed input |
| Browser output (XSS) | Encode on output: `HtmlEncoder.Default`, `JavaScriptEncoder.Default`, `UrlEncoder.Default`; JSON through the serializer; correct `Content-Type`; CSP; Razor encodes by default (`razor` skill) |
| File paths | `Path.GetFullPath` then check the result still starts with the allowed root; `Path.GetFileName`; treat `IFormFile.FileName` as untrusted and store under `Path.GetRandomFileName()` |
| XML | `XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null }` |
| Headers and logs | Never copy raw CR and LF into headers; structured logging keeps user text out of the template |
| Regex | `[GeneratedRegex]` with `matchTimeoutMilliseconds`, or `RegexOptions.NonBacktracking`, on untrusted input; avoid untrusted patterns (`Regex.Escape`), and when unavoidable cap their length and try `NonBacktracking` before a timed fallback |
| Dynamic code | Never compile, evaluate or build expressions from user text |
| Input validation | `AddValidation()` (minimal APIs, `ASP.NET Core 10`) or `[ApiController]` validation; length limits and allow lists; typed binding |

```csharp
// Safe: EF Core turns the interpolation into a SQL parameter.
List<Order> orders = await db.Orders
    .FromSql($"SELECT * FROM Orders WHERE CustomerId = {customerId}")
    .ToListAsync(cancellationToken);

// Unsafe: string building defeats parameterization.
// db.Orders.FromSqlRaw("SELECT * FROM Orders WHERE CustomerId = '" + customerId + "'");
```

- Validation reduces risk; encoding and parameterization are the real defenses. Do both.
- Detail: [style/security.md](style/security.md#parameterized-queries), [style/security.md](style/security.md#input-validation),
  [aspnetcore/minimal-apis.md](aspnetcore/minimal-apis.md#built-in-validation), [efcore/querying-and-tracking.md](efcore/querying-and-tracking.md).

## A06:2025 Insecure Design

Risk: missing or ineffective controls by design (no threat model, abusable business flows, no limits).

- Threat-model new features before building (assets, trust boundaries, abuse cases) and turn abuse cases into tests.
- Enforce business limits in the domain model, not only the UI: quantities, amounts, per-user and per-tenant quotas.
- Resource limits: `AddRateLimiter`, request size (`[RequestSizeLimit]`, Kestrel `MaxRequestBodySize`, `FormOptions`),
  `AddRequestTimeouts`, pagination caps, bounded result sets
  ([aspnetcore/performance-caching-rate-limiting.md](aspnetcore/performance-caching-rate-limiting.md#rate-limiting),
  [request timeouts](aspnetcore/performance-caching-rate-limiting.md#request-timeouts)).
- Typed request and response contracts (DTOs with `required`), validated at the boundary; idempotency keys for
  payment-like operations; server-held state for multi-step flows; re-authentication for sensitive actions.
- Separate tenants and privileges by construction (query filters, separate stores for high-risk data).
- Prefer proven building blocks (Identity, Data Protection, the OIDC handler) over custom schemes; fail closed by default.

## A07:2025 Authentication Failures

Risk: weak credentials, credential stuffing, broken session handling, token misuse.

| Control | API and practice |
|---|---|
| Do not build your own | ASP.NET Core Identity, an OIDC provider, or `MapIdentityApi`; passkeys (WebAuthn) in Identity from `.NET 10` |
| Credential policy | `IdentityOptions.Password`, `Lockout.MaxFailedAccessAttempts`, `SignIn.RequireConfirmedAccount`, `User.RequireUniqueEmail` |
| MFA | Identity two-factor and authenticator apps; step-up for sensitive actions |
| Brute force | Per-user and per-IP rate limits on login, register and token endpoints; lockout; uniform error messages |
| Cookies | `Cookie.HttpOnly = true`, `CookieSecurePolicy.Always`, `SameSite` `Lax` or `Strict`, bounded `ExpireTimeSpan` (`ConfigureApplicationCookie`) |
| JWT bearer | Validate issuer, audience, lifetime and signing key (on by default with `Authority`); `RequireHttpsMetadata`; short access tokens, rotated refresh tokens |
| Sessions | `SignInAsync` issues a fresh cookie; sign-out invalidates server-side state; Data Protection key ring shared |
| Reset and invite tokens | Data Protection token providers with short lifetimes; single use |

```csharp
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(static (JwtBearerOptions options) =>
    {
        options.Authority = "https://login.example.com";   // issuer, signing keys and metadata come from here
        options.Audience = "orders-api";
        options.RequireHttpsMetadata = true;
        options.TokenValidationParameters.ClockSkew = TimeSpan.FromMinutes(1);
    });
```

- Never set `ValidateIssuer`, `ValidateAudience`, `ValidateLifetime` or `ValidateIssuerSigningKey` to `false` to make a
  token work; fix the configuration.
- `ASP.NET Core 10`: cookie authentication returns 401 or 403 instead of redirects for known API endpoints.
  `ASP.NET Core 11`: passkey sign-in enforces email or phone confirmation and lockout; OpenID Connect `max_age` validates
  `auth_time`; Identity lockout honors a registered `TimeProvider`.
- Detail: [aspnetcore/security-auth.md](aspnetcore/security-auth.md#jwt-bearer), [aspnetcore/security-auth.md](aspnetcore/security-auth.md#cookies),
  [aspnetcore/security-auth.md](aspnetcore/security-auth.md#identity-api-endpoints-and-passkeys), [style/security.md](style/security.md#authentication-and-authorization).

## A08:2025 Software or Data Integrity Failures

Risk: trusting code, data or updates without verifying integrity (unsafe deserialization, unsigned artifacts, tamperable
client state).

| Control | API and practice |
|---|---|
| Unsafe deserializers | No `BinaryFormatter` (removed in `.NET 9`), `NetDataContractSerializer`, `SoapFormatter` or `LosFormatter`; Newtonsoft `TypeNameHandling` stays `None` |
| Polymorphic JSON | `System.Text.Json` with an explicit `[JsonDerivedType]` allow list; never type names read from the payload |
| Strict parsing | `UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow`, the strict preset (`JsonSerializerOptions.Strict`, `.NET 10`), size and depth limits |
| Tamper-evident values | Data Protection (`IDataProtector`) for links and state; fully validated signed JWTs |
| Webhooks and callbacks | HMAC over the raw body plus a timestamp: `HMACSHA256.HashData`, compare with `CryptographicOperations.FixedTimeEquals`, reject replays |
| Client state | Never trust hidden fields, cookies or client-computed prices; the server is authoritative; antiforgery for cookie flows |
| Artifacts and updates | Package signature validation and lock files (A03), signed builds, hash checks on downloaded binaries, provenance from CI |
| Browser assets | Subresource Integrity (`integrity` attribute) for CDN scripts and styles, or self-host |
| Plug-ins | Load assemblies only from trusted, verified locations; an `AssemblyLoadContext` is not a sandbox |

- Signature check: `CryptographicOperations.FixedTimeEquals(HMACSHA256.HashData(secret, body), signature)`.
- Detail: [style/security.md](style/security.md#serialization-and-untrusted-data), [runtime/json-serialization.md](runtime/json-serialization.md#polymorphism),
  [runtime/json-serialization.md](runtime/json-serialization.md#strict-mode-and-untrusted-input), [runtime/security-cryptography.md](runtime/security-cryptography.md#hashing-and-hmac).

## A09:2025 Security Logging and Alerting Failures

Risk: attacks go unseen because security events are not logged, logs are tampered with or leak data, or nothing alerts on
them. Logging without alerting has little value.

| Control | API and practice |
|---|---|
| Log security events | Authentication success and failure, access denied, validation failures, administrative changes, rate-limit rejections; `[LoggerMessage]` methods with stable event ids |
| Audit trail | Who, what, when, from where, outcome; an append-only store separate from application logs |
| No sensitive data | Redaction (`AddRedaction`, `EnableRedaction`, classification attributes); `HttpLoggingFields` without bodies; `RedactLoggedHeaders` on `HttpClient` logging |
| Log injection | Structured templates; never concatenate user text into the template; neutralize CR and LF in free text |
| Correlation | `Activity` trace id on every log; request id scope; user id, never credentials |
| Metrics for alerts | Built-in ASP.NET Core and Identity metrics (`.NET 10`), custom `Meter` counters for failed logins and denied requests; export with OpenTelemetry |
| Alerting | Alert rules in the monitoring backend on spikes of 401, 403, 429 and 5xx, lockouts and admin actions; test that they fire |
| Integrity and retention | Central aggregation, restricted write access, a retention policy |

- Assert that a security event is logged with a fake logger ([testing-recipes.md](testing-recipes.md#g-logging-assertions-with-fakelogger)).
  Redaction is a safety net; keep secrets out of log arguments in the first place.
- Detail: [runtime/logging-diagnostics-telemetry.md](runtime/logging-diagnostics-telemetry.md), [aspnetcore/errors-problem-details-health.md](aspnetcore/errors-problem-details-health.md#http-logging),
  [style/security.md](style/security.md#logging).

## A10:2025 Mishandling of Exceptional Conditions

Risk: unanticipated errors cause crashes, information leaks, inconsistent state or fail-open behavior.

| Control | API and practice |
|---|---|
| One global handler | `UseExceptionHandler()` with `AddExceptionHandler<T>()` (`IExceptionHandler`) and `AddProblemDetails()`; `UseStatusCodePages()` for bare status codes |
| No leaked internals | Production `ProblemDetails` carries a generic title and a `traceId`, never stack traces, SQL or type names |
| Fail closed | An exception inside authorization, validation or a policy check denies the request; a handler that catches an error must not call `context.Succeed` |
| Anticipate | Guard clauses first (`ArgumentNullException.ThrowIfNull`), nullable reference types on, specific `catch` types, `when` filters |
| Atomic changes | Database transactions with rollback on failure (`SaveChangesAsync` is atomic per call); compensate across services |
| Limits | Rate limits, quotas, request timeouts, `CancellationToken` on every await, bounded retries (disable retries for non-idempotent calls) |
| Background work and logs | `BackgroundServiceExceptionBehavior`; handle exceptions inside `ExecuteAsync`; log each failure once at the boundary with the exception object and alert on error rates |

- `.NET 11`: `IHost.RunAsync` and `StopAsync` now throw when a `BackgroundService` fails with the default `StopHost`
  behavior, so the process exits with a failure code; DI scope disposal attempts every service and aggregates exceptions
  ([migration/dotnet-upgrades.md](migration/dotnet-upgrades.md)).
- Fire-and-forget tasks and `async void` lose exceptions; own them explicitly
  ([language/async-and-iterators.md](language/async-and-iterators.md#async-void-and-fire-and-forget)).
- Detail: [aspnetcore/errors-problem-details-health.md](aspnetcore/errors-problem-details-health.md), [language/statements-and-exceptions.md](language/statements-and-exceptions.md#exceptions),
  [style/code-quality.md](style/code-quality.md#error-handling).

## Testing the controls

- Negative authorization tests per endpoint: anonymous gets 401, the wrong user or role gets 403, another tenant's id gets
  404 or 403 ([aspnetcore/testing.md](aspnetcore/testing.md#test-authentication)); assert security headers, cookie flags
  and the `ProblemDetails` shape ([testing-recipes.md](testing-recipes.md#d-aspnet-core-integration-test)).
- Unit-test validators, the SSRF block list, path checks and signature checks with hostile inputs.
- Fail the build on audit warnings (A03) and enable the security analyzer category as errors
  ([runtime/sdk-tooling-testing.md](runtime/sdk-tooling-testing.md#analyzers-and-code-style), [diagnostics/analyzers-ca-ide.md](diagnostics/analyzers-ca-ide.md)).
  Pull-request checklist: [review-checklist.md](review-checklist.md#security).

## Sources

- [OWASP Top 10:2025](https://top10.owasp.org/2025/)
- [OWASP Top 10:2025 introduction](https://top10.owasp.org/2025/0x00_2025-Introduction)
- [A01:2025 Broken Access Control](https://top10.owasp.org/2025/A01_2025-Broken_Access_Control)
- [A03:2025 Software Supply Chain Failures](https://top10.owasp.org/2025/A03_2025-Software_Supply_Chain_Failures)
- [A10:2025 Mishandling of Exceptional Conditions](https://top10.owasp.org/2025/A10_2025-Mishandling_of_Exceptional_Conditions)
- [ASP.NET Core security and identity](https://learn.microsoft.com/en-us/aspnet/core/security/)
- [Prevent Cross-Site Request Forgery (XSRF/CSRF) attacks](https://learn.microsoft.com/en-us/aspnet/core/security/anti-request-forgery)
- [Handle errors in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/error-handling)
- [Auditing package dependencies for security vulnerabilities](https://learn.microsoft.com/en-us/nuget/concepts/auditing-packages)
- [Package source mapping](https://learn.microsoft.com/en-us/nuget/consume-packages/package-source-mapping)
- [Manage package trust boundaries (signed packages)](https://learn.microsoft.com/en-us/nuget/consume-packages/installing-signed-packages)
- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [Secure coding guidelines for .NET](https://learn.microsoft.com/en-us/dotnet/standard/security/secure-coding-guidelines)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
