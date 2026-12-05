# HttpClient, Sockets and Networking

HttpClient lifetime, IHttpClientFactory, SocketsHttpHandler, JSON helpers, HTTP resilience, HTTP/2 and HTTP/3, Uri, sockets, WebSockets, TLS, proxies.
Applies to: .NET 5–11

## Contents

- [HttpClient lifetime](#httpclient-lifetime)
- [IHttpClientFactory](#ihttpclientfactory)
- [SocketsHttpHandler](#socketshttphandler)
- [JSON extensions](#json-extensions)
- [HTTP resilience](#http-resilience)
- [Timeouts and cancellation](#timeouts-and-cancellation)
- [Sending requests correctly](#sending-requests-correctly)
- [HTTP/2 and HTTP/3](#http2-and-http3)
- [Uri pitfalls](#uri-pitfalls)
- [Sockets](#sockets)
- [WebSocket client](#websocket-client)
- [SslStream and TLS](#sslstream-and-tls)
- [Proxies](#proxies)
- [Additions by release](#additions-by-release)
- [Sources](#sources)

## HttpClient lifetime

Never create and dispose an `HttpClient` per request: each client owns a connection pool, so churn causes extra handshakes and ephemeral-port exhaustion (TCP `TIME-WAIT`). `HttpClient` resolves DNS only when it opens a connection and ignores TTL, so a connection that lives forever never sees DNS changes.

Pick exactly one strategy:

| Strategy | Use when | Rule |
|---|---|---|
| Long-lived client (static or singleton) | No DI, or one fixed configuration | Set `SocketsHttpHandler.PooledConnectionLifetime` (for example 2 to 15 minutes, tune to how often DNS changes) |
| `IHttpClientFactory` | Several differently configured clients, DI, handler pipelines | Short-lived clients from the factory; the factory rotates handlers (default 2 minutes) |

```csharp
// Long-lived client without DI.
private static readonly HttpClient s_client = new(new SocketsHttpHandler
{
    PooledConnectionLifetime = TimeSpan.FromMinutes(2)
});
```

- Avoid: `using HttpClient client = new();` inside a method on a hot path.
- Avoid: mutating `DefaultRequestHeaders` or `BaseAddress` after the first request; set them once at creation.
- Prefer: per-request headers on the `HttpRequestMessage`.
- Cookies: avoid `IHttpClientFactory` when the app needs cookies. Pooled handlers share one `CookieContainer` across unrelated callers, and handler rotation discards stored cookies.

## IHttpClientFactory

Package: `Microsoft.Extensions.Http`. `AddHttpClient` registers the factory and returns an `IHttpClientBuilder`.

| Pattern | Registration | Consumption |
|---|---|---|
| Named | `AddHttpClient("github", c => { ... })` | `factory.CreateClient("github")` per use |
| Typed | `AddHttpClient<GitHubClient>(c => { ... })` | constructor takes `HttpClient`; the typed class is transient |
| Keyed `.NET 9` | `AddHttpClient("github", ...).AddAsKeyed()` | `[FromKeyedServices("github")] HttpClient` |

```csharp
builder.Services.AddHttpClient<GitHubClient>(static (HttpClient client) =>
{
    client.BaseAddress = new Uri("https://api.github.com/");
    client.DefaultRequestHeaders.UserAgent.ParseAdd("my-app");
});

public sealed class GitHubClient(HttpClient httpClient)
{
    public Task<Repo?> GetRepoAsync(string name, CancellationToken cancellationToken = default)
    {
        return httpClient.GetFromJsonAsync<Repo>($"repos/dotnet/{name}", cancellationToken);
    }
}
```

- `ConfigureHttpClientDefaults` `.NET 8`: applies handlers and settings to every client, for example `services.ConfigureHttpClientDefaults(b => b.AddStandardResilienceHandler());`.
- Handler pipeline: `AddHttpMessageHandler<T>()` adds a transient `DelegatingHandler`; `ConfigurePrimaryHttpMessageHandler` sets the innermost handler; `SetHandlerLifetime` changes the 2-minute rotation.
- Do not depend on the factory-default primary handler type (it is an implementation detail). Set one explicitly through `ConfigureHttpClientDefaults` or `UseSocketsHttpHandler`.
- Unbounded input must never become a client name; each distinct name creates a handler and pool.
- Declarative REST interfaces over a factory client (Refit, a third-party library): [../libs/refit/refit-clients.md](../libs/refit/refit-clients.md).

### Pitfalls

- Typed client captured by a singleton keeps one `HttpClient` forever and stops handler rotation (DNS changes lost). Use a named client plus `IHttpClientFactory` in the singleton, or give the typed client a `SocketsHttpHandler` with `PooledConnectionLifetime`.
- Handlers get their own DI scope, separate from the request or app scope. Never cache `HttpContext` or scoped data inside a `DelegatingHandler`; resolve scope-aware handlers as transient and wrap them (see the DI scope guidance in the factory docs).
- Keyed clients `.NET 9`: default lifetime is scoped. Avoid transient (the container captures disposable client and handler). A keyed singleton, or a client held by a long-running scope, is captive and misses rotation; pair it with `PooledConnectionLifetime` and `SetHandlerLifetime(Timeout.InfiniteTimeSpan)`.
- With `ConfigureHttpClientDefaults(b => b.AddAsKeyed())` every name resolves, including never-registered names, which silently yields an unconfigured client.
- `HttpClientFactory` no longer logs header values at `Trace` by default `.NET 9`; opt in per header with `RedactLoggedHeaders(name => name != "Authorization")`.
- Since `.NET 9` the factory's primary handler is `SocketsHttpHandler` with connection lifetime matched to handler lifetime.

Combine the factory with `SocketsHttpHandler` (low-level control plus DI):

```csharp
services.AddHttpClient("shared")
    .UseSocketsHttpHandler((SocketsHttpHandler handler, IServiceProvider _) =>
        handler.PooledConnectionLifetime = TimeSpan.FromMinutes(2))
    .SetHandlerLifetime(Timeout.InfiniteTimeSpan); // rotation handled by the pool
```

## SocketsHttpHandler

The managed handler behind `HttpClientHandler` on every platform. Properties worth knowing:

| Property | Default | Notes |
|---|---|---|
| `PooledConnectionLifetime` | infinite | Set it for DNS and load-balancer changes |
| `PooledConnectionIdleTimeout` | 1 minute | Idle connections are closed |
| `ConnectTimeout` | infinite | Set for fast failure on dead hosts |
| `MaxConnectionsPerServer` | unlimited | HTTP/1.1 parallelism cap |
| `EnableMultipleHttp2Connections` | false | Opens extra HTTP/2 connections once stream limit is hit |
| `KeepAlivePingDelay`, `KeepAlivePingTimeout`, `KeepAlivePingPolicy` | off | HTTP/2 pings keep idle connections alive behind NAT |
| `AutomaticDecompression` | none | Set `DecompressionMethods.All` to send `Accept-Encoding` and decode |
| `ConnectCallback` | none | Custom connect logic (tunnels, Unix sockets, happy eyeballs control) |
| `SslOptions` | defaults | `SslClientAuthenticationOptions` (client certificates, ALPN, validation) |
| `ShouldEvictConnection` `.NET 11` | none | Per-connection eviction decision (age, endpoint, DNS) |
| `InitialHttp2MaxConcurrentStreams` `.NET 11` | 100 | Caps the initial burst before the server `SETTINGS` frame arrives; minimum 1 |

```csharp
SocketsHttpHandler handler = new()
{
    PooledConnectionLifetime = TimeSpan.FromMinutes(5),
    ConnectTimeout = TimeSpan.FromSeconds(5),
    AutomaticDecompression = DecompressionMethods.All,
    EnableMultipleHttp2Connections = true
};
```

## JSON extensions

Namespace `System.Net.Http.Json` (in-box). Library code passes `ConfigureAwait(false)`; shown without it for brevity.

| Method | Use |
|---|---|
| `GetFromJsonAsync<T>(uri, options?, ct)` | GET and deserialize; throws on non-success status |
| `GetFromJsonAsAsyncEnumerable<T>(uri, ct)` `.NET 8` | Streams a JSON array item by item; keeps memory flat |
| `PostAsJsonAsync`, `PutAsJsonAsync`, `PatchAsJsonAsync` | Serialize body, set `application/json` |
| `ReadFromJsonAsync<T>()` on `HttpContent` | Deserialize a response you already hold (check status first) |

- Native AOT and trimming: use the overloads taking `JsonTypeInfo<T>` or a `JsonSerializerContext`, never reflection-based options. See [json-serialization.md](json-serialization.md) and [../aot/aot-friendly-patterns.md](../aot/aot-friendly-patterns.md).
- `GetFromJsonAsync` calls `EnsureSuccessStatusCode`; when the error body matters, use `SendAsync` and inspect `StatusCode` first.
- `GetFromJsonAsAsyncEnumerable` yields `null` items for JSON `null` entries; the element type is `T?`.

## HTTP resilience

Package: `Microsoft.Extensions.Http.Resilience` (built on Polly v8 and `Microsoft.Extensions.Resilience`). Details of Polly pipelines: [../libs/polly/resilience-pipelines.md](../libs/polly/resilience-pipelines.md).

```csharp
IHttpClientBuilder builder = services.AddHttpClient<GitHubClient>();
builder.AddStandardResilienceHandler();   // .NET 8 and later
```

Standard handler order and defaults, outermost first:

| Strategy | Defaults |
|---|---|
| Rate limiter | permit 1000, queue 0 |
| Total timeout | 30 s (includes retries) |
| Retry | 3 attempts, exponential backoff, jitter on, 2 s base delay |
| Circuit breaker | failure ratio 10%, minimum throughput 100, sampling 30 s, break 5 s |
| Attempt timeout | 10 s per attempt |

- Retries and breaker handle HTTP 5xx, 408, 429, `HttpRequestException` and `TimeoutRejectedException`.
- Pitfall: retries apply to every HTTP method by default. Disable them for non-idempotent calls: `options.Retry.DisableForUnsafeHttpMethods();` (POST, PATCH, PUT, DELETE, CONNECT) or `DisableFor(HttpMethod.Post)`.
- Pitfall: the 30 s total timeout and 10 s attempt timeout end when the response headers arrive. `HttpClient` buffers a `ResponseContentRead` body after the handler chain has returned, and a `ResponseHeadersRead` body is read later still, so neither bounds a slow download. Raise them for endpoints slow to answer (`options.TotalRequestTimeout`, `options.AttemptTimeout`); bound the body with `HttpClient.Timeout` (buffered) or your own token (streamed).
- `Retry-After` is honoured by default (`options.Retry.ShouldRetryAfterHeader`, default `true`): the server's delay replaces the computed backoff and `MaxDelay` does not cap it; only the total timeout ends the wait, by failing the call. To cap it, set your own `DelayGenerator` with a cap below the remaining total budget:

```csharp
builder.AddStandardResilienceHandler(static options =>
{
    options.Retry.DelayGenerator = static args =>
    {
        TimeSpan? retryAfter = args.Outcome.Result?.Headers.RetryAfter switch
        {
            { Delta: TimeSpan delta } => delta,
            { Date: DateTimeOffset date } => date - DateTimeOffset.UtcNow,
            _ => null   // no header: keep the computed backoff
        };
        TimeSpan? capped = retryAfter is TimeSpan value   // cap well below TotalRequestTimeout (30 s)
            ? TimeSpan.FromTicks(Math.Clamp(value.Ticks, 0, TimeSpan.FromSeconds(10).Ticks))
            : null;
        return ValueTask.FromResult(capped);
    };
});
```

- Add one resilience handler per client. To replace, call `RemoveAllResilienceHandlers()` first, then `AddStandardHedgingHandler()` or `AddResilienceHandler("name", builder => { ... })`.
- Hedging (`AddStandardHedgingHandler`) sends parallel attempts to slow endpoints; use it only for idempotent reads.
- Polly raises `TimeoutRejectedException`, not `TimeoutException`; include it in custom `ShouldHandle` predicates.
- Long-lived clients without DI: wrap handlers manually with `ResilienceHandler` around a `SocketsHttpHandler`.
- gRPC clients need `Grpc.Net.ClientFactory` 2.64.0 or later to use these handlers.

## Timeouts and cancellation

- `HttpClient.Timeout` defaults to 100 seconds and covers the whole call including reading the body when `HttpCompletionOption.ResponseContentRead` (the default). On expiry the call throws `TaskCanceledException` whose inner exception is `TimeoutException`; caller cancellation throws `TaskCanceledException` without it.
- With `ResponseHeadersRead` the timeout stops where the headers end; reading the streamed body is bounded only by the token you pass to the read (a linked source with `CancelAfter`).
- Pass the caller's `CancellationToken` to every `HttpClient` method. For per-call limits combine tokens: `using CancellationTokenSource cts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken); cts.CancelAfter(TimeSpan.FromSeconds(5));`.
- Prefer a resilience pipeline timeout over setting `HttpClient.Timeout` per client, and use `Timeout.InfiniteTimeSpan` on `HttpClient.Timeout` when the pipeline owns timeouts. Pipeline timeouts end at the headers, so a client that reads large or slow bodies then needs a body deadline of its own.
- Long polling: the client's deadline (attempt timeout or `HttpClient.Timeout`) must exceed the server's hold time; otherwise every idle poll ends as a client timeout, which the standard handler then retries.
- `ConnectTimeout` bounds only connection establishment; `Timeout` bounds the request.
- Cancellation sources, linked tokens and `Task.WaitAsync`: [async-threading-time.md](async-threading-time.md).

## Sending requests correctly

```csharp
using HttpRequestMessage request = new(HttpMethod.Get, "items/42");
request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);

using HttpResponseMessage response = await client
    .SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellationToken)
    .ConfigureAwait(false);

response.EnsureSuccessStatusCode();   // HttpRequestException.StatusCode is set (.NET 5+)
await using Stream body = await response.Content
    .ReadAsStreamAsync(cancellationToken)
    .ConfigureAwait(false);
```

- Dispose `HttpResponseMessage` (and `HttpRequestMessage` you create). With `ResponseHeadersRead`, disposing early abandons the unread body and may close the connection.
- `HttpRequestMessage` instances cannot be sent twice; create a new one per attempt (resilience handlers do this for you with buffered content).
- Stream large uploads with `StreamContent`; remember that retries need a rewindable or re-creatable body.
- Request-body compression `.NET 11`: `GZipCompressedContent`, `BrotliCompressedContent`, `ZstandardCompressedContent` wrap an `HttpContent` and set `Content-Encoding`. Confirm the server accepts compressed requests first.
- `System.Net.ServerSentEvents` `.NET 9`: `SseParser.Create(stream).EnumerateAsync()` yields `SseItem<string>` for event streams.

## HTTP/2 and HTTP/3

- HTTP/2 is negotiated through ALPN over TLS and used by default when the server supports it. Version selection per request: `request.Version = HttpVersion.Version20;` with `request.VersionPolicy`; defaults live on `HttpClient.DefaultRequestVersion` and `DefaultVersionPolicy`.
- `HttpVersionPolicy.RequestVersionOrLower` (default) never upgrades; `RequestVersionOrHigher` allows ALPN upgrade; `RequestVersionExact` fails if the version is unavailable.
- HTTP/3 (QUIC, `HttpVersion.Version30`) is opt-in per request:

```csharp
HttpRequestMessage request = new(HttpMethod.Get, uri)
{
    Version = HttpVersion.Version30,
    VersionPolicy = HttpVersionPolicy.RequestVersionOrLower   // falls back to HTTP/2 or 1.1
};
```

- QUIC needs the native MsQuic library: bundled with .NET on Windows, `libmsquic` installed separately on Linux. Gate direct use on `QuicConnection.IsSupported` and `QuicListener.IsSupported`.
- `System.Net.Quic` (`QuicConnection`, `QuicListener`, `QuicStream`) was a preview feature in .NET 7 and 8 and is stable from `.NET 9`. Prefer `HttpClient` unless you build a custom QUIC protocol.
- `QuicStream.Priority` (0 highest, 255 lowest, default 127) exposes HTTP/3 prioritization `.NET 11`.
- HTTP/2 downgrades to HTTP/1.1 automatically for NTLM or Negotiate `.NET 11`.
- HTTP/2 pings (`KeepAlivePingDelay`, `KeepAlivePingTimeout`) keep idle connections healthy behind NATs and load balancers.

## Uri pitfalls

- `new Uri(string)` throws `UriFormatException` on bad input; use `Uri.TryCreate(value, UriKind.Absolute, out Uri? uri)` for untrusted input and validate the scheme (`uri.Scheme is "https"`) and host.
- Relative resolution with `BaseAddress`: the base path must end with `/`, and the relative part must not start with `/`. `https://host/api` plus `items` resolves to `https://host/items`; `https://host/api/` plus `items` resolves to `https://host/api/items`.
- Build query strings with `Uri.EscapeDataString` per value, or `UriBuilder`; never concatenate raw user input. `Uri.EscapeUriString` is obsolete.
- `Uri.ToString()` returns an unescaped display form; use `AbsoluteUri` or `OriginalString` when you need the wire form or the original text.
- `Uri.Equals` ignores the fragment; scheme and host compare case-insensitively, path case-sensitively.
- SSRF: never fetch a user-supplied URL without an allow list; redirects (`AllowAutoRedirect`) can leave the allow list.

## Sockets

`System.Net.Sockets` (`Socket`, `TcpClient`, `TcpListener`, `UdpClient`, `NetworkStream`). Use it only for custom protocols; HTTP belongs to `HttpClient`.

```csharp
using Socket socket = new(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
await socket.ConnectAsync(new IPEndPoint(address, 9000), cancellationToken).ConfigureAwait(false);

byte[] buffer = new byte[4096];
int read = await socket.ReceiveAsync(buffer.AsMemory(), SocketFlags.None, cancellationToken)
    .ConfigureAwait(false);   // 0 means the peer closed the connection
```

- Use the `Memory<byte>` and `CancellationToken` overloads (`ConnectAsync(EndPoint, CancellationToken)` since .NET 5). Never block with `Receive` on the thread pool.
- TCP is a stream: one `Send` does not equal one `Receive`. Frame messages (length prefix or delimiter) and loop until complete; `System.IO.Pipelines` is the right tool (see [io-files-compression.md](io-files-compression.md)).
- Always shut down gracefully: `socket.Shutdown(SocketShutdown.Send)` then read to zero, then dispose.
- Set `NoDelay` for latency-sensitive small writes; set `ReceiveTimeout` only for synchronous use, prefer token-based timeouts.
- `TcpListener`: `AcceptTcpClientAsync(cancellationToken)`; handle each client in its own task and catch per-connection exceptions so one failure does not stop the accept loop.
- DNS: `Dns.GetHostAddressesAsync(host, cancellationToken)`. `.NET 11` adds typed record queries (`Dns.ResolveSrv`, `ResolveMx`, `ResolveTxt`, `ResolveCName`, `ResolvePtr`, `ResolveNs`, async variants returning `DnsResult<T>`) and `DnsResolver` with custom servers via `DnsResolverOptions`.

## WebSocket client

`ClientWebSocket` (`System.Net.WebSockets`).

```csharp
using ClientWebSocket socket = new();
socket.Options.KeepAliveInterval = TimeSpan.FromSeconds(5);
socket.Options.KeepAliveTimeout = TimeSpan.FromSeconds(1);   // .NET 9: abort if the peer does not answer pings
await socket.ConnectAsync(new Uri("wss://example.org/feed"), cancellationToken).ConfigureAwait(false);

byte[] buffer = new byte[8192];
while (socket.State == WebSocketState.Open)
{
    ValueWebSocketReceiveResult result = await socket
        .ReceiveAsync(buffer.AsMemory(), cancellationToken)
        .ConfigureAwait(false);
    if (result.MessageType == WebSocketMessageType.Close)
    {
        await socket.CloseAsync(WebSocketCloseStatus.NormalClosure, null, cancellationToken)
            .ConfigureAwait(false);
        break;
    }
    // A message can span several receives; accumulate until result.EndOfMessage is true.
}
```

- Only one outstanding `ReceiveAsync` and one outstanding `SendAsync` at a time per socket.
- Messages are fragmented: loop until `EndOfMessage`, and cap the total size before buffering.
- `WebSocketStream` `.NET 10`: a `Stream` over a connected socket (`WebSocketStream.Create`, `CreateReadableMessageStream`, `CreateWritableMessageStream`). Disposing performs the closing handshake. Use it with `StreamReader` or `JsonSerializer` instead of hand-written framing.
- Server-side WebSockets: [../aspnetcore/realtime-signalr-grpc.md](../aspnetcore/realtime-signalr-grpc.md).

## SslStream and TLS

- Leave `EnabledSslProtocols` at `SslProtocols.None` (operating-system default) so TLS 1.3 negotiates where available; do not pin old protocol versions.
- Authenticate with `SslClientAuthenticationOptions` and `AuthenticateAsClientAsync(options, cancellationToken)`. Set `TargetHost` for certificate name checks and `ApplicationProtocols` for ALPN.
- Never assign `RemoteCertificateValidationCallback = (_, _, _, _) => true` (or `DangerousAcceptAnyServerCertificateValidator`) outside local test code. For a private CA, validate the chain against your own `X509ChainPolicy` trust store.
- Client TLS 1.3 on macOS is opt-in through `AppContext.SetSwitch("System.Net.Security.UseNetworkFramework", true)` `.NET 10`; behavior of zero-byte reads and some IDN host names differs under that stack.
- Linux sends standard TLS alerts on certificate validation failures `.NET 11`. Caller-driven TLS types (`TlsContext`, `TlsSession`) are experimental `.NET 11` (SYSLIB5007); do not build on them.
- Certificate loading and X.509 helpers: [security-cryptography.md](security-cryptography.md).

## Proxies

- Default: `HttpClient.DefaultProxy` reads `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NO_PROXY` on every platform (plus system settings on Windows and macOS).
- Programmatic: `new SocketsHttpHandler { Proxy = new WebProxy("http://proxy:3128"), UseProxy = true }`; per-client proxies need a separate handler (and so a separate client or named factory client).
- HTTPS proxy (encrypted client-to-proxy channel) is supported `.NET 8`: use an `https://` proxy address in `all_proxy` or `WebProxy`.
- SOCKS proxies are configured through `WebProxy` with a `socks5://` style address.
- Credentials: `WebProxy.Credentials`; never log proxy URLs that embed passwords.

## Additions by release

| Release | HTTP and networking additions |
|---|---|
| .NET 8 | `GetFromJsonAsAsyncEnumerable`, `ConfigureHttpClientDefaults`, `AddStandardResilienceHandler`, HTTPS proxy |
| .NET 9 | Keyed clients (`AddAsKeyed`), factory uses `SocketsHttpHandler`, header redaction default, `System.Net.ServerSentEvents`, WebSocket keep-alive timeout, stable `System.Net.Quic`, TLS resume with client certificates on Linux |
| .NET 10 | `WebSocketStream`, opt-in TLS 1.3 client on macOS |
| .NET 11 | Request-body compression wrappers, `ShouldEvictConnection`, `InitialHttp2MaxConcurrentStreams`, DNS record APIs and `DnsResolver`, QUIC stream priority, HTTP/2 downgrade for Windows authentication, `MediaTypeNames.Video`, observable HTTP connection and request metrics (use `MeterListener.RecordObservableInstruments()`), `Uri.UriSchemeData` |

Related: logging and metrics for HTTP are in [logging-diagnostics-telemetry.md](logging-diagnostics-telemetry.md); server-side HTTP is in [../aspnetcore/hosting-middleware-routing.md](../aspnetcore/hosting-middleware-routing.md).

## Sources

- [HttpClient guidelines](https://learn.microsoft.com/en-us/dotnet/fundamentals/networking/http/httpclient-guidelines)
- [IHttpClientFactory](https://learn.microsoft.com/en-us/dotnet/core/extensions/httpclient-factory)
- [Keyed DI support in IHttpClientFactory](https://learn.microsoft.com/en-us/dotnet/core/extensions/httpclient-factory-keyed-di)
- [Build resilient HTTP apps](https://learn.microsoft.com/en-us/dotnet/core/resilience/http-resilience)
- [HttpCompletionOption (timeout with ResponseHeadersRead)](https://learn.microsoft.com/en-us/dotnet/api/system.net.http.httpcompletionoption)
- [HttpClient.Timeout](https://learn.microsoft.com/en-us/dotnet/api/system.net.http.httpclient.timeout)
- [HttpClient source (body buffered after the handler chain)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Net.Http/src/System/Net/Http/HttpClient.cs)
- [HttpRetryStrategyOptions source (ShouldRetryAfterHeader)](https://github.com/dotnet/extensions/blob/main/src/Libraries/Microsoft.Extensions.Http.Resilience/Polly/HttpRetryStrategyOptions.cs)
- [Polly retry strategy source (DelayGenerator replaces the capped delay)](https://github.com/App-vNext/Polly/blob/main/src/Polly.Core/Retry/RetryResilienceStrategy.cs)
- [QUIC overview](https://learn.microsoft.com/en-us/dotnet/fundamentals/networking/quic/quic-overview)
- [What's new in .NET libraries for .NET 9](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-9/libraries)
- [What's new in .NET libraries for .NET 10](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-10/libraries)
- [What's new in .NET libraries for .NET 11](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-11/libraries)
- [What's new in .NET 8 runtime](https://learn.microsoft.com/en-us/dotnet/core/whats-new/dotnet-8/runtime)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
