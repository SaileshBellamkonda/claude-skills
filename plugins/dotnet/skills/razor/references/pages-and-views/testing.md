# Testing Razor Pages and MVC views

Integration tests with `WebApplicationFactory<TEntryPoint>` (HTML assertions, antiforgery tokens, AngleSharp), unit tests
for `PageModel` classes, and tests for view components and tag helpers. Component tests are in
[../components/testing.md](../components/testing.md).

Applies to: ASP.NET Core 2.1 - 10 (`public partial class Program` generated automatically from `.NET 10`)

## Contents

- [Strategy](#strategy)
- [Integration test setup](#integration-test-setup)
- [Replacing services](#replacing-services)
- [Asserting HTML](#asserting-html)
- [POST with antiforgery tokens](#post-with-antiforgery-tokens)
- [Authenticated requests](#authenticated-requests)
- [Unit-testing PageModels](#unit-testing-pagemodels)
- [View components](#view-components)
- [Tag helpers](#tag-helpers)
- [Performance](#performance)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Strategy

| Layer | Test kind | Why |
|---|---|---|
| Routing, binding, validation, rendering, antiforgery, authorization | Integration (`WebApplicationFactory`) | These only exist in the real pipeline |
| Business logic | Unit tests on services | Keep logic out of `PageModel` |
| `PageModel` branching (`Page()` vs redirect, `ModelState`) | Unit tests with a hand-built `PageContext` | Fast, no server |
| Tag helpers | Unit tests on `Process` / `ProcessAsync` | Pure input and output |
| View components | Test the service; integration-test the rendered view | The view needs the view engine |

Keep unit and integration tests in **separate projects**. This skill authors tests; running them is left to the user or the
project's test runner.

## Integration test setup

The test project references `Microsoft.AspNetCore.Mvc.Testing` and uses `Microsoft.NET.Sdk.Web`. A factory bootstraps the
app in-memory on a `TestServer`.

```csharp
public class PagesTests : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly WebApplicationFactory<Program> _factory;

    public PagesTests(WebApplicationFactory<Program> factory)
    {
        _factory = factory;
    }

    [Fact]
    public async Task Get_Index_ReturnsHtml()
    {
        // Arrange
        HttpClient client = _factory.CreateClient();

        // Act
        HttpResponseMessage response = await client.GetAsync("/");

        // Assert
        response.EnsureSuccessStatusCode();
        Assert.Equal("text/html; charset=utf-8", response.Content.Headers.ContentType?.ToString());
    }
}
```

- `TEntryPoint` is normally `Program`. `.NET 10` generates `public partial class Program` when you do not declare it and
  an analyzer asks you to remove an explicit declaration; before `.NET 10`, add `public partial class Program { }` to the
  app so the test project can reference it.
- `IClassFixture<T>` shares one factory per test class; app state (singletons, in-memory stores) is shared too.
- The content root is inferred so pages and static files are found: `Mvc.Testing` reads
  `WebApplicationFactoryContentRootAttribute` on the test assembly, and falls back to locating the solution file.
- `WebApplicationFactoryClientOptions` defaults: `AllowAutoRedirect = true`, `BaseAddress = http://localhost`,
  `HandleCookies = true`, `MaxAutomaticRedirections = 7`. Set `BaseAddress = new Uri("https://localhost")` to avoid HTTPS
  redirection warnings in the logs.

Set `AllowAutoRedirect = false` in `CreateClient(new WebApplicationFactoryClientOptions { ... })` to assert a redirect itself.

A custom factory (derive from `WebApplicationFactory<Program>`, override `ConfigureWebHost`) sets the environment with
`builder.UseEnvironment("Development")` and replaces services once for many tests.

## Replacing services

`WithWebHostBuilder` scopes a change to one test. `ConfigureTestServices` runs **after** the app's own registrations, so it
overrides them.

```csharp
HttpClient client = _factory.WithWebHostBuilder(builder =>
{
    builder.ConfigureTestServices(services =>
    {
        services.AddScoped<IProductService, FakeProductService>();
    });
}).CreateClient();
```

For a database, remove the app's registrations and use an in-memory **SQLite** connection kept open for the test lifetime
(SQLite is recommended over the EF Core in-memory provider because it behaves like a relational database):

```csharp
SqliteConnection connection = new("DataSource=:memory:");
connection.Open();   // keep it open for the factory lifetime; dispose it with the fixture

builder.ConfigureServices(services =>
{
    ServiceDescriptor? descriptor = services.SingleOrDefault(
        d => d.ServiceType == typeof(IDbContextOptionsConfiguration<AppDbContext>));

    if (descriptor is not null)
    {
        services.Remove(descriptor);
    }

    services.AddDbContext<AppDbContext>(options => options.UseSqlite(connection));
});
```

The descriptor type (`IDbContextOptionsConfiguration<T>`) matches current EF Core; older versions register
`DbContextOptions<T>`. Seed data after building the factory's service provider.

## Asserting HTML

Parse the response and query it; do not compare whole-page strings. AngleSharp is one parser (a third-party package, not
required); Html Agility Pack or direct string checks also work.

```csharp
internal static class HtmlHelpers
{
    public static async Task<IHtmlDocument> GetDocumentAsync(HttpResponseMessage response)
    {
        string content = await response.Content.ReadAsStringAsync();
        HtmlParser parser = new();

        return await parser.ParseDocumentAsync(content);
    }
}
```

```csharp
[Fact]
public async Task Get_Details_RendersProductName()
{
    HttpClient client = _factory.CreateClient();

    HttpResponseMessage response = await client.GetAsync("/Products/Details/1");
    IHtmlDocument document = await HtmlHelpers.GetDocumentAsync(response);

    Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    Assert.Equal("Widget", document.QuerySelector("h1")?.TextContent);
    Assert.NotNull(document.QuerySelector("form[method='post']"));
}
```

Assert status codes, headers (`Location`, `Cache-Control`) and the elements that matter (headings, form fields, validation
messages).

## POST with antiforgery tokens

Every POST to a Razor Page must pass antiforgery validation, so a test must:

1. `GET` the page.
2. Read the request verification token from the hidden field; the antiforgery cookie is kept by the client
   (`HandleCookies` is on by default, so use the same `HttpClient`).
3. `POST` the token together with the form fields.

```csharp
[Fact]
public async Task Post_ValidInput_RedirectsToIndex()
{
    HttpClient client = _factory.CreateClient(new WebApplicationFactoryClientOptions
    {
        AllowAutoRedirect = false
    });

    HttpResponseMessage getResponse = await client.GetAsync("/Tasks/Create");
    IHtmlDocument document = await HtmlHelpers.GetDocumentAsync(getResponse);
    string token = document.QuerySelector<IHtmlInputElement>("input[name='__RequestVerificationToken']")!.Value;

    FormUrlEncodedContent form = new(new Dictionary<string, string>
    {
        ["__RequestVerificationToken"] = token,
        ["Input.Title"] = "Write tests"
    });

    HttpResponseMessage postResponse = await client.PostAsync("/Tasks/Create", form);

    Assert.Equal(HttpStatusCode.Redirect, postResponse.StatusCode);
    Assert.Equal("/Tasks", postResponse.Headers.Location?.OriginalString);
}
```

- Field names follow the generated names (`Input.Title`, not `Title`) and handlers use `?handler=Name` or a `handler` form
  value.
- Posting invalid data should return **200** with the page re-rendered and validation messages, not a redirect: assert the
  messages.

## Authenticated requests

Register a test authentication scheme so the real login is not required:

```csharp
public class TestAuthHandler : AuthenticationHandler<AuthenticationSchemeOptions>
{
    public TestAuthHandler(IOptionsMonitor<AuthenticationSchemeOptions> options, ILoggerFactory logger, UrlEncoder encoder)
        : base(options, logger, encoder)
    {
    }

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        ClaimsIdentity identity = new([new Claim(ClaimTypes.Name, "tester")], "Test");

        return Task.FromResult(AuthenticateResult.Success(
            new AuthenticationTicket(new ClaimsPrincipal(identity), "Test")));
    }
}
```

```csharp
builder.ConfigureTestServices(services =>
{
    services.AddAuthentication("Test").AddScheme<AuthenticationSchemeOptions, TestAuthHandler>("Test", _ => { });
});
```

Also test the anonymous case: with `AllowAutoRedirect = false` a protected page returns a login redirect or 401/403.

## Unit-testing PageModels

Build a `PageContext`, `TempData` and `ModelState`, call the handler, assert the result type. The examples use NSubstitute.

```csharp
public class CreateModelTests
{
    [Fact]
    public async Task OnPostAsync_InvalidModel_ReturnsPage()
    {
        // Arrange
        ITaskService service = Substitute.For<ITaskService>();
        CreateModel model = CreatePageModel(service);
        model.ModelState.AddModelError("Input.Title", "Required");

        // Act
        IActionResult result = await model.OnPostAsync(CancellationToken.None);

        // Assert
        Assert.IsType<PageResult>(result);
        await service.DidNotReceive().CreateAsync(Arg.Any<TaskInput>(), Arg.Any<CancellationToken>());
    }

    [Fact]
    public async Task OnPostAsync_ValidModel_RedirectsAndSetsMessage()
    {
        ITaskService service = Substitute.For<ITaskService>();
        CreateModel model = CreatePageModel(service);

        IActionResult result = await model.OnPostAsync(CancellationToken.None);

        RedirectToPageResult redirect = Assert.IsType<RedirectToPageResult>(result);
        Assert.Equal("./Index", redirect.PageName);
        Assert.Equal("Saved.", model.StatusMessage);
    }

    private static CreateModel CreatePageModel(ITaskService service)
    {
        DefaultHttpContext httpContext = new();
        ModelStateDictionary modelState = new();
        ActionContext actionContext = new(httpContext, new RouteData(), new PageActionDescriptor(), modelState);
        ViewDataDictionary viewData = new(new EmptyModelMetadataProvider(), modelState);

        return new CreateModel(service)
        {
            PageContext = new PageContext(actionContext) { ViewData = viewData },
            TempData = new TempDataDictionary(httpContext, Substitute.For<ITempDataProvider>())
        };
    }
}
```

- `ModelState` is not populated by binding in a unit test: add errors yourself or validate the bound type separately with
  `Validator.TryValidateObject`. Real routing, binding and antiforgery belong in integration tests.

## View components

Put the logic in an injected service and unit-test that service; keep the component a thin adapter. Test the rendered
output through the real view engine with an integration test of a page that includes the component:

```csharp
[Fact]
public async Task Todos_RendersPriorityList()
{
    HttpClient client = _factory.CreateClient();

    HttpResponseMessage response = await client.GetAsync("/Todos");
    IHtmlDocument document = await HtmlHelpers.GetDocumentAsync(response);

    Assert.NotEmpty(document.QuerySelectorAll("ul li"));
}
```

- A component that returns `Content(...)` needs no view context and can be invoked directly:
  `IViewComponentResult result = await component.InvokeAsync(...)` and assert `ContentViewComponentResult`.
- A component that returns `View(...)` needs a populated `ViewComponentContext` (with `ViewData`) before `InvokeAsync`; the
  integration test avoids that setup and exercises the view search path too.

## Tag helpers

Create the context and output by hand, call `Process`/`ProcessAsync`, assert the output.

```csharp
[Fact]
public async Task ProcessAsync_RendersMailto()
{
    EmailTagHelper helper = new();
    TagHelperContext context = new(
        tagName: "email",
        allAttributes: new TagHelperAttributeList(),
        items: new Dictionary<object, object>(),
        uniqueId: "test");
    TagHelperOutput output = new(
        "email",
        new TagHelperAttributeList(),
        (useCachedResult, encoder) =>
        {
            TagHelperContent content = new DefaultTagHelperContent();
            content.SetContent("support");

            return Task.FromResult(content);
        });

    await helper.ProcessAsync(context, output);

    Assert.Equal("a", output.TagName);
    Assert.Equal("mailto:support@contoso.com", output.Attributes["href"].Value);
    Assert.Equal("support@contoso.com", output.Content.GetContent());
}
```

Test `ModelExpression` binding through an integration test of a page that uses the helper.

## Performance

- Integration tests run on an in-memory `TestServer` (no network); share one factory per test class through
  `IClassFixture<T>` instead of building a host per test.
- Use `WithWebHostBuilder` only for tests that need different services or configuration.
- Keep slow, external dependencies out of the loop: replace them in `ConfigureTestServices` and use in-memory SQLite.

## Pitfalls

- Using a fresh `HttpClient` for the POST: the antiforgery cookie from the GET is lost and the token is rejected.
- Leaving `AllowAutoRedirect` on and asserting `200` after a post-redirect-get: that asserts the target page.
- Shared factory state leaking between tests: use `WithWebHostBuilder` or a per-test database.
- Asserting on whole-page HTML strings; assert on elements.
- Calling real external services from integration tests: replace them in `ConfigureTestServices`.

## Sources

- [Integration tests in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/test/integration-tests?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 10 (testing apps with top-level statements)](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0)
- [Test controller logic in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/controllers/testing?view=aspnetcore-10.0)
- [Razor Pages architecture and concepts](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/?view=aspnetcore-10.0)
- [Author Tag Helpers in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/authoring?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
