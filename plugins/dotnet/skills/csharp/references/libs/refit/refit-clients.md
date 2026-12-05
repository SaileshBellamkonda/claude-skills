# Refit REST Clients

Declarative REST clients with Refit: interface attributes, typed and raw-JSON results, registration over
`IHttpClientFactory`, keyed clients, pagination, and what keeps a Refit client trim- and Native AOT-safe. Refit is a
third-party library; the `HttpClient` and factory rules underneath it are in
[networking-http.md](../../runtime/networking-http.md).

Applies to: Refit with its source generator (Roslyn 4.8+, .NET SDK 8.0.100+); the `JsonSerializerContext` overloads need
.NET 10+.

## Contents

- [Packages](#packages)
- [Interface conventions](#interface-conventions)
- [Results and errors](#results-and-errors)
- [Streaming and timeouts](#streaming-and-timeouts)
- [Registration](#registration)
- [Pagination](#pagination)
- [Trimming and Native AOT](#trimming-and-native-aot)
- [Sources](#sources)

## Packages

`Refit` (attributes, generator, `RestService`), `Refit.HttpClientFactory` (DI registration), `Refit.Testing`. The
reflection fallback lives in `Refit.Reflection` and `Refit.HttpClientFactory.Reflection`; new code does not reference
them.

## Interface conventions

```csharp
[Headers("Accept: application/json")]
public interface IOrdersApi
{
    [Get("/api/orders/{id}")]
    Task<ApiResponse<OrderDto>> GetAsync(string id, CancellationToken cancellationToken = default);

    [Get("/api/orders/{id}")]
    Task<ApiResponse<JsonNode>> GetRawAsync(string id, CancellationToken cancellationToken = default);

    [Get("/api/orders")]
    Task<ApiResponse<List<OrderDto>>> ListAsync(
        [AliasAs("offset")] long skip,
        [Query(CollectionFormat.Csv)] string[] statuses,
        CancellationToken cancellationToken = default);

    [Post("/api/orders")]
    Task<ApiResponse<OrderDto>> CreateAsync([Body] CreateOrderRequest request, CancellationToken cancellationToken = default);
}
```

- Shared headers go in one `[Headers]` on the interface; a method-level `[Headers]` overrides them, and a header name
  without a colon removes it.
- Offer a typed overload and a raw `JsonNode` (or `XDocument` for XML APIs) overload for endpoints whose payload varies
  or carries fields the DTO does not model.
- Rename parameters and query keys with `[AliasAs]`; `[Query]` alone does not rename.
- Collection query parameters state their format: `[Query(CollectionFormat.Csv)]` (`tags=a%2Cb`), `Multi`, `Pipes`
  and the rest; the attribute overrides `RefitSettings.CollectionFormat`.
- Every method takes `CancellationToken cancellationToken = default` last; Refit passes it to `HttpClient`.
- Document each method's expected response type and error conditions in its XML comment.
- Bind enums the server owns as `string` in client DTOs, or map them with a fallback: a member the server adds later
  makes `JsonStringEnumConverter` throw `JsonException` for the whole response, and a numeric enum silently takes an
  undefined value.

## Results and errors

| Return type | Non-success status | Use when |
|---|---|---|
| `Task<T>` | throws `ApiException` (`StatusCode`, `Content`, `GetContentAsAsync<T>()`) | a failure is exceptional for the caller |
| `Task<ApiResponse<T>>` / `IApiResponse<T>` | no throw; `IsSuccessStatusCode`, `IsSuccessful`, `StatusCode`, `Headers`, `Content`, `Error` | the caller branches on status or reads headers (pagination, ETags) |

- Caller cancellation and non-`ApiException` transport failures still throw from an `ApiResponse<T>` method.
- A custom `RefitSettings.ExceptionFactory` must produce an `ApiException`; any other exception type is dropped from
  wrapper results (`Error` stays `null`).
- `EnsureSuccessStatusCodeAsync()` / `EnsureSuccessfulAsync()` turn a wrapper back into a throw.

## Streaming and timeouts

- Refit sends every request whose method returns a result or a stream with `HttpCompletionOption.ResponseHeadersRead`
  (a plain `Task` method uses the default). `HttpClient.Timeout` and the resilience
  handler's timeouts therefore stop at the headers, and `MaxResponseContentBufferSize` does not apply: reading and
  deserializing the body is bounded only by the method's `CancellationToken` or by Refit's `[Timeout(milliseconds)]`
  method attribute, which covers sending and deserializing.
- Error bodies are read into `ApiException.Content` without a limit by default; set
  `RefitSettings.Exceptions.MaxExceptionContentLength` for untrusted servers.
- `IAsyncEnumerable<T>` is a supported return type: Refit yields items as it parses a JSON array, JSON Lines or a
  `text/event-stream` (server-sent events) body, without buffering. The method's `CancellationToken` cancels the request
  and the read. The configured serializer must implement `IStreamingContentSerializer`, otherwise the call throws
  `NotSupportedException`.

```csharp
public interface IOrderExportApi
{
    [Get("/api/orders/export")]
    [Timeout(300_000)]   // the deadline covers the whole stream; omit it for a long-lived feed
    IAsyncEnumerable<OrderDto> ExportAsync(CancellationToken cancellationToken = default);
}
```

## Registration

Register through `IHttpClientFactory`, so handler rotation, resilience handlers and logging apply. Each registration
returns an `IHttpClientBuilder`:

```csharp
builder.Services.AddRefitGeneratedClient<IOrdersApi>(OrdersJsonContext.Default)
    .ConfigureHttpClient(static client => client.BaseAddress = new Uri("https://orders.contoso.example"))
    .AddStandardResilienceHandler();

// Several instances of one API (regions, tenants): keyed clients
builder.Services.AddKeyedRefitGeneratedClient<IOrdersApi>("eu", OrdersJsonContext.Default)
    .ConfigureHttpClient(static client => client.BaseAddress = new Uri("https://eu.orders.contoso.example"));
```

- Consumers take `[FromKeyedServices("eu")] IOrdersApi`; keys must not be `null`.
- When consumers need several instances, a library can ship an `Add{Feature}` method that takes the service key and an
  optional `RefitSettings`. When the factory's named client is configured elsewhere, build the client from it with
  `TryAddKeyedTransient`:

```csharp
// Without refitSettings the client uses the library's own JSON context, so it stays trim- and AOT-safe.
public static IServiceCollection AddOrdersClient(
    this IServiceCollection services, string serviceKey, string? httpClientName = null, RefitSettings? refitSettings = null)
{
    ArgumentNullException.ThrowIfNull(services);
    ArgumentException.ThrowIfNullOrWhiteSpace(serviceKey);

    services.TryAddKeyedTransient<IOrdersApi>(serviceKey, (sp, _) =>
    {
        HttpClient httpClient = sp.GetRequiredService<IHttpClientFactory>().CreateClient(httpClientName ?? serviceKey);
        return refitSettings is null
            ? RestService.ForGenerated<IOrdersApi>(httpClient, OrdersJsonContext.Default)
            : RestService.ForGenerated<IOrdersApi>(httpClient, refitSettings);
    });
    return services;
}
```

- `RestService.ForGenerated<T>` never builds reflected requests and throws when no generated implementation exists;
  `RestService.For<T>` falls back to reflection (needs `Refit.Reflection`) and carries trimming warnings.

## Pagination

Expose a paged endpoint as `IAsyncEnumerable<T>`; read the total from the response headers as `long`:

```csharp
public async IAsyncEnumerable<OrderDto> GetAllAsync(
    string[] statuses,
    [EnumeratorCancellation] CancellationToken cancellationToken = default)
{
    long offset = 0;
    long total;
    int pageSize;
    do
    {
        using ApiResponse<List<OrderDto>> response =
            await _api.ListAsync(offset, statuses, cancellationToken).ConfigureAwait(false);
        await response.EnsureSuccessStatusCodeAsync().ConfigureAwait(false);

        // long: a total can exceed int.MaxValue.
        total = long.Parse(response.Headers.GetValues("X-Total-Count").First(), CultureInfo.InvariantCulture);
        foreach (OrderDto order in response.Content!)
        {
            yield return order;
        }

        pageSize = response.Content!.Count;
        offset += pageSize;
    }
    while (offset < total && pageSize > 0);
}
```

The empty-page check stops the loop when the server's total and its pages disagree.

## Trimming and Native AOT

- Use generated clients only: `RestService.ForGenerated<T>` or `AddRefitGeneratedClient<T>` /
  `AddKeyedRefitGeneratedClient<T>`; never `RestService.For`, `AddRefitClient` or `allowReflectionFallback: true`.
- Pass a System.Text.Json `JsonSerializerContext` that keeps `[JsonSourceGenerationOptions(JsonSerializerDefaults.Web)]`
  (otherwise camelCase payloads silently fail to bind) and lists every request, response, error model (for example
  `ProblemDetails`) and collection type; an unlisted type throws `NotSupportedException`, with no reflection fallback.
- The settings-less `ForGenerated<T>` overloads use default JSON options that register none of your models.
- Set `<RefitRequireGeneratedRequests>true</RefitRequireGeneratedRequests>` so a method the generator cannot handle
  (warning RF006, for example an `object` query parameter or a synchronous return type) fails the build.

## Sources

- [Refit repository and package overview](https://github.com/reactiveui/refit)
- [Refit: headers](https://www.reactiveui.net/documentation/refit/requests/headers/)
- [Refit: query parameters](https://www.reactiveui.net/documentation/refit/requests/queries/)
- [Refit: return types](https://www.reactiveui.net/documentation/refit/results/return-types/)
- [Refit: responses](https://www.reactiveui.net/documentation/refit/results/responses/)
- [Refit: errors](https://www.reactiveui.net/documentation/refit/results/errors/)
- [Refit: creating clients](https://www.reactiveui.net/documentation/refit/clients/creation/)
- [Refit: dependency injection](https://www.reactiveui.net/documentation/refit/clients/dependency-injection/)
- [Refit: JSON serialization](https://www.reactiveui.net/documentation/refit/serialization/json/)
- [Refit: trimming and Native AOT](https://www.reactiveui.net/documentation/refit/aot/)
- [Refit README (streaming, return types)](https://github.com/reactiveui/refit/blob/main/README.md)
- [Refit release notes (streaming formats)](https://github.com/reactiveui/refit/blob/main/docs/breaking-changes.md)
- [Refit source: request execution (ResponseHeadersRead, per-call timeout, streaming)](https://github.com/reactiveui/refit/blob/main/src/Refit.Shared/RequestExecutionHelpers.cs)
- [Refit source: TimeoutAttribute](https://github.com/reactiveui/refit/blob/main/src/Refit/TimeoutAttribute.cs)
- [Refit source: RefitExceptionsSettings](https://github.com/reactiveui/refit/blob/main/src/Refit/RefitExceptionsSettings.cs)
- [Refit streaming example](https://github.com/reactiveui/refit/blob/main/src/examples/Documentation/Streaming/IStreamingApi.cs)
- [JsonStringEnumConverter](https://learn.microsoft.com/en-us/dotnet/api/system.text.json.serialization.jsonstringenumconverter)
- [System.Text.Json EnumConverter source (unknown names throw)](https://github.com/dotnet/runtime/blob/main/src/libraries/System.Text.Json/src/System/Text/Json/Serialization/Converters/Value/EnumConverter.cs)

Verified against Refit documentation (updated 2026-12-04) on 2026-12-05.
