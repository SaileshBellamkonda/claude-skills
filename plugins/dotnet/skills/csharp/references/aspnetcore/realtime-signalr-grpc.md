# Real-time: SignalR, gRPC and WebSockets

Hubs, groups, streaming, authentication, reconnect and scale-out for SignalR; services, interceptors, deadlines, JSON transcoding and gRPC-Web for gRPC; raw WebSockets middleware.
Applies to: ASP.NET Core 6–11 (features tagged by version)

## Contents

- [SignalR hubs](#signalr-hubs)
- [Sending from outside a hub](#sending-from-outside-a-hub)
- [Streaming](#streaming)
- [SignalR authentication](#signalr-authentication)
- [Client reconnect](#client-reconnect)
- [Scale-out](#scale-out)
- [SignalR observability and AOT](#signalr-observability-and-aot)
- [gRPC](#grpc)
- [gRPC interceptors, deadlines and errors](#grpc-interceptors-deadlines-and-errors)
- [JSON transcoding, gRPC-Web, health](#json-transcoding-grpc-web-health)
- [WebSockets](#websockets)
- [Choosing a transport](#choosing-a-transport)
- [Performance](#performance)
- [Sources](#sources)

## SignalR hubs

```csharp
builder.Services.AddSignalR();
WebApplication app = builder.Build();
app.MapHub<ChatHub>("/hubs/chat").RequireAuthorization();

public interface IChatClient
{
    Task ReceiveMessage(string user, string message);
}

[Authorize]
public sealed class ChatHub(ILogger<ChatHub> logger) : Hub<IChatClient>
{
    public override async Task OnConnectedAsync()
    {
        logger.LogInformation("Connected {ConnectionId} as {User}", Context.ConnectionId, Context.UserIdentifier);
        await base.OnConnectedAsync();
    }

    public async Task JoinRoomAsync(string room)
    {
        await Groups.AddToGroupAsync(Context.ConnectionId, room);
        await Clients.Group(room).ReceiveMessage("system", $"{Context.UserIdentifier} joined");
    }

    public Task SendToRoomAsync(string room, string message)
    {
        return Clients.Group(room).ReceiveMessage(Context.UserIdentifier ?? "anonymous", message);
    }
}
```

- A hub instance is created per invocation (transient). Never keep state in hub fields; use a singleton service or
  external store. Do not hold `Context` or `Clients` beyond the call.
- Targets: `Clients.All`, `Caller`, `Others`, `Client(id)`, `Clients(ids)`, `Group(name)`, `GroupExcept`, `User(userId)`.
  Group membership is per connection, not durable, and is not restored after a reconnect.
- Strongly typed hubs (`Hub<T>`) give compile-time client method names. They are not supported with Native AOT
  (`PublishAot`) but work with trimming.
- Validate every hub argument as untrusted input, authorize per method where needed (`[Authorize(Policy = "...")]`), and
  bound message sizes (`HubOptions.MaximumReceiveMessageSize`, default 32 KB).
- `ASP.NET Core 9+`: hub methods can accept a polymorphic base type when it carries `[JsonPolymorphic]` and
  `[JsonDerivedType]` attributes.
- Server and client keep-alive: the server pings every 15 s (`KeepAliveInterval`) and drops a client silent for 30 s
  (`ClientTimeoutInterval`); the client's `ServerTimeout` (30 s) should be at least double the server's keep-alive, and
  `ClientTimeoutInterval` at least double the client's `KeepAliveInterval` (15 s). Change them together.

## Sending from outside a hub

```csharp
public sealed class NotificationPublisher(IHubContext<ChatHub, IChatClient> hub)
{
    public Task PublishAsync(string room, string message, CancellationToken cancellationToken)
    {
        return hub.Clients.Group(room).ReceiveMessage("system", message);
    }
}
```

`IHubContext<THub>` or `IHubContext<THub, T>` is a singleton-safe service for controllers, minimal APIs and background
services. It cannot know the caller (no `Context`); pass the target explicitly.

## Streaming

```csharp
public async IAsyncEnumerable<int> CounterAsync(int count, int delayMs, [EnumeratorCancellation] CancellationToken cancellationToken)
{
    for (int i = 0; i < count; i++)
    {
        cancellationToken.ThrowIfCancellationRequested();
        yield return i;
        await Task.Delay(delayMs, cancellationToken);
    }
}

public async Task UploadAsync(IAsyncEnumerable<string> chunks)
{
    await foreach (string chunk in chunks)
    {
        // process incrementally; client-to-server streaming
    }
}
```

- Return `IAsyncEnumerable<T>` or `ChannelReader<T>` for server-to-client streams; accept them as parameters for
  client-to-server streams. Use a bounded `Channel<T>` so a slow client applies backpressure.
- Native AOT: `IAsyncEnumerable<T>` and `ChannelReader<T>` hub parameters whose `T` is a value type are not supported.
- `ASP.NET Core 11`: ordinary (non-streaming) invocations can be cancelled from the client; the hub method's
  `CancellationToken` parameter fires.

## SignalR authentication

```csharp
builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
    .AddJwtBearer(options =>
    {
        options.Events = new JwtBearerEvents
        {
            OnMessageReceived = context =>
            {
                StringValues accessToken = context.Request.Query["access_token"];
                if (!StringValues.IsNullOrEmpty(accessToken) && context.HttpContext.Request.Path.StartsWithSegments("/hubs"))
                {
                    context.Token = accessToken;      // browsers cannot set headers on WebSocket or SSE connections
                }

                return Task.CompletedTask;
            }
        };
    });
```

- Browser WebSocket and SSE transports cannot send an `Authorization` header, so the client passes the token as
  `access_token` in the query string (`accessTokenFactory` in the JavaScript client, `AccessTokenProvider` in .NET).
  Read it only for hub paths. Query strings end up in proxy and server logs; use short-lived tokens and redact
  `access_token` from logs ([errors-problem-details-health.md](errors-problem-details-health.md#http-logging)).
- Cookie authentication works for same-site clients. Cross-origin clients need CORS with explicit origins and
  `AllowCredentials()` ([security-auth.md](security-auth.md#cors)).
- `Context.UserIdentifier` maps from `ClaimTypes.NameIdentifier`; implement `IUserIdProvider` to use another claim (for
  example `sub`).
- A token is validated once at connect. Without refresh, a long-lived connection outlives its token.
- `ASP.NET Core 11`: authentication refresh without reconnecting. The server exposes a refresh endpoint and reports
  token lifetime from `/negotiate`; hub options include `EnableAuthenticationRefresh`, `CloseOnAuthenticationExpiration`
  and `OnAuthenticationRefresh` (receives the previous and new user, returns accept or reject), and a hub can override
  `OnAuthenticationRefreshedAsync()`. The .NET client opts in with `WithAuthenticationRefresh(...)`
  (`EnableAutoRefresh`, `RefreshBeforeExpiration`), raises `AuthenticationRefreshed`/`AuthenticationRefreshFailed`,
  and offers `RefreshAuthenticationAsync()` for an immediate refresh; the TypeScript client has the matching
  `withAuthenticationRefresh`. Before `.NET 11`, reconnect with a new token.

## Client reconnect

```csharp
HubConnection connection = new HubConnectionBuilder()
    .WithUrl("https://app.example.com/hubs/chat", options => options.AccessTokenProvider = () => tokens.GetAsync())
    .WithAutomaticReconnect()                 // default delays: 0 s, 2 s, 10 s, 30 s, then stops
    .Build();

connection.Reconnected += async connectionId => await connection.InvokeAsync("JoinRoomAsync", "general");
await connection.StartAsync(cancellationToken);
```

- `WithAutomaticReconnect()` retries a lost connection with the default schedule; pass an `IRetryPolicy` (or an array of
  delays) to change it. A reconnect yields a new connection id, so groups and per-connection state are gone: re-join in
  `Reconnected`.
- `ASP.NET Core 8+`: stateful reconnect buffers messages across a short network drop. Enable it on both sides:
  `.WithStatefulReconnect()` on the client builder and `AllowStatefulReconnects` on the hub endpoint options. The
  connection id and groups survive, but the buffer is bounded and per connection.
- Handle `Closed`; after reconnect attempts are exhausted the app must start the connection again.
- Do not retry forever with no backoff; the stock policy stops for a reason.

## Scale-out

- WebSocket connections are sticky to one server. With several servers either use sticky sessions (load-balancer
  affinity), or force WebSockets-only and skip negotiation (`SkipNegotiation = true`, `Transports = HttpTransportType.WebSockets`)
  so any server can accept the connection.
- A backplane relays group and user messages between servers: Redis (`AddSignalR().AddStackExchangeRedis(connectionString)`)
  or Azure SignalR Service (`AddAzureSignalR()`, which also offloads connections). A backplane carries messages, not
  state; durable state and presence belong in a store.
- Redis backplane traffic scales with message volume times server count; prefer targeted groups and users over
  `Clients.All`.

## SignalR observability and AOT

- `ASP.NET Core 9+`: activity sources `Microsoft.AspNetCore.SignalR.Server` (one activity per hub method, no parent so
  long-lived connections do not become one giant trace) and `Microsoft.AspNetCore.SignalR.Client`, with context
  propagation across client and server. Metrics: the `Microsoft.AspNetCore.Http.Connections` meter. Exclude noisy
  hubs with `[DisableHttpMetrics]` ([errors-problem-details-health.md](errors-problem-details-health.md#built-in-metrics)).
- `ASP.NET Core 9+`: trimming and Native AOT supported for client and server with limits: JSON protocol only (register a
  source-generated `JsonSerializerContext` in `JsonHubProtocolOptions.PayloadSerializerOptions.TypeInfoResolverChain`),
  no strongly typed hubs under `PublishAot`, no value-type `IAsyncEnumerable<T>`/`ChannelReader<T>` parameters, and only
  `Task`, `Task<T>`, `ValueTask`, `ValueTask<T>` return types. Details: [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).

## gRPC

`Grpc.AspNetCore` hosts contract-first services over HTTP/2.

```protobuf
syntax = "proto3";
option csharp_namespace = "Orders.Grpc";

service OrderService {
  rpc GetOrder (GetOrderRequest) returns (OrderReply);
  rpc WatchOrders (WatchRequest) returns (stream OrderReply);
}
message GetOrderRequest { int32 id = 1; }
message WatchRequest { string customer = 1; }
message OrderReply { int32 id = 1; string status = 2; }
```

```xml
<ItemGroup>
  <PackageReference Include="Grpc.AspNetCore" />
  <Protobuf Include="Protos\orders.proto" GrpcServices="Server" />
</ItemGroup>
```

```csharp
builder.Services.AddGrpc(options => options.MaxReceiveMessageSize = 4 * 1024 * 1024);   // 4 MB default
app.MapGrpcService<OrderGrpcService>();

public sealed class OrderGrpcService(IOrderStore store) : OrderService.OrderServiceBase
{
    public override async Task<OrderReply> GetOrder(GetOrderRequest request, ServerCallContext context)
    {
        Order? order = await store.FindAsync(request.Id, context.CancellationToken);
        if (order is null)
        {
            throw new RpcException(new Status(StatusCode.NotFound, "Order not found"));
        }

        return new OrderReply { Id = order.Id, Status = order.Status };
    }

    public override async Task WatchOrders(WatchRequest request, IServerStreamWriter<OrderReply> responseStream, ServerCallContext context)
    {
        await foreach (Order order in store.WatchAsync(request.Customer, context.CancellationToken))
        {
            await responseStream.WriteAsync(new OrderReply { Id = order.Id, Status = order.Status }, context.CancellationToken);
        }
    }
}
```

- Proto-first: `.proto` is the contract; evolve fields additively and never reuse field numbers. Keep the same file in
  the client project with `GrpcServices="Client"`.
- gRPC needs HTTP/2. Over TLS, ALPN negotiates it (macOS supports ALPN from `.NET 8`). Without TLS, give the endpoint a
  dedicated port with `Protocols = HttpProtocols.Http2` (h2c); mixed `Http1AndHttp2` on cleartext falls back to HTTP/1.1.
- Native AOT is supported for gRPC services ([../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md)).
- Server reflection (`Grpc.AspNetCore.Server.Reflection`) is for development tooling; do not expose it in production.
- Clients: register typed clients with `AddGrpcClient<OrderService.OrderServiceClient>(o => o.Address = new Uri("https://orders"))`
  from `Grpc.Net.ClientFactory`. Reuse channels; a channel owns the HTTP/2 connection.

## gRPC interceptors, deadlines and errors

```csharp
public sealed class ExceptionInterceptor(ILogger<ExceptionInterceptor> logger) : Interceptor
{
    public override async Task<TResponse> UnaryServerHandler<TRequest, TResponse>(
        TRequest request, ServerCallContext context, UnaryServerMethod<TRequest, TResponse> continuation)
    {
        try
        {
            return await continuation(request, context);
        }
        catch (Exception exception) when (exception is not RpcException)
        {
            logger.LogError(exception, "Unhandled gRPC error in {Method}", context.Method);
            throw new RpcException(new Status(StatusCode.Internal, "Internal error"));
        }
    }
}

builder.Services.AddGrpc(options => options.Interceptors.Add<ExceptionInterceptor>());
```

- Override the server handler matching the call type (`UnaryServerHandler`, `ClientStreamingServerHandler`,
  `ServerStreamingServerHandler`, `DuplexStreamingServerHandler`). Interceptors suit logging, auth enrichment and error
  mapping; they run for every call.
- Deadlines are set by the client (`new CallOptions(deadline: DateTime.UtcNow.AddSeconds(5))`, UTC required) and surface
  on the server as `context.CancellationToken` and `context.Deadline`. Pass the token to every awaited call. Propagate
  deadline and cancellation to downstream gRPC calls with `EnableCallContextPropagation()` on client registrations.
- Map failures to the right `StatusCode` (`NotFound`, `InvalidArgument`, `PermissionDenied`, `Unauthenticated`,
  `DeadlineExceeded`); never leak exception text with `Internal`.
- Authenticate with the same `AddAuthentication`/`RequireAuthorization` stack; `[Authorize]` works on services.
  Do not send credentials over cleartext h2c.

## JSON transcoding, gRPC-Web, health

- JSON transcoding (`ASP.NET Core 7+`, package `Microsoft.AspNetCore.Grpc.JsonTranscoding`): `AddGrpc().AddJsonTranscoding()`
  plus `google.api.http` annotations in the proto expose the same service as REST/JSON, so browser and curl clients need
  no gRPC. OpenAPI for transcoded services via `Microsoft.AspNetCore.Grpc.Swagger` is deprecated from `.NET 11`.
- gRPC-Web (`Grpc.AspNetCore.Web`) lets browsers call gRPC through HTTP/1.1: `app.UseGrpcWeb();` and
  `app.MapGrpcService<OrderGrpcService>().EnableGrpcWeb();`. Streaming is limited to server streaming. CORS must expose
  `Grpc-Status`, `Grpc-Message`, `Grpc-Encoding` and `Grpc-Accept-Encoding`.
- Health: `Grpc.AspNetCore.HealthChecks`, `builder.Services.AddGrpcHealthChecks().AddCheck(...)` and
  `app.MapGrpcHealthChecks();` implement the standard gRPC health protocol on top of ASP.NET Core health checks
  ([errors-problem-details-health.md](errors-problem-details-health.md#health-checks)).

## WebSockets

Use raw WebSockets only when you need a custom protocol or must interoperate with non-SignalR clients; otherwise SignalR.

```csharp
app.UseWebSockets(new WebSocketOptions
{
    KeepAliveInterval = TimeSpan.FromSeconds(30),
    AllowedOrigins = { "https://app.example.com" }
});

app.Map("/ws", async (HttpContext context, CancellationToken cancellationToken) =>
{
    if (!context.WebSockets.IsWebSocketRequest)
    {
        return Results.BadRequest();
    }

    using WebSocket socket = await context.WebSockets.AcceptWebSocketAsync();
    byte[] buffer = new byte[4 * 1024];
    while (!cancellationToken.IsCancellationRequested)
    {
        WebSocketReceiveResult result = await socket.ReceiveAsync(new ArraySegment<byte>(buffer), cancellationToken);
        if (result.MessageType == WebSocketMessageType.Close)
        {
            await socket.CloseAsync(WebSocketCloseStatus.NormalClosure, "closing", cancellationToken);
            break;
        }

        await socket.SendAsync(new ArraySegment<byte>(buffer, 0, result.Count), result.MessageType, result.EndOfMessage, cancellationToken);
    }

    return Results.Empty;
});
```

- The handler must stay alive for the socket's lifetime; returning ends the request and closes the socket.
- Browsers send cookies on WebSocket upgrades. Restrict `AllowedOrigins` and authenticate and authorize the upgrade
  request to prevent cross-site WebSocket hijacking.
- Upgraded connections are counted by `MaxConcurrentUpgradedConnections`, not `MaxConcurrentConnections`
  ([hosting-middleware-routing.md](hosting-middleware-routing.md#kestrel)). `ASP.NET Core 9+` adds a keep-alive timeout
  option to detect dead peers.
- Handle fragmented messages (`EndOfMessage`) and enforce maximum message sizes yourself. Client side:
  [../runtime/networking-http.md](../runtime/networking-http.md).

## Choosing a transport

| Need | Use |
|---|---|
| Server pushes events to browsers, one direction | Server-sent events ([minimal-apis.md](minimal-apis.md#server-sent-events)) |
| Bidirectional app messaging, groups, users, reconnect | SignalR |
| Service-to-service contracts, streaming, strong typing | gRPC |
| Browsers calling gRPC services | gRPC-Web or JSON transcoding |
| Custom wire protocol | WebSockets |

## Performance

- SignalR: send small, targeted messages (`Group`, `User`) rather than `Clients.All`; the MessagePack protocol
  (`AddMessagePackProtocol()`) shrinks payloads versus JSON; stream large data instead of one huge message; use WebSockets
  and skip negotiation where infrastructure allows. Every connection holds server memory, so set sensible timeouts and
  size limits.
- Bound queues and channels so slow consumers cannot grow memory without limit.
- gRPC: reuse `GrpcChannel` instances or `AddGrpcClient` registrations (a channel owns the HTTP/2 connection); use
  streaming for large or continuous data; tune `MaxReceiveMessageSize` and `MaxSendMessageSize` deliberately; enable
  HTTP/2 keep-alive pings (`Http2.KeepAlivePingDelay` and `KeepAlivePingTimeout` on Kestrel) to keep idle connections
  alive through proxies. A single HTTP/2 connection carries at most `Http2.MaxStreamsPerConnection` concurrent streams
  (default 100); clients that exceed it queue unless multiple connections are enabled.
- Native AOT (`ASP.NET Core 8+` for gRPC, `9+` for SignalR) cuts startup and memory for real-time services.
- `ASP.NET Core 9+` hub activities are per method call, so tracing cost is per call rather than per connection; sample
  traces in production.
- Do not block in hub methods; hub invocations on a connection are processed one at a time by default, so a slow method
  delays that connection's later calls.

## Sources

- [SignalR hubs](https://learn.microsoft.com/en-us/aspnet/core/signalr/hubs)
- [SignalR authentication and authorization](https://learn.microsoft.com/en-us/aspnet/core/signalr/authn-and-authz)
- [SignalR scale-out and hosting](https://learn.microsoft.com/en-us/aspnet/core/signalr/scale)
- [gRPC services with ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/grpc/aspnetcore)
- [gRPC JSON transcoding in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/grpc/json-transcoding)
- [gRPC-Web in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/grpc/grpcweb)
- [WebSockets support in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/websockets)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
