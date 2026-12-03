# Controllers and Web API

MVC controllers for HTTP APIs: `[ApiController]` behaviors, binding and validation, filters, content negotiation, problem details, versioning.
Applies to: ASP.NET Core 6–11 (Razor views and Razor Pages are out of scope; use the `razor` skill)

## Contents

- [Controllers or minimal APIs](#controllers-or-minimal-apis)
- [Setup](#setup)
- [ApiController behaviors](#apicontroller-behaviors)
- [Writing controllers](#writing-controllers)
- [Model binding and validation](#model-binding-and-validation)
- [Filters](#filters)
- [Content negotiation and formatters](#content-negotiation-and-formatters)
- [ProblemDetails integration](#problemdetails-integration)
- [JSON Patch](#json-patch)
- [API versioning](#api-versioning)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Controllers or minimal APIs

| Choose controllers when | Choose minimal APIs when |
|---|---|
| You need MVC filters (action, result, resource, exception) and filter ordering | Endpoints are small, flat and handler-focused |
| You rely on rich model binding, `ModelState`, `IValidatableObject`, custom model binders | Startup time, memory or Native AOT matter |
| An existing MVC codebase, conventions or `ApiExplorer` customizations exist | You want `TypedResults` and `Results<…>` return types end to end |
| Content negotiation across JSON and XML is a real requirement | JSON in, JSON out is enough |

- Both models share routing, middleware, authentication, authorization, OpenAPI and `ProblemDetails`; they can live in
  one app. Minimal API reference: [minimal-apis.md](minimal-apis.md).
- Controllers are not trim-safe and not supported by Native AOT (`AddControllers` raises trim warnings):
  [../aot/aspnetcore-and-hosting-aot.md](../aot/aspnetcore-and-hosting-aot.md).

## Setup

```csharp
WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
builder.Services.AddControllers()
    .AddJsonOptions(options => options.JsonSerializerOptions.DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull);
builder.Services.AddProblemDetails();

WebApplication app = builder.Build();
app.UseExceptionHandler();
app.UseAuthentication();
app.UseAuthorization();
app.MapControllers();
app.Run();
```

Use `AddControllers()` for APIs (no views). `AddControllersWithViews()` and Razor Pages belong to the `razor` skill.
`ASP.NET Core 11` removed the MVC compatibility options; delete any `SetCompatibilityVersion` leftovers.
`IActionContextAccessor` is obsolete from `.NET 10`; pass what you need explicitly.

## ApiController behaviors

`[ApiController]` on a controller (or assembly) enables:

| Behavior | Detail |
|---|---|
| Attribute routing required | Conventional routes are not applied to the controller |
| Automatic HTTP 400 | Invalid `ModelState` returns `ValidationProblemDetails` without checking `ModelState.IsValid` |
| Binding source inference | Complex types come from the body; `IFormFile` types from the form; route-matching names from the route; everything else from the query |
| `multipart/form-data` inference | Inferred for `IFormFile` parameters |
| Problem details for errors | 400+ results without a body are mapped to `ProblemDetails` |

```csharp
builder.Services.AddControllers().ConfigureApiBehaviorOptions(options =>
{
    options.SuppressModelStateInvalidFilter = false;           // true disables automatic 400
    options.SuppressInferBindingSourcesForParameters = false;  // true requires explicit [From*]
    options.SuppressMapClientErrors = false;                   // true disables ProblemDetails mapping
    options.InvalidModelStateResponseFactory = context => new BadRequestObjectResult(
        new ValidationProblemDetails(context.ModelState));
    options.ClientErrorMapping[StatusCodes.Status404NotFound].Link = "https://example.com/errors/not-found";
});
```

- Only one `[FromBody]`-inferred parameter per action: the body can be read once.
- Prefer explicit `[FromBody]`, `[FromQuery]`, `[FromRoute]`, `[FromServices]` on public contracts so a signature change
  cannot silently change the source.
- `DisableImplicitFromServicesParameters` turns off inferring registered services as `[FromServices]` when you want
  them bound some other way.

## Writing controllers

```csharp
[ApiController]
[Route("api/[controller]")]
[Produces("application/json")]
public sealed class TodosController(ITodoService todos) : ControllerBase
{
    [HttpGet("{id:int}", Name = nameof(GetAsync))]
    [ProducesResponseType<Todo>(StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status404NotFound)]
    public async Task<ActionResult<Todo>> GetAsync(int id, CancellationToken cancellationToken)
    {
        Todo? todo = await todos.FindAsync(id, cancellationToken);
        return todo is null ? NotFound() : todo;
    }

    [HttpPost]
    [ProducesResponseType<Todo>(StatusCodes.Status201Created)]
    [ProducesResponseType<ValidationProblemDetails>(StatusCodes.Status400BadRequest)]
    public async Task<ActionResult<Todo>> CreateAsync(CreateTodo request, CancellationToken cancellationToken)
    {
        Todo todo = await todos.CreateAsync(request, cancellationToken);
        return CreatedAtRoute(nameof(GetAsync), new { id = todo.Id }, todo);
    }
}
```

- Derive from `ControllerBase`, not `Controller` (that adds view support).
- Return `ActionResult<T>` so the body type is documented and `T` converts implicitly; return `IActionResult` only
  when there is no useful body type. Do not return `Task<ActionResult>` plus `.Result` blocking calls.
- A `CancellationToken` parameter binds to `RequestAborted`; accept it and pass it down. Name async actions with the
  `Async` suffix, but note MVC strips `Async` from action names by default (`SuppressAsyncSuffixInActionNames` is
  `true`), so `CreatedAtAction(nameof(GetAsync), ...)` does not resolve. Give the target a route `Name` and use
  `CreatedAtRoute`, as above.
- Prefer thin controllers: parse, call a service, map the result. Keep `ModelState` out of services.
- `ASP.NET Core 10`: `ProducesResponseType`, `Produces` and `ProducesDefaultResponseType` accept `Description` for OpenAPI.
- Controllers added to `MapControllers()` accept endpoint conventions: `.RequireAuthorization()`, `.RequireRateLimiting(...)`,
  `.AddEndpointFilter(...)`, `.CacheOutput()`.
- Large uploads: `[RequestSizeLimit(n)]`, `[DisableRequestSizeLimit]`, `[RequestFormLimits]`; Kestrel's default body
  limit is about 28.6 MB ([hosting-middleware-routing.md](hosting-middleware-routing.md#kestrel)).

## Model binding and validation

- Sources, in attribute form: `[FromRoute]`, `[FromQuery]`, `[FromHeader]`, `[FromBody]`, `[FromForm]`, `[FromServices]`,
  `[FromKeyedServices]` (`.NET 8`). Use `[Bind]` sparingly; `[BindNever]` and `[BindRequired]` guard properties.
- Bind to dedicated request DTOs (records with `required`/`init`), never to EF entities, to prevent over-posting.
- DataAnnotations attributes and `IValidatableObject` run during binding; `[ApiController]` turns failures into 400.
- With nullable reference types enabled, non-nullable reference properties are implicitly `[Required]` for validation.
  A missing property in the JSON then yields a 400 you did not annotate; make the property nullable when it is optional,
  or set `SuppressImplicitRequiredAttributeForNonNullableReferenceTypes = true` on `MvcOptions` to opt out.
- Body deserialization uses `System.Text.Json` by default; `Microsoft.AspNetCore.Mvc.NewtonsoftJson` is an explicit
  opt-in (`AddNewtonsoftJson()`) for legacy behaviors. Source-generated contexts do not apply to MVC formatters.
- Validation that needs I/O (uniqueness, existence) belongs in the service layer or an async filter, not in attributes.
  The `AddValidation()` pipeline of minimal APIs (`.NET 10`) is separate from MVC model validation.

## Filters

Pipeline order per request (outer to inner, then back out):

1. Authorization filters (`IAuthorizationFilter`, `[Authorize]`)
2. Resource filters (`IResourceFilter`): wrap model binding, result and the rest; good for caching and short-circuit
3. Model binding
4. Action filters (`IActionFilter`, `IAsyncActionFilter`): before and after the action method
5. The action method
6. Exception filters (`IExceptionFilter`): unhandled exceptions from binding, action filters and the action
7. Result filters (`IResultFilter`): around execution of the result
8. Result execution (formatters)

```csharp
public sealed class AuditFilter(IAuditLog audit) : IAsyncActionFilter
{
    public async Task OnActionExecutionAsync(ActionExecutingContext context, ActionExecutionDelegate next)
    {
        ActionExecutedContext executed = await next();
        await audit.WriteAsync(context.ActionDescriptor.DisplayName, executed.Exception is null, context.HttpContext.RequestAborted);
    }
}

builder.Services.AddScoped<AuditFilter>();
builder.Services.AddControllers(options => options.Filters.Add<AuditFilter>());   // global
// or [ServiceFilter(typeof(AuditFilter))] / [TypeFilter(typeof(AuditFilter))] on a controller or action
```

- Scope order: global, then controller, then action for the "before" side, reversed for "after". Override with
  `IOrderedFilter.Order` (lower runs first on the way in).
- Implement the sync or the async interface of a stage, never both. To short-circuit, set `context.Result`.
- Filters as attributes cannot take constructor DI; use `[ServiceFilter]` (resolved from the container, needs
  registration) or `[TypeFilter]` (activated with DI args).
- Exception filters do not see exceptions thrown inside result filters or middleware. Prefer `UseExceptionHandler` and
  `IExceptionHandler` for cross-cutting error handling ([errors-problem-details-health.md](errors-problem-details-health.md)).
- Apply minimal-API-style endpoint filters to controllers with `MapControllers().AddEndpointFilter(...)` when you want
  one implementation for both models.

## Content negotiation and formatters

- The `Accept` header picks the output formatter. By default only JSON is registered and an unsupported `Accept` falls
  back to JSON. Set `MvcOptions.ReturnHttpNotAcceptable = true` to return 406 instead. Browsers' `Accept: */*` is ignored
  unless `RespectBrowserAcceptHeader` is set.
- Add XML with `AddXmlSerializerFormatters()` (or `AddXmlDataContractSerializerFormatters()`); it is not AOT-safe.
- Constrain per action with `[Produces("application/json")]` and `[Consumes("application/json")]`; a mismatched
  `Content-Type` yields 415.
- `string` results use the text formatter; a `null` object result becomes 204 through `HttpNoContentOutputFormatter`
  (remove it with `options.OutputFormatters.RemoveType<HttpNoContentOutputFormatter>()` if you prefer a JSON `null`).
- Configure JSON with `AddJsonOptions` or, for shared minimal-API and controller defaults, remember they use different
  option instances: controllers use MVC's JSON options, minimal APIs use `ConfigureHttpJsonOptions`. Set both when you
  need identical output ([../runtime/json-serialization.md](../runtime/json-serialization.md)).

## ProblemDetails integration

- `[ApiController]` maps error status codes to `ProblemDetails` through `ProblemDetailsFactory`; `ControllerBase.Problem()`
  and `ValidationProblem()` use it.
- Register `AddProblemDetails()` so `UseExceptionHandler()` and `UseStatusCodePages()` also emit problem details for
  unhandled exceptions and empty 4xx/5xx responses; add data with `CustomizeProblemDetails`.
- Customize in one of three ways: `IProblemDetailsService` and `CustomizeProblemDetails`, a custom
  `ProblemDetailsFactory` registered as a transient service, or `ApiBehaviorOptions.ClientErrorMapping`.
- The error endpoint action behind `UseExceptionHandler("/error")` must not carry an HTTP verb attribute, should allow
  anonymous access, and should be hidden from OpenAPI with `[ApiExplorerSettings(IgnoreApi = true)]`.

Full treatment: [errors-problem-details-health.md](errors-problem-details-health.md#problem-details).

## JSON Patch

`ASP.NET Core 10+`: `Microsoft.AspNetCore.JsonPatch.SystemTextJson` provides `JsonPatchDocument<T>` on
`System.Text.Json`, much faster and lighter than the Newtonsoft-based package.

```csharp
[HttpPatch("{id:int}")]
public async Task<ActionResult<Person>> PatchAsync(int id, JsonPatchDocument<Person> patch, CancellationToken cancellationToken)
{
    Person? person = await people.FindAsync(id, cancellationToken);
    if (person is null)
    {
        return NotFound();
    }

    patch.ApplyTo(person);           // mutates in place; discard changes yourself if any operation failed
    await people.SaveAsync(person, cancellationToken);
    return person;
}
```

- Not a drop-in replacement: no dynamic types such as `ExpandoObject`.
- JSON Patch has inherent risks: validate the document (limit `copy` operations and size), patch a DTO that exposes only
  safe properties, re-validate after applying, and require authentication and authorization on the endpoint.

## API versioning

Versioning is not built in; the standard solution is the third-party `Asp.Versioning` family (Microsoft-sponsored,
maintained outside the framework): `Asp.Versioning.Mvc`, `Asp.Versioning.Mvc.ApiExplorer` (controllers) and
`Asp.Versioning.Http` (minimal APIs).

```csharp
builder.Services.AddApiVersioning(options =>
    {
        options.DefaultApiVersion = new ApiVersion(1, 0);
        options.AssumeDefaultVersionWhenUnspecified = true;
        options.ReportApiVersions = true;
        options.ApiVersionReader = new UrlSegmentApiVersionReader();   // or HeaderApiVersionReader("X-Api-Version")
    })
    .AddMvc()
    .AddApiExplorer(options => options.GroupNameFormat = "'v'VVV");

[ApiController]
[ApiVersion("1.0")]
[ApiVersion("2.0")]
[Route("api/v{version:apiVersion}/[controller]")]
public sealed class OrdersController : ControllerBase { }
```

- Prefer URL-segment or header versioning for APIs; query-string versioning is fine but easier to forget. Mark retired
  versions with `[ApiVersion("1.0", Deprecated = true)]`.
- Combine with OpenAPI documents per version through the group name and `ShouldInclude`: [openapi.md](openapi.md#multiple-documents).
- Do not version by copying controllers; extract shared logic into services and keep per-version contracts as separate DTOs.

## Performance

- Use `AddControllers()` rather than `AddControllersWithViews()` for APIs: no view engine or view-related services.
- Keep actions async end to end and pass the `CancellationToken`; blocking calls starve the thread pool.
- Controllers use runtime reflection, are not trim-safe and not Native AOT compatible; choose minimal APIs when startup
  time, memory or AOT matter ([minimal-apis.md](minimal-apis.md#performance)).
- Prefer the `System.Text.Json` formatters (default). `Microsoft.AspNetCore.JsonPatch.SystemTextJson` (`.NET 10`) is
  far lighter than the Newtonsoft-based patch package: Microsoft's benchmarks show roughly 3 KB versus 25 KB allocated
  and microseconds versus hundreds of microseconds when applying a patch.
- Fewer and cheaper filters: each global filter runs on every request. Scope filters to controllers or actions that need
  them, and avoid per-request DI resolution of heavy services inside filters.
- Return `IAsyncEnumerable<T>` for large sequences instead of building lists, and map to DTOs with only the needed columns.
- Output caching works on controller actions through `[OutputCache]`/`CacheOutput()`
  ([performance-caching-rate-limiting.md](performance-caching-rate-limiting.md#output-caching)); avoid XML formatters
  unless clients need them.

## Pitfalls

- A `[ApiController]` action with two complex parameters throws `InvalidOperationException` (two inferred body sources).
- `ModelState` checks in actions are redundant under `[ApiController]`; custom checks should add errors then return
  `ValidationProblem(ModelState)`.
- `Order` on filters interacts with scope; test the actual order instead of guessing.
- Returning EF entities leaks columns and serialization cycles; map to DTOs.
- Synchronous I/O in actions starves the thread pool; stay async.

## Sources

- [Create web APIs with ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/web-api/)
- [Filters in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/controllers/filters)
- [Handle errors in ASP.NET Core APIs](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/error-handling-api)
- [Format response data in ASP.NET Core Web API](https://learn.microsoft.com/en-us/aspnet/core/web-api/advanced/formatting)
- [What's new in ASP.NET Core 10](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0)
- [Breaking changes in ASP.NET Core 11](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/11/overview)
- [Asp.Versioning on GitHub](https://github.com/dotnet/aspnet-api-versioning)

Verified against .NET SDK 11.0.100 documentation (C# 15, .NET 11) on 2026-12-02.
