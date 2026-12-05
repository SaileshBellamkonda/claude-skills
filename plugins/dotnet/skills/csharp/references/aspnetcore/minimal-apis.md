# Minimal APIs

Endpoint mapping, route groups, parameter binding, results, endpoint filters, validation, server-sent events and organization.
Applies to: ASP.NET Core 6–11 (features tagged by version)

## Contents

- [Mapping endpoints](#mapping-endpoints)
- [Route groups](#route-groups)
- [Organizing endpoints](#organizing-endpoints)
- [Parameter binding](#parameter-binding)
- [Forms and antiforgery](#forms-and-antiforgery)
- [Results and TypedResults](#results-and-typedresults)
- [Endpoint filters](#endpoint-filters)
- [Built-in validation](#built-in-validation)
- [Server-sent events](#server-sent-events)
- [Custom results](#custom-results)
- [Native AOT and the Request Delegate Generator](#native-aot-and-the-request-delegate-generator)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Mapping endpoints

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
builder.Services.AddScoped<ITodoService, TodoService>();
WebApplication app = builder.Build();

app.MapGet("/todos/{id:int}", GetTodoAsync).WithName("GetTodo");
app.MapPost("/todos", CreateTodoAsync);
app.MapMethods("/search", ["QUERY"], (SearchRequest request) => TypedResults.Ok(request));   // custom verbs

static async Task<Results<Ok<Todo>, NotFound>> GetTodoAsync(int id, ITodoService todos, CancellationToken cancellationToken)
{
    Todo? todo = await todos.FindAsync(id, cancellationToken);
    return todo is null ? TypedResults.NotFound() : TypedResults.Ok(todo);
}
```

- Handlers can be lambdas, method groups or static methods; prefer named static methods for anything non-trivial (they
  carry XML comments for OpenAPI on `.NET 10` and are testable, see [testing.md](testing.md)).
- Every handler parameter that is a `CancellationToken` is bound to `HttpContext.RequestAborted`; accept it and pass it
  down.
- Endpoint metadata fluent methods: `WithName`, `WithTags`, `WithSummary`, `WithDescription`, `Produces<T>(status)`,
  `ProducesProblem(status)`, `ProducesValidationProblem()`, `RequireAuthorization`, `AllowAnonymous`, `RequireCors`,
  `RequireRateLimiting`, `CacheOutput`, `WithRequestTimeout`, `ExcludeFromDescription`.
- Route templates and constraints: [hosting-middleware-routing.md](hosting-middleware-routing.md#endpoint-routing).

## Route groups

`ASP.NET Core 7+`: `MapGroup` shares a prefix and metadata, and groups nest.

```csharp
RouteGroupBuilder api = app.MapGroup("/api/v1")
    .RequireAuthorization()
    .WithTags("v1")
    .ProducesProblem(StatusCodes.Status500InternalServerError);   // ProducesProblem on groups: .NET 9

RouteGroupBuilder todos = api.MapGroup("/todos");
todos.MapGet("/", ListAsync);
todos.MapPost("/", CreateAsync).AddEndpointFilter<ValidationFilter>();
todos.MapGet("/public/{id:int}", GetPublicAsync).AllowAnonymous();
```

- Conventions on the group apply to every endpoint added after them, including nested groups. `MapGroup("")` adds
  metadata without changing the route.
- Group-level endpoint filters run before endpoint-level filters.
- Groups can carry route parameters: `app.MapGroup("/orgs/{org}")`; handlers bind them by name.

## Organizing endpoints

Keep `Program.cs` as composition only. One static class per feature with a `Map…` extension returning the builder:

```csharp
public static class TodoEndpoints
{
    public static RouteGroupBuilder MapTodoEndpoints(this IEndpointRouteBuilder routes)
    {
        RouteGroupBuilder group = routes.MapGroup("/todos").WithTags("Todos");
        group.MapGet("/", ListAsync);
        group.MapGet("/{id:int}", GetAsync).WithName(nameof(GetAsync));
        return group;
    }

    private static async Task<Ok<List<Todo>>> ListAsync(ITodoService todos, CancellationToken cancellationToken)
    {
        return TypedResults.Ok(await todos.ListAsync(cancellationToken));
    }

    private static async Task<Results<Ok<Todo>, NotFound>> GetAsync(int id, ITodoService todos, CancellationToken cancellationToken)
    {
        Todo? todo = await todos.FindAsync(id, cancellationToken);
        return todo is null ? TypedResults.NotFound() : TypedResults.Ok(todo);
    }
}

app.MapGroup("/api").MapTodoEndpoints();
```

Business logic belongs in services injected into handlers, not in the endpoint class. Choose controllers instead when
you need MVC filters, conventions or rich model validation: [controllers-web-api.md](controllers-web-api.md#controllers-or-minimal-apis).

## Parameter binding

Each parameter is bound by the first rule that applies:

1. Explicit attribute: `[FromRoute]`, `[FromQuery]`, `[FromHeader]`, `[FromBody]`, `[FromForm]` (`.NET 8`), `[FromServices]`,
   `[FromKeyedServices("key")]` (`.NET 8`), `[AsParameters]`.
2. Special types: `HttpContext`, `HttpRequest`, `HttpResponse`, `ClaimsPrincipal`, `CancellationToken`, `IFormCollection`,
   `IFormFileCollection`, `IFormFile`, `Stream`, `PipeReader`.
3. A static `BindAsync` on the type.
4. `string` or a type with static `TryParse`: from the route when the name is in the template, otherwise the query string.
5. A registered service (resolved from DI).
6. Anything else: the JSON body.

```csharp
app.MapGet("/products/{id:int}",
    ([FromRoute] int id,
     [FromQuery(Name = "page")] int pageNumber,
     [FromHeader(Name = "X-Request-Id")] string? requestId,
     [FromKeyedServices("primary")] IProductReader reader) => TypedResults.Ok());

public readonly record struct ProductQuery(
    [FromRoute] int Id,
    [FromQuery] int Page,
    IProductReader Reader,
    CancellationToken CancellationToken);

app.MapGet("/v2/products/{id:int}", ([AsParameters] ProductQuery query) => TypedResults.Ok(query.Id));
```

- Parameters are required unless nullable or defaulted (`int? page`, `int page = 1`). A missing required value is a 400.
  A present-but-malformed value (`?page=two`) fails even for nullable parameters.
- `GET`, `HEAD`, `OPTIONS` and `DELETE` do not bind a body implicitly; add `[FromBody]` if you really need one.
- `[AsParameters]` flattens a struct or record into parameters; it does simple member binding, not recursive model
  binding. A `struct` can be cheaper than a `record`.
- Custom parsing: `static bool TryParse(string? value, IFormatProvider? provider, out T result)` for route/query/header
  values; `static ValueTask<T?> BindAsync(HttpContext context, ParameterInfo parameter)` for full control (returning
  `null` for a non-nullable parameter is a 400, throwing is a 500); `IBindableFromHttpContext<TSelf>` for the
  static-abstract variant.
- The body is deserialized with `System.Text.Json` (cannot be replaced) and read once. Configure options globally with
  `builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions...)` ([../runtime/json-serialization.md](../runtime/json-serialization.md)).
  Binding `Stream` or `PipeReader` gives the raw body; do not use them outside the handler.
- Binding failures: bad route/query/header values and malformed JSON return 400; a body that is not JSON returns 415.
  `RouteHandlerOptions.ThrowOnBadRequest` defaults to `true` in Development (throws `BadHttpRequestException` so the
  developer page and exception handlers see it) and `false` elsewhere (writes the status directly). Set it explicitly
  to `true` if exception handlers must see binding failures in production
  ([errors-problem-details-health.md](errors-problem-details-health.md#problem-details)).
- `ASP.NET Core 10`: empty strings in `[FromForm]` complex objects bind to `null` for nullable value types such as
  `DateOnly?`.

## Forms and antiforgery

`ASP.NET Core 8+`: explicit `[FromForm]` binding of scalars, collections and complex types, plus `IFormFile` inference.

```csharp
builder.Services.AddAntiforgery();
// ...
app.UseAuthentication();
app.UseAuthorization();
app.UseAntiforgery();   // after authn and authz

app.MapPost("/upload", async ([FromForm] string title, IFormFile file, CancellationToken cancellationToken) =>
{
    await using Stream stream = file.OpenReadStream();
    // validate size, content type and magic bytes, then store
    return TypedResults.Ok();
});
```

- Endpoints that bind `[FromForm]` or `IFormFile` require a valid antiforgery token; emit one with
  `IAntiforgery.GetAndStoreTokens(context)` in the form-rendering endpoint. The middleware validates only when endpoint
  metadata asks for it and the method is not `GET`, `HEAD`, `OPTIONS` or `TRACE`.
- API endpoints authenticated by bearer tokens (not cookies) are not CSRF-prone; opt them out with
  `.DisableAntiforgery()`. Never disable it on cookie-authenticated form endpoints. See
  [security-auth.md](security-auth.md#antiforgery).
- Form binding is not MVC model binding: `[BindNever]` and `[BindRequired]` do nothing. Bind to a DTO containing only the
  properties clients may set to prevent over-posting.
- `IFormFileCollection` binds every file; `IFormFile` and `IReadOnlyList<IFormFile>` honor the parameter name;
  `List<IFormFile>`, `IFormFile[]` and `IEnumerable<IFormFile>` are not populated.
- Complex and collection form binding is not available through the Request Delegate Generator (AOT).
- Razor-rendered forms and Razor Pages are out of scope; use the `razor` skill.

## Results and TypedResults

| API | Version | Use |
|---|---|---|
| `Results.Ok(...)` | 6 | Untyped `IResult`; hides the response type from the compiler |
| `TypedResults.Ok(...)`, `NotFound()`, `Created(...)`, `NoContent()`, `Problem(...)`, `ValidationProblem(...)` | 7 | Concrete types (`Ok<T>`, `NotFound`, ...), visible to OpenAPI and unit tests; `Problem` declares no status (below) |
| `Results<T1,T2,...>` | 7 | Union return type for several outcomes; metadata inferred for every member |
| `TypedResults.InternalServerError(...)` | 9 | 500 as a typed result |
| `TypedResults.ServerSentEvents(...)` | 10 | SSE stream, see below |

```csharp
app.MapPost("/todos", async Task<Results<Created<Todo>, ValidationProblem>> (CreateTodo request, ITodoService todos, CancellationToken cancellationToken) =>
{
    Todo todo = await todos.CreateAsync(request, cancellationToken);
    return TypedResults.Created($"/todos/{todo.Id}", todo);
});
```

- Prefer `TypedResults` with `Results<…>`; the declared union becomes the OpenAPI response set, so you rarely need
  `Produces<T>()`. Results without metadata (`RedirectHttpResult`, streams) need explicit `.Produces(status)`.
- `TypedResults.Problem(...)` (`ProblemHttpResult`) adds no response metadata, because its status is chosen at run time:
  `Problem(statusCode: 501)` in a `Results<…>` union documents nothing. Add `.ProducesProblem(StatusCodes.Status501NotImplemented)`
  for every status it can return. `ValidationProblem` does declare 400.
- A command that only queues work returns `202 Accepted`: `TypedResults.Accepted($"/jobs/{id}", job)` sets `Location`
  to the status resource, and the body describes the current status (RFC 9110 asks a 202 to point to a status
  monitor). Return `201 Created` only when the resource exists when the response is sent.
- A returned `string` is `text/plain`; any other object is JSON; `IAsyncEnumerable<T>` streams a JSON array.
- Redirect only to local URLs: `RedirectHttpResult.IsLocalUrl(url)` (`.NET 10`) before `Results.LocalRedirect`.
- `Problem` and `ValidationProblem` accept `IEnumerable<KeyValuePair<string, object?>>` for extensions and errors (`.NET 9`).
- Files and streams: `Results.File`, `Results.Stream` (dispose the stream through the result, never early).
- Error mapping to RFC 9457 problem details: [errors-problem-details-health.md](errors-problem-details-health.md).

## Endpoint filters

`ASP.NET Core 7+`: middleware-like units scoped to an endpoint or group.

```csharp
public sealed class IdempotencyFilter(IIdempotencyStore store) : IEndpointFilter
{
    public async ValueTask<object?> InvokeAsync(EndpointFilterInvocationContext context, EndpointFilterDelegate next)
    {
        string? key = context.HttpContext.Request.Headers["Idempotency-Key"];
        if (key is null)
        {
            return TypedResults.Problem("Idempotency-Key header is required.", statusCode: StatusCodes.Status400BadRequest);
        }

        if (await store.SeenAsync(key, context.HttpContext.RequestAborted))
        {
            return TypedResults.Conflict();
        }

        return await next(context);
    }
}

app.MapPost("/payments", CreatePaymentAsync).AddEndpointFilter<IdempotencyFilter>();
app.MapPost("/quick", Handler).AddEndpointFilter(async (context, next) =>
{
    CreateTodo body = context.GetArgument<CreateTodo>(0);
    return string.IsNullOrWhiteSpace(body.Title) ? TypedResults.BadRequest() : await next(context);
});
```

- Order: code before `next` runs first-in first-out, code after runs last-in first-out; group filters wrap endpoint
  filters.
- Return an `IResult` to short-circuit. `GetArgument<T>(index)` indexes handler parameters in declaration order, so
  reordering handler parameters silently breaks filters; use `AddEndpointFilterFactory` to inspect the handler
  `MethodInfo` once and bind by type.
- Filter classes can take dependencies from DI but are not themselves resolved from DI.
- `AddEndpointFilter` also works on `MapControllers()` to share logic with controller actions.
- When parameter binding fails (bad route, query or header value; missing required parameter) and
  `ThrowOnBadRequest` is `false`, filters still run with the status already `400` and partially bound arguments. Check
  `context.HttpContext.Response.StatusCode >= 400` before reading arguments. Body-read failures and `BindAsync`
  exceptions never reach filters. `.NET 11`: an endpoint whose filter factories all return `next` unchanged no longer
  invokes the handler after a binding failure.
- Migration from MVC: action filters become endpoint filters or middleware, exception filters become
  `UseExceptionHandler`/`IExceptionHandler`.

## Built-in validation

`ASP.NET Core 10+`: DataAnnotations validation for query, header and body parameters, with no filter code.

```csharp
builder.Services.AddValidation();   // package: Microsoft.Extensions.Validation (usable outside HTTP too)

public sealed record CreateTodo(
    [property: Required, StringLength(100)] string Title,
    [property: Range(1, 5)] int Priority);

app.MapPost("/todos", (CreateTodo request) => TypedResults.Ok(request));
app.MapPost("/internal/todos", (CreateTodo request) => TypedResults.Ok(request)).DisableValidation();
```

- A source generator discovers validatable types in the assembly that calls `AddValidation`; failures return 400 as
  problem details through `IProblemDetailsService`, so customize the response by registering your own
  `IProblemDetailsService` (see [errors-problem-details-health.md](errors-problem-details-health.md)).
- Works on records and classes. Unmapped JSON members are not rejected by default; set
  `JsonSerializerOptions.UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow` through `ConfigureHttpJsonOptions`
  to reject them.
- Before `.NET 10`: validate in an endpoint filter (see above) or with MiniValidation or FluentValidation (third
  party). Do not rely on `[ApiController]` behavior; it does not exist for minimal APIs.
- `ASP.NET Core 11`: async validation. Derive from `AsyncValidationAttribute` and override `IsValidAsync`, or implement
  `IAsyncValidatableObject.ValidateAsync` (returns `IAsyncEnumerable<ValidationResult>`); `AddValidation()` runs them.
  Localization: `AddLocalization()` plus `ValidationOptions.LocalizerProvider`; custom text via
  `IValidationMessageFormatter`.
- Validation is syntactic. Keep business rules (uniqueness, state transitions) in the service layer.

## Server-sent events

`ASP.NET Core 10+`: `TypedResults.ServerSentEvents` streams `text/event-stream`; also available in controllers.

```csharp
using System.Net.ServerSentEvents;
using System.Runtime.CompilerServices;

app.MapGet("/ticks", (CancellationToken cancellationToken) =>
{
    return TypedResults.ServerSentEvents(StreamAsync(cancellationToken), eventType: "tick");

    static async IAsyncEnumerable<SseItem<int>> StreamAsync([EnumeratorCancellation] CancellationToken cancellationToken)
    {
        while (!cancellationToken.IsCancellationRequested)
        {
            yield return new SseItem<int>(Random.Shared.Next(60, 100), "tick");
            await Task.Delay(TimeSpan.FromSeconds(2), cancellationToken);
        }
    }
});
```

- Always honor the request `CancellationToken`; the stream ends when the client disconnects.
- Returning `IAsyncEnumerable<SseItem<T>>` directly serializes a JSON array, not SSE; wrap it in `TypedResults.ServerSentEvents`.
- Proxies and compression middleware can buffer SSE; exclude `text/event-stream` from response compression and disable
  proxy buffering. Prefer SignalR when you need bidirectional messaging or groups:
  [realtime-signalr-grpc.md](realtime-signalr-grpc.md).
- `ASP.NET Core 11`: OpenAPI emits `itemSchema` for SSE endpoints.
- Keepalive: proxies drop idle connections, and the SSE specification suggests a comment line about every 15 seconds.
  `SseFormatter`, which `ServerSentEvents` uses, writes only `event`, `data`, `id` and `retry` fields, never comments:
  after an idle interval yield a named heartbeat event the client does not listen for, or write `: keepalive` plus a
  blank line from a custom result.
- `SseItem<T>` has `EventId` and `ReconnectionInterval` (`retry`) as `init` properties. Set `EventId` only when the
  server can replay from the `Last-Event-ID` request header. A stream that cannot replay omits ids (the browser then
  sends no `Last-Event-ID`) and starts every connection with a snapshot or resync event, so a reconnecting client
  replaces its state instead of assuming it missed nothing.

## Custom results

```csharp
public sealed class CsvResult(IAsyncEnumerable<string> lines) : IResult
{
    public async Task ExecuteAsync(HttpContext httpContext)
    {
        httpContext.Response.ContentType = "text/csv";
        await foreach (string line in lines.WithCancellation(httpContext.RequestAborted))
        {
            await httpContext.Response.WriteAsync(line + "\n", httpContext.RequestAborted);
        }
    }
}
```

Implement `IEndpointMetadataProvider` on the result type to contribute OpenAPI metadata (for example response content
types) the way built-in typed results do.

## Native AOT and the Request Delegate Generator

- `ASP.NET Core 8+`: the Request Delegate Generator (RDG) turns `MapGet` and friends into generated delegates at compile
  time using interceptors. It is on automatically with `PublishAot`; enable it elsewhere with
  `<EnableRequestDelegateGenerator>true</EnableRequestDelegateGenerator>` to cut startup time or to find AOT problems.
- With AOT, every type bound or returned must be in a `JsonSerializerContext` registered through
  `ConfigureHttpJsonOptions(o => o.SerializerOptions.TypeInfoResolverChain.Insert(0, AppJsonContext.Default))`.
- Controllers and `AddControllers` are not trim-safe; use minimal APIs for AOT. Full guidance:
  [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).
- `ASP.NET Core 11`: C# union types work as JSON request bodies and in OpenAPI (`anyOf`); they are not bound from route,
  query, header or form. Language background: [../language/unions-and-closed-hierarchies.md](../language/unions-and-closed-hierarchies.md).

## Performance

- Enable the Request Delegate Generator (`EnableRequestDelegateGenerator`, automatic with `PublishAot`): delegates are
  generated at compile time, which cuts startup work and keeps types analyzable for trimming.
- Register a source-generated `JsonSerializerContext` in `ConfigureHttpJsonOptions` for request and response types; it
  avoids reflection-based serializer setup and is required for AOT ([../runtime/json-serialization.md](../runtime/json-serialization.md)).
- Use a `struct` for `[AsParameters]` types when profiling shows allocations; the documentation notes a struct can be
  more performant than a record.
- Bodies are not buffered by default. Bind `Stream` or `PipeReader` for large payloads and process incrementally;
  enforce your own size limit (or `MaxRequestBodySize`) before allocating a buffer from `Content-Length`.
- Return `IAsyncEnumerable<T>` (or SSE) to stream large result sets instead of materializing a list; pass the
  `CancellationToken` so abandoned requests stop producing.
- Endpoint filters add a delegate hop per filter. Put cheap rejections first, and use `AddEndpointFilterFactory` to
  inspect the handler's `MethodInfo` once at startup instead of per request.
- `.NET 10`: JSON request bodies are parsed with `PipeReader`; custom converters must handle `HasValueSequence`.
- Cache read-heavy endpoints with output caching (`.CacheOutput()`): [performance-caching-rate-limiting.md](performance-caching-rate-limiting.md#output-caching).

## Pitfalls

- A handler returning plain `Task` sends 200 with an empty body; return a typed result explicitly.
- Do not capture `HttpContext` in closures that outlive the request.
- Do not return EF entities directly; return DTOs, which avoids over-posting on input and cycles on output.
- A DI-resolved parameter that is also a plausible body type is resolved as a service, not a body.
- Name every endpoint you generate links to; duplicate names fail at startup.
- `ProducesProblem` on a group documents OpenAPI metadata only; it does not add error handling.

## Sources

- [Parameter binding in Minimal API apps](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/minimal-apis/parameter-binding)
- [Filters in Minimal API apps](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/minimal-apis/min-api-filters)
- [Handle errors in ASP.NET Core APIs](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/error-handling-api)
- [Routing in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/routing)
- [What's new in ASP.NET Core 8](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-8.0)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [ProblemHttpResult source (metadata)](https://github.com/dotnet/aspnetcore/blob/main/src/Http/Http.Results/src/ProblemHttpResult.cs)
- [Accepted result source (Location header)](https://github.com/dotnet/aspnetcore/blob/main/src/Http/Http.Results/src/Accepted.cs)
- [SseItem source](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Net.ServerSentEvents/src/System/Net/ServerSentEvents/SseItem.cs)
- [SseFormatter source](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Net.ServerSentEvents/src/System/Net/ServerSentEvents/SseFormatter.cs)
- [HTML Standard: server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html)
- [RFC 9110: 202 Accepted](https://www.rfc-editor.org/rfc/rfc9110#name-202-accepted)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
