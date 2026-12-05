# OpenAPI

Built-in OpenAPI document generation with `Microsoft.AspNetCore.OpenApi`: setup, versions, transformers, XML comments, build-time generation, UIs and migration.
Applies to: ASP.NET Core 9–11 (earlier releases: third-party generators only)

## Contents

- [Setup](#setup)
- [OpenAPI version by release](#openapi-version-by-release)
- [Endpoint metadata](#endpoint-metadata)
- [Multiple documents](#multiple-documents)
- [Transformers](#transformers)
- [XML documentation comments](#xml-documentation-comments)
- [Schema generation notes](#schema-generation-notes)
- [Serving, securing and caching the document](#serving-securing-and-caching-the-document)
- [Build-time generation](#build-time-generation)
- [UI tools](#ui-tools)
- [Migration notes](#migration-notes)
- [Performance](#performance)
- [Sources](#sources)

## Setup

`ASP.NET Core 9+`. Install `Microsoft.AspNetCore.OpenApi`; it works for minimal APIs and controllers and supports
trimming and Native AOT ([../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md)).

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
builder.Services.AddOpenApi();

WebApplication app = builder.Build();
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();   // GET /openapi/v1.json
}

app.Run();
```

- The default document name is `v1`; the route is `/openapi/{documentName}.json`. Pass your own pattern to `MapOpenApi`,
  but keep `{documentName}` in it.
- `ASP.NET Core 10+`: the document also streams as YAML when the route ends in `.yaml` or `.yml`:
  `app.MapOpenApi("/openapi/{documentName}.yaml");`
- `ASP.NET Core 10+`: inject `IOpenApiDocumentProvider` to get the document outside an HTTP request.
- The OpenAPI endpoint is a normal route handler: add `RequireAuthorization`, `CacheOutput`, `RequireHost`, rate limits.
- ASP.NET Core only produces documents. It ships no UI ([UI tools](#ui-tools)).

## OpenAPI version by release

| Release | Default document | Notes |
|---|---|---|
| `.NET 9` | OpenAPI 3.0 | `Microsoft.OpenApi` 1.x |
| `.NET 10` | OpenAPI 3.1 | JSON Schema 2020-12; Microsoft.OpenApi 2.0 |
| `.NET 11` | OpenAPI 3.2 | Microsoft.OpenApi 3.x |

```csharp
builder.Services.AddOpenApi(options =>
{
    options.OpenApiVersion = OpenApiSpecVersion.OpenApi3_1;   // pin when tooling lags
});
```

- `OpenApiSpecVersion` and the model types (`OpenApiDocument`, `OpenApiInfo`, ...) live in the `Microsoft.OpenApi`
  namespace from Microsoft.OpenApi 2.0 on (`Microsoft.OpenApi.Models` in `.NET 9`). Fix usings after upgrading.
- Pin the version explicitly in libraries and in CI that diffs documents; clients, gateways and code generators often
  trail the newest version. `.NET 11` made 3.2 the default, which is a behavioral breaking change.
- `.NET 10` schema changes with 3.1: nullable types no longer emit `nullable: true` (a `type` array including `null` is
  used instead), and nullable complex types use `oneOf` with `null`. `int`/`long` get a digit `pattern` when
  `NumberHandling` allows reading from strings (the web default); set `JsonNumberHandling.Strict` for plain
  `type: integer`.
- `.NET 11`: `QUERY` and other custom HTTP methods are described (a `query` field in 3.2; under
  `x-oai-additionalOperations` in 3.0 and 3.1; `additionalOperations` for other verbs in 3.2). Malformed method tokens are
  skipped. Every `Produces`/`ProducesResponseType` entry for the same status code is kept (multiple media types become
  separate content entries or `anyOf`). `FileContentResult` and `FileStreamResult` map to `type: string, format: binary`.
  `[Obsolete]` on endpoints, schemas and properties maps to `deprecated: true`. Server URL has no trailing slash when
  `PathBase` is empty.

## Endpoint metadata

Most of the document is inferred from handler signatures and `TypedResults`. Add intent with endpoint metadata:

```csharp
app.MapGet("/todos/{id:int}", GetTodoAsync)
    .WithName("GetTodo")
    .WithTags("Todos")
    .WithSummary("Gets a todo")
    .WithDescription("Returns 404 when the todo does not exist.")
    .Produces<Todo>(StatusCodes.Status200OK)
    .ProducesProblem(StatusCodes.Status404NotFound);

app.MapGet("/internal/ping", () => "pong").ExcludeFromDescription();
```

- `[EndpointSummary]`, `[EndpointDescription]` and `[Tags]` attributes do the same on handlers; `ExcludeFromDescription()`
  hides an endpoint.
- Prefer `Results<Ok<T>, NotFound>` return types over `Produces<T>`: the union is inferred automatically
  ([minimal-apis.md](minimal-apis.md#results-and-typedresults)).
- A `TypedResults.Problem(...)` return adds no response to the document, whatever its status; declare each one with
  `.ProducesProblem(status)`.
- Controllers: `[ProducesResponseType<T>(status)]`, `[Produces]`, `[Consumes]`, `[ApiExplorerSettings(IgnoreApi = true)]`.
  `ASP.NET Core 10`: `ProducesResponseType`, `Produces` and `ProducesDefaultResponseType` take a `Description`.
- `WithOpenApi()` (the `Microsoft.AspNetCore.OpenApi` extension that took a lambda over the operation) is deprecated
  in `.NET 10` (source incompatible). Replace it with `WithSummary`/`WithDescription`/`WithTags` or an operation
  transformer. Likewise `IncludeOpenAPIAnalyzers` and the MVC API analyzers are deprecated, and
  `Microsoft.Extensions.ApiDescription.Client` is deprecated; use a dedicated client generator such as Kiota or NSwag.

## Multiple documents

```csharp
builder.Services.AddOpenApi("v1");
builder.Services.AddOpenApi("internal", options =>
{
    options.ShouldInclude = description => description.GroupName == "internal";
});

app.MapOpenApi();                                  // /openapi/v1.json and /openapi/internal.json
app.MapGet("/admin/stats", StatsAsync).WithGroupName("internal");
```

- The default `ShouldInclude` includes endpoints with no group name plus those whose group name equals the document
  name; set the group name with `WithGroupName` or `[EndpointGroupName]`. Endpoints without a group name appear in every
  document.
- Use documents for audiences (public vs internal) and API versions ([controllers-web-api.md](controllers-web-api.md#api-versioning)).

## Transformers

Transformers modify the document, an operation or a schema. They run on every generation, in registration order.

```csharp
builder.Services.AddOpenApi(options =>
{
    options.AddDocumentTransformer((document, context, cancellationToken) =>
    {
        document.Info = new OpenApiInfo
        {
            Title = "Todos API",
            Version = "v1",
            Description = "Todo management endpoints."
        };
        return Task.CompletedTask;
    });

    options.AddOperationTransformer((operation, context, cancellationToken) =>
    {
        if (context.Description.ActionDescriptor.EndpointMetadata.OfType<IAuthorizeData>().Any())
        {
            operation.Description += " Requires authentication.";
        }

        return Task.CompletedTask;
    });

    options.AddSchemaTransformer((schema, context, cancellationToken) =>
    {
        if (context.JsonTypeInfo.Type == typeof(decimal))
        {
            schema.Description = "Monetary amount in the account currency.";
        }

        return Task.CompletedTask;
    });
});
```

- Class-based form for reuse and DI: implement `IOpenApiDocumentTransformer`, `IOpenApiOperationTransformer` or
  `IOpenApiSchemaTransformer` and register with `options.AddDocumentTransformer<MyTransformer>()` and the matching
  methods.
- Contexts expose the document name, the `ApiDescription` (operations), `JsonTypeInfo` and `JsonPropertyInfo`
  (schemas) and an `IServiceProvider`.
- `ASP.NET Core 10+`: transformer contexts expose `Document`; `context.GetOrCreateSchemaAsync(type, null, cancellationToken)`
  generates a schema, and `context.Document?.AddComponent(name, schema)` registers it (for example one shared error
  schema referenced by every operation). Endpoint-specific operation transformers (`AddOpenApiOperationTransformer`) customize a single
  endpoint without a global transformer.
- Microsoft.OpenApi 2.0 changes that hit transformers (`.NET 10`): `OpenApiAny` is replaced by `JsonNode`
  (`schema.Example = new JsonObject { ["id"] = 1 }`), `OpenApiSchema.Nullable` is gone (check
  `Type` includes `JsonSchemaType.Null`), and entities are interfaces such as `IOpenApiSchema`. Microsoft.OpenApi 3.x
  (`.NET 11`) is source incompatible again for anything beyond read-only inspection (setting extensions, walking nested
  schemas, constructing schemas) and binary incompatible for libraries compiled against 2.x; recompile against the
  new package.
- Keep transformers deterministic and cheap; they run per document request unless the document is cached
  ([below](#serving-securing-and-caching-the-document)).

## XML documentation comments

`ASP.NET Core 10+`: summaries, remarks and parameter docs flow into the document at compile time through a source
generator.

```xml
<PropertyGroup>
  <GenerateDocumentationFile>true</GenerateDocumentationFile>
</PropertyGroup>
```

```csharp
/// <summary>Sends a greeting.</summary>
/// <param name="name">The person to greet.</param>
static string Hello(string name) => $"Hello, {name}!";

app.MapGet("/hello", Hello);
```

- Comments on lambdas are not captured: use a named method or static method.
- XML on types referenced by an `[AsParameters]` parameter is used. XML files from referenced assemblies (for example a
  shared contracts project) are added through `<AdditionalFiles>`.
- Remove the generator's analyzer to disable it. A documented public API already needs XML docs in this skill's style
  rules ([../style/code-quality.md](../style/code-quality.md)), so enabling this is mostly free.

## Schema generation notes

- Schemas are derived with `System.Text.Json` metadata, so naming policy, `[JsonPropertyName]`, `[JsonConverter]`,
  polymorphism and `JsonStringEnumConverter` all affect the document. Configure with `ConfigureHttpJsonOptions`
  ([../runtime/json-serialization.md](../runtime/json-serialization.md)).
- Enums serialize as numbers unless a string-enum converter is registered; non-body enum parameters (query, route,
  form) keep their C# member names (`.NET 11`).
- Number and date formatting uses the invariant culture; the document is the same regardless of server culture.
- Array schema ids look like `stringArray` and `TodoArray` (`.NET 11`).
- Server-sent events (`TypedResults.ServerSentEvents`) emit `itemSchema` for `text/event-stream` (`.NET 11`).

## Serving, securing and caching the document

```csharp
builder.Services.AddOutputCache(options => options.AddBasePolicy(policy => policy.Expire(TimeSpan.FromMinutes(10))));
// ...
app.UseOutputCache();
app.MapOpenApi().RequireAuthorization("ApiTesterPolicy").CacheOutput();
```

- The endpoint is anonymous by default. Expose it only in Development, or protect it with a policy, if the API surface
  itself is sensitive.
- The document regenerates on every request so transformers can use request state. Cache it with output caching when it
  is static ([performance-caching-rate-limiting.md](performance-caching-rate-limiting.md#output-caching)).

## Build-time generation

Add `Microsoft.Extensions.ApiDescription.Server`. `dotnet build` then runs the app's entry point against a mock server
and writes the document(s) to disk.

```xml
<PropertyGroup>
  <OpenApiGenerateDocumentsOnBuild>true</OpenApiGenerateDocumentsOnBuild>
  <OpenApiDocumentsDirectory>$(MSBuildProjectDirectory)</OpenApiDocumentsDirectory>
  <OpenApiGenerateDocumentsOptions>--document-name v1 --file-name openapi --openapi-version OpenApi3_1</OpenApiGenerateDocumentsOptions>
  <OpenApiGenerationEnvironment>Development</OpenApiGenerationEnvironment>   <!-- .NET 11 -->
</PropertyGroup>
```

- `OpenApiGenerateDocumentsOptions` accepts `--file-name`, `--document-name` and `--openapi-version`. With several
  documents and a name other than `v1`, files are named `{ProjectName}_{DocumentName}.json`.
- Because the entry point actually runs, startup code (database connections, secrets, hosted services) executes. Guard
  it: `if (Assembly.GetEntryAssembly()?.GetName().Name != "GetDocument.Insider") { ... }`.
- Build-time output is JSON; build-time YAML is not supported (serve YAML at runtime instead).
- To see generation logs under the terminal logger use `dotnet build -tlp:v=d` or `--tl:off`.
- Typical uses: commit the contract and diff it in review, feed spec-based integration tests, generate clients.
- A contract test snapshots the shape a generated client depends on (paths, operations, parameters, status codes,
  schemas), projected out of the document, not the whole JSON: descriptions, server URLs and generator ordering change
  without breaking any client and make a full-document snapshot noisy.

## UI tools

ASP.NET Core ships no UI. Add one separately and point it at `/openapi/v1.json`:

| Tool | Package | Notes |
|---|---|---|
| Scalar | `Scalar.AspNetCore` (third party) | Common choice now; `app.MapScalarApiReference()` |
| Swagger UI | `Swashbuckle.AspNetCore.SwaggerUI` (third party) | Use only the UI half; document comes from the built-in generator |
| ReDoc | third party | Read-only reference docs |

- Swashbuckle was removed from the Web API templates in `.NET 9`; existing Swashbuckle apps keep working and can migrate
  document generation to the built-in package first, UI later.
- Limit the UI to Development or put it behind authorization. `Microsoft.AspNetCore.Grpc.Swagger` is deprecated from
  `.NET 11` ([realtime-signalr-grpc.md](realtime-signalr-grpc.md)).

## Migration notes

| From | To | Action |
|---|---|---|
| Swashbuckle document generation | `AddOpenApi` | Replace `AddSwaggerGen` options with transformers; schema ids differ |
| `WithOpenApi(...)` | metadata methods or transformers | Deprecated in `.NET 10` |
| OpenAPI 3.0 documents (the `.NET 9` default) | 3.1 (the `.NET 10` default) | On upgrading to `.NET 10`: review nullable output and numeric `pattern` |
| OpenAPI 3.1 documents (the `.NET 10` default) | 3.2 (the `.NET 11` default) | On upgrading to `.NET 11`: pin `OpenApiVersion` if consumers lag; update transformers for Microsoft.OpenApi 3.x |
| `Microsoft.OpenApi.Models` usings | `Microsoft.OpenApi` | Namespace flattened in 2.0 |

## Performance

- The runtime endpoint regenerates the document on every request. Cache it with output caching when transformers do not
  depend on request state, or serve a build-time file as a static asset instead.
- Build-time generation (`Microsoft.Extensions.ApiDescription.Server`) moves the cost out of the running app and gives a
  reviewable artifact; the app then needs no runtime `MapOpenApi` in production.
- Map the endpoint only where needed (`IsDevelopment()` or behind authorization) so production never pays for, or
  exposes, generation.
- Keep transformers cheap and allocation-light; they run for every document, operation and schema on each generation.
  Schema transformers run per type, so avoid I/O or reflection scans inside them.
- Use `ShouldInclude` and separate documents to keep each document small when an API has distinct audiences.
- The package supports trimming and Native AOT; the schema generator reads `System.Text.Json` metadata, so register a
  source-generated `JsonSerializerContext` for AOT ([../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md)).
- `.NET 10`: XML comment extraction happens at compile time through a source generator, not by reading XML files at
  runtime.

## Sources

- [Generate OpenAPI documents](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/aspnetcore-openapi)
- [Customize OpenAPI documents](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/customize-openapi)
- [Use the generated OpenAPI documents](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/openapi/using-openapi-documents)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [What's new in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-11)
- [Breaking changes in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/10/overview)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [ProblemHttpResult source (metadata)](https://github.com/dotnet/aspnetcore/blob/main/src/Http/Http.Results/src/ProblemHttpResult.cs)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
