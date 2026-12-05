# C# Secure Coding

Short, practical rules for identifiers, queries, secrets, logging, input validation, cryptography and transport in
.NET code.

Applies to: C# 12+ / .NET 8+. Some APIs name a later version; check the project's target framework first.

## Contents

- [Rules at a glance](#rules-at-a-glance)
- [Identifiers](#identifiers)
- [Parameterized queries](#parameterized-queries)
- [Secrets](#secrets)
- [Logging](#logging)
- [Input validation](#input-validation)
- [Authentication and authorization](#authentication-and-authorization)
- [Randomness and secret comparison](#randomness-and-secret-comparison)
- [Hashing and encryption](#hashing-and-encryption)
- [Transport](#transport)
- [Serialization and untrusted data](#serialization-and-untrusted-data)
- [Dependencies and analyzers](#dependencies-and-analyzers)
- [Sources](#sources)

## Rules at a glance

| Area | Rule |
|---|---|
| Identifiers | use unpredictable UUIDs for externally visible ids; still authorize every access |
| SQL | parameters only; never concatenate or interpolate values into SQL text |
| Secrets | never in source or committed config; use a secret store, user secrets or environment variables |
| Logging | never log secrets or personal data; log security events with ids, not content |
| Input | validate at the boundary: type, length, range, format, allow-list |
| Randomness | `RandomNumberGenerator`, never `Random`, for anything security related |
| Comparison | `CryptographicOperations.FixedTimeEquals` for secrets, MACs and tokens |
| Crypto | use platform primitives and vetted libraries; never invent an algorithm or a protocol |

## Identifiers

- Use UUIDs (`Guid`) rather than sequential integers for entity identifiers that leave the system (URLs, API
  payloads). Sequential ids invite enumeration.
- `Guid.NewGuid()` is random and reveals nothing. `Guid.CreateVersion7()` (.NET 9+) is time-ordered, which helps
  index locality but exposes the creation time; prefer v4 for public tokens and v7 for internal keys.
- An unguessable id is not authorization. Check that the caller may access that specific record on every request
  (guards against insecure direct object references).
- Never use an identifier as a secret, and never derive one from user data.

## Parameterized queries

Pass values as parameters. Never build SQL by concatenation or string interpolation, in any data-access library.

```csharp
// Correct: ADO.NET parameters
await using DbCommand command = connection.CreateCommand();
command.CommandText = "SELECT id, name FROM customers WHERE id = @id";
DbParameter parameter = command.CreateParameter();
parameter.ParameterName = "id";
parameter.Value = customerId;
command.Parameters.Add(parameter);

// Incorrect: injectable
command.CommandText = $"SELECT id, name FROM customers WHERE id = '{customerId}'";
```

| Library | Safe form | Unsafe form |
|---|---|---|
| ADO.NET | `command.Parameters.Add(...)` | text built with `+` or `$""` |
| Dapper | `connection.QueryAsync<T>(sql, new { id })` | interpolated sql with values inlined |
| EF Core | LINQ, `FromSql($"... {id}")`, `ExecuteSql($"...")` | `FromSqlRaw` / `ExecuteSqlRaw` with concatenated values |

- An interpolated string passed to EF Core's `FromSql` or `ExecuteSql` is turned into parameters. The same string passed
  to a raw API is not.
- Identifiers (table, column, sort direction) cannot be parameters. Map user input to a fixed allow-list of names.
- Escape `LIKE` wildcards (`%`, `_`) in user-supplied search text when exact matching matters.
- Grant the application's database account only the privileges it needs.
- Analyzer CA2100 reviews SQL command text for injection risk.

## Secrets

- Never commit a connection string, API key, password, token or certificate private key. Keep placeholders in
  committed `appsettings*.json` empty.
- Local development: user secrets (`<UserSecretsId>` in the app project, `dotnet user-secrets set "Key" "value"`). The
  host loads them automatically in the Development environment.
- Deployed environments: environment variables or the platform's secret store, injected at runtime. Prefer
  passwordless or managed identities over stored credentials where the platform offers them.
- Bind secrets through `IOptions<T>` with validation (`ValidateDataAnnotations().ValidateOnStart()`) so a missing
  secret fails at startup, not at first use.
- A secret that reached version control is compromised even after deletion. Revoke and rotate it; do not just remove it.
- Keep secret files and local settings in `.gitignore`. Turn on secret scanning and push protection where available.
- Never print a secret in an exception message, a log line, a URL or a test name.

## Logging

- Do not log secrets, tokens, passwords, full payment data, health data or other personal data. Log an identifier
  (`{OrderId}`) instead of the record.
- Use structured logging with message templates (`_logger.LogWarning("Login failed for {UserId}", userId)`), not string
  interpolation. Templates keep values as data, which also blunts log forging through embedded line breaks.
- Treat any user-controlled value written to a log as untrusted; keep it as a template argument.
- Log security-relevant events: authentication failures, access denied, validation failures, privilege changes. Include
  who, what and when, never the secret involved.
- Use the platform's classification and redaction support (`Microsoft.Extensions.Compliance.Redaction`) to mask
  sensitive properties automatically.
- Do not return exception details, stack traces or internal ids to clients. Return a generic problem response
  and log the detail server side.

## Input validation

- Validate at every trust boundary (controllers, message handlers, file and configuration readers). Check type,
  length, range, format, and prefer an allow-list over a deny-list.
- Use data annotations (`[Required]`, `[StringLength]`, `[Range]`, `[RegularExpression]`) or a validation library such
  as FluentValidation. ASP.NET Core `[ApiController]` returns 400 automatically for an invalid model.
- Client-side validation is usability, not security. Re-validate on the server.
- Canonicalize before you validate or compare (paths, URLs, Unicode), then validate the canonical form.
- Paths: resolve with `Path.GetFullPath`, then confirm the result stays under the intended base directory; reject `..`
  tricks and absolute paths. Never build a path from raw user text.
- Outbound requests built from user input need an allow-list of hosts and schemes (server-side request forgery).
- Uploads: limit size, check content as well as extension, and store under a generated name outside the web root.
- Regular expressions on untrusted input need a match timeout or `RegexOptions.NonBacktracking`; with
  `[GeneratedRegex]` pass `matchTimeoutMilliseconds`. Untrusted *patterns* are a different case: avoid them
  (`Regex.Escape`); when unavoidable, see [text-strings-regex-globalization.md](../runtime/text-strings-regex-globalization.md#safety-and-performance).
- Limit request body size, collection sizes and JSON depth (`JsonSerializerOptions.MaxDepth`).
- Templates from users, tenants or configuration (composite formats, message templates, a custom template parser):
  cap the template length and clamp alignment widths. `string.Format` accepts widths up to a million per placeholder, so
  a 1 KB template of `{0,999999}` holes renders to about 100 million characters.

## Authentication and authorization

- Do not write your own authentication. Use ASP.NET Core Identity or an OpenID Connect or OAuth 2.0 provider.
- Deny by default: require an authenticated user through a fallback policy, then opt endpoints out explicitly.
- Authorize on the server for every request, at the resource level (ownership checks), not just by role at the door.
- Keep tokens short lived. Cookies carry `HttpOnly`, `Secure` and `SameSite`. Use antiforgery protection for
  cookie-authenticated state-changing requests.
- Configure CORS with an explicit origin allow-list, never a wildcard together with credentials.

## Randomness and secret comparison

```csharp
byte[] token = RandomNumberGenerator.GetBytes(32);                 // tokens, keys, salts, nonces
string code = RandomNumberGenerator.GetString("0123456789", 6);    // .NET 8+: random string from an alphabet
int pick = RandomNumberGenerator.GetInt32(0, 100);

bool match = CryptographicOperations.FixedTimeEquals(computedMac, receivedMac);   // not ==, not SequenceEqual
```

- `System.Random` and `Random.Shared` are predictable. Use them for simulation and sampling only (analyzer CA5394).
- Compare secrets, MACs, signatures and tokens with `CryptographicOperations.FixedTimeEquals` on equal-length spans;
  an ordinary comparison leaks timing. Convert strings to bytes first, with a fixed encoding.
- Generate tokens with at least 128 bits (16 bytes) of entropy; 256 bits for long-lived secrets.

## Hashing and encryption

| Need | Use | Avoid |
|---|---|---|
| Password storage | ASP.NET Core Identity `PasswordHasher<TUser>`, or `Rfc2898DeriveBytes.Pbkdf2` with a random per-user salt and an iteration count from current OWASP guidance | MD5, SHA-1 or a single SHA-256 pass |
| Integrity or fingerprint | `SHA256.HashData`, `SHA512.HashData` | MD5, SHA-1 |
| Message authentication | `HMACSHA256.HashData(key, data)` | home-made `hash(key + data)` |
| Symmetric encryption | `AesGcm` (authenticated), a unique nonce per message, key from a key store | DES, 3DES, RC2, AES-ECB, AES-CBC without a MAC |
| App-level protection (cookies, tokens) | ASP.NET Core Data Protection | custom schemes |
| Asymmetric | RSA of 2048 bits or more, ECDSA/ECDH on P-256 or higher | RSA under 2048 bits |

- Never hard-code a key, IV or salt (analyzer CA5390 flags a hard-coded key).
- Never reuse a nonce with the same key in AES-GCM. State the tag size in the `AesGcm` constructor.
- Do not design your own algorithm, padding or protocol. See the runtime cryptography reference for API detail,
  including post-quantum algorithms.
- Analyzers CA5350 and CA5351 flag weak and broken algorithms.

## Transport

- Use HTTPS everywhere. In ASP.NET Core enable HTTPS redirection and HSTS.
- Leave TLS protocol selection to the OS defaults. Do not pin `SslProtocols` or `ServicePointManager.SecurityProtocol`
  to an old version.
- Never disable certificate validation (`ServerCertificateCustomValidationCallback` returning `true`,
  `DangerousAcceptAnyServerCertificateValidator`) outside a throwaway local test (analyzer CA5359).
- Reuse `HttpClient` through `IHttpClientFactory`; set timeouts on outbound calls.

## Serialization and untrusted data

- Never use `BinaryFormatter` or other binary or type-name-driven formatters on untrusted data. It is unsupported
  and unsafe.
- `System.Text.Json` is safe by default (no arbitrary type loading). With Newtonsoft.Json do not enable
  `TypeNameHandling` for untrusted input.
- Accept polymorphism only through an explicit allow-list (`[JsonDerivedType]`).
- Leave XML DTD processing off (`DtdProcessing.Prohibit`, `XmlResolver` null) when parsing untrusted XML.
- Treat deserialized data as untrusted input: validate it again after binding.

## Dependencies and analyzers

- Keep package versions central and current. NuGet audit reports known vulnerabilities (warnings NU1901 to NU1904)
  during restore; treat them as work items. Review transitive packages too.
- Add only packages you need. Prefer well-maintained, widely used libraries over small unvetted ones.
- Keep the security analyzers on (`AnalysisMode` set to `Recommended` or `All`): CA2100 (SQL), CA5350 and CA5351 (weak
  crypto), CA5359 (certificate validation), CA5390 (hard-coded key), CA5394 (insecure randomness).

## Sources

- [Secure coding guidelines for .NET](https://learn.microsoft.com/en-us/dotnet/standard/security/secure-coding-guidelines)
- [ASP.NET Core security overview](https://learn.microsoft.com/en-us/aspnet/core/security/)
- [Safe storage of app secrets in development](https://learn.microsoft.com/en-us/aspnet/core/security/app-secrets)
- [RandomNumberGenerator](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.randomnumbergenerator)
- [CryptographicOperations.FixedTimeEquals](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.cryptographicoperations.fixedtimeequals)
- [Cryptography model in .NET](https://learn.microsoft.com/en-us/dotnet/standard/security/cryptography-model)
- [CA2100: review SQL queries for security vulnerabilities](https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/quality-rules/ca2100)
- [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/)
- [StringBuilder.AppendFormat source (alignment width limit)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Private.CoreLib/src/System/Text/StringBuilder.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
