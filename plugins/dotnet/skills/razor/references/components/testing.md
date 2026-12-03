# Testing Razor Components

Component unit tests with bUnit (third party), testing forms, server-side tests with `WebApplicationFactory`, and
end-to-end tests with Playwright.
Applies to: .NET 8–10; bUnit 2.x API (the `BunitContext` generation).

## Contents

- [Choosing a test level](#choosing-a-test-level)
- [bUnit setup](#bunit-setup)
- [Rendering and parameters](#rendering-and-parameters)
- [Services, JS interop, authorization, navigation](#services-js-interop-authorization-navigation)
- [Assertions and waiting](#assertions-and-waiting)
- [Testing EditForms](#testing-editforms)
- [WebApplicationFactory](#webapplicationfactory)
- [End-to-end with Playwright](#end-to-end-with-playwright)
- [Sources](#sources)

## Choosing a test level

| Level | Tool | Covers |
|---|---|---|
| Component unit | bUnit | markup, parameters, events, state, injected services, JS interop calls (mocked) |
| Server integration | `WebApplicationFactory<TEntryPoint>` | DI, middleware, endpoints, static SSR responses, antiforgery, auth |
| End to end | Playwright for .NET | real browser: render modes, enhanced navigation, SignalR/WebAssembly, CSS and JS |

- Learn names bUnit (a third-party library, not supported or maintained by Microsoft) as an example unit-testing library
  for components and Playwright for .NET as an example end-to-end framework.
- bUnit renders components directly: no HTTP pipeline, so `[SupplyParameterFromForm]` posts, antiforgery, enhanced
  navigation, prerendering and render-mode boundaries are **not** exercised. Cover those with integration or E2E tests.
- Keep logic in services and test it with plain unit tests; test components for wiring and markup.
- The Learn testing page still shows the bUnit 1.x API (`TestContext`, `RenderComponent`); use the 2.x names below.

## bUnit setup

- Package `bunit` (one package in 2.x). Targets `net8.0` and later (includes `net10.0`). Check NuGet for the current
  version.
- Template: `dotnet new install bunit.template`, then
  `dotnet new bunit --framework xunitv3 --sdk net10.0 -o MyApp.Tests` (`--framework`: `xunit`, `xunitv3`, `nunit`,
  `mstest`).
- Test project SDK `Microsoft.NET.Sdk.Razor` when `.razor` test files are used. Include `Microsoft.NET.Test.Sdk` and the
  runner packages for your framework (xUnit v3 also needs `<OutputType>Exe</OutputType>`). TUnit works with `.cs` tests
  only (not `.razor` test files).
- NUnit: `[FixtureLifeCycle(LifeCycle.InstancePerTestCase)]`.

```csharp
public sealed class CounterTests : BunitContext
{
    [Fact]
    public void ClickIncrementsCount()
    {
        IRenderedComponent<Counter> cut = Render<Counter>();

        cut.Find("button").Click();

        cut.Find("p[role=status]").MarkupMatches("<p role=\"status\">Current count: 1</p>");
    }
}
```

- Derive from `BunitContext` (it implements `IAsyncDisposable`), or create `using BunitContext ctx = new();`.
- `.razor` tests: `@inherits BunitContext`, add `_Imports.razor` with `@using Bunit`, and
  `IRenderedComponent<Counter> cut = Render(@<Counter />);` (wrap multiple roots in `<text>`).

### 2.x renames (when upgrading from 1.x)

| 1.x | 2.x |
|---|---|
| `TestContext` | `BunitContext` |
| `RenderComponent<T>()`, `SetParametersAndRender` | `Render<T>()` |
| `FakeNavigationManager` | `BunitNavigationManager` |
| `FakeJSRuntime`, `FakeAuthorizationContext`, `FakeAuthenticationStateProvider` | `BunitJSRuntime`, `BunitAuthorizationContext`, `BunitAuthenticationStateProvider` |
| `ComponentParameterFactory`, `IRenderedFragment`, non-generic `IRenderedComponent` | removed; use `IRenderedComponent<T>` |
| `DisposeComponents` | `DisposeComponentsAsync` |
| `FindAll(css, ...)` with the auto-refresh option | option removed; call `FindAll` again for a fresh collection |

## Rendering and parameters

```csharp
IRenderedComponent<Alert> cut = Render<Alert>(parameters => parameters
    .Add(p => p.Severity, "warning")
    .AddChildContent("<p>Disk almost full</p>")
    .Add(p => p.OnDismiss, () => dismissed = true));
```

| Builder call | Use |
|---|---|
| `Add(p => p.Prop, value)` | parameter or cascading parameter by expression |
| `AddChildContent("<b>x</b>")`, `AddChildContent<TChild>(...)` | `ChildContent` |
| `Add(p => p.Template, value => $"<b>{value}</b>")`, `Add<TChild, TValue>(...)` | `RenderFragment<T>` template parameters (markup string or child component) |
| `AddUnmatched(name, value)` | `CaptureUnmatchedValues` |
| `Bind(p => p.Value, current, v => current = v)` | two-way (`@bind-Value`) parameters |

- Do not set parameters through `cut.Instance`; re-render with new parameters instead.
- `[SupplyParameterFromQuery]` values come from the navigation manager: build the URL with
  `GetUriWithQueryParameter` and `NavigateTo` on `BunitNavigationManager`, not `Add`.
- Interactivity: there is no hosting model, so event handlers run without a render mode. A component that reads
  `RendererInfo` throws `MissingRendererInfoException` until the test calls `SetRendererInfo(new RendererInfo("Server", true))`
  (`null` clears it); `SetAssignedRenderMode(...)` (C#) or `@rendermode` (`.razor` tests) sets the assigned mode, and
  conflicting parent and child modes throw `RenderModeMisMatchException`.

## Services, JS interop, authorization, navigation

```csharp
Services.AddSingleton<IOrderService, FakeOrderService>();   // before Render
JSInterop.Mode = JSRuntimeMode.Loose;                        // unplanned calls return defaults
JSInterop.SetupVoid("charts.init");                          // strict mode: plan every call
JSInterop.Setup<string>("getTheme").SetResult("dark");
BunitJSModuleInterop module = JSInterop.SetupModule("./Components/Chart.razor.js");
module.SetupVoid("draw");
```

- Register services before the first `Render`. Native `[DllImport]` code in WebAssembly libraries throws
  `DllNotFoundException` in tests; hide it behind an interface.
- JS interop is **strict** by default: an unplanned call throws. `JSInterop.Invocations` lists calls
  (`Identifier`, `Arguments`, `CancellationToken`); `VerifyFocusAsyncInvoke()` checks `ElementReference.FocusAsync`.
  `Services.AddMockJSRuntime()` is no longer needed.
- Authorization:

```csharp
BunitAuthorizationContext auth = AddAuthorization();
auth.SetAuthorized("ada");
auth.SetRoles("admin");          // also SetPolicies(...), SetClaims(...), SetAuthorizing(), SetNotAuthorized()
```

- Navigation: `BunitNavigationManager nav = Services.GetRequiredService<BunitNavigationManager>();` (registered by
  default): `nav.NavigateTo("/orders")`, `nav.Uri`, `nav.History` (newest first; entries carry state and exception).
- Logging to the test output: add your own `ILoggerProvider` that writes to the framework's output helper.

## Assertions and waiting

| Member | Use |
|---|---|
| `cut.Find(css)` / `FindAll(css)` | element lookup; `Find` throws if nothing matches |
| `cut.Markup`, `MarkupMatches(expected)` | raw HTML; semantic comparison (ignores whitespace and attribute order) |
| `cut.FindComponent<T>()` / `FindComponents<T>()` | child component instances |
| `cut.WaitForState(() => bool)` | block until a condition holds |
| `cut.WaitForAssertion(() => { ... })` | retry an assertion until it passes |

- `WaitFor*` default timeout is 1 second and throws `WaitForFailedException`; timeouts are disabled while a debugger is
  attached. `WaitForComponent<T>()` and `WaitForComponents<T>()` wait for a child component to appear.
- Await async rendering with `WaitForAssertion` instead of `Task.Delay`.
- Prefer `MarkupMatches` over string equality; it compares semantically (also on `INode` and `INodeList`).

## Testing EditForms

```csharp
[Fact]
public void ShowsRequiredMessageWhenEmpty()
{
    IRenderedComponent<ContactForm> cut = Render<ContactForm>();

    cut.Find("form").Submit();

    cut.WaitForAssertion(() =>
        Assert.Contains("The Email field is required.", cut.Find(".validation-message").TextContent));
}

[Fact]
public void InvokesCallbackForValidModel()
{
    ContactModel? submitted = null;
    IRenderedComponent<ContactForm> cut = Render<ContactForm>(p => p.Add(c => c.OnSaved, m => submitted = m));

    cut.Find("input[type=email]").Change("ada@example.com");
    cut.Find("form").Submit();

    Assert.Equal("ada@example.com", submitted?.Email);
}
```

- Fields and messages: `input.valid` / `input.invalid` / `input.modified` classes, `.validation-message` and
  `.validation-summary-errors` elements ([forms-binding-validation.md](forms-binding-validation.md)).
- Static SSR forms (`FormName`, `[SupplyParameterFromForm]`) are tested through an HTTP post with
  `WebApplicationFactory` (below) or in a browser, not with bUnit.
- Components that use `.NET 10` `AddValidation()` need that registration in the test's services.

## WebApplicationFactory

Package `Microsoft.AspNetCore.Mvc.Testing`; test project SDK `Microsoft.NET.Sdk.Web`.

```csharp
public sealed class PageTests : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly WebApplicationFactory<Program> _factory;

    public PageTests(WebApplicationFactory<Program> factory) => _factory = factory;

    [Fact]
    public async Task HomeRendersStatically()
    {
        HttpClient client = _factory.WithWebHostBuilder(builder =>
            builder.ConfigureTestServices(services => services.AddScoped<IOrderService, FakeOrderService>()))
            .CreateClient(new WebApplicationFactoryClientOptions { AllowAutoRedirect = false });

        HttpResponseMessage response = await client.GetAsync("/");

        response.EnsureSuccessStatusCode();
        Assert.Contains("<h1>", await response.Content.ReadAsStringAsync());
    }
}
```

- Expose the entry point to the test project: `public partial class Program { }` in the app, or
  `<InternalsVisibleTo Include="MyApp.Tests" />`. The .NET 10 SDK generates the public partial `Program` for
  top-level-statement apps when it is not declared, and an analyzer suggests removing a hand-written one.
- `WithWebHostBuilder(...)` returns a new factory, scoping overrides to one test; for shared overrides subclass
  `WebApplicationFactory<Program>` and override `ConfigureWebHost`. Test registrations run **after** the app's
  `Program.cs`, so they replace existing ones.
- `CreateClient(options)` defaults: `AllowAutoRedirect = true`, `BaseAddress = http://localhost`, `HandleCookies = true`.
  Use `BaseAddress = new Uri("https://localhost")` to avoid HTTPS redirection warnings and
  `AllowAutoRedirect = false` to assert redirects.
- The content root is the app project root. Override settings with `ConfigureAppConfiguration` inside
  `WithWebHostBuilder`.
- Static SSR form post: GET the page first to obtain the antiforgery cookie and token, then POST
  `application/x-www-form-urlencoded` including that token; a missing or invalid token returns 400.
- `TestServer` is in memory (no socket): a browser, the SignalR circuit and WebAssembly cannot connect to it. For
  interactive pages use a real Kestrel host with Playwright: `.NET 10` adds `UseKestrel()`, `UseKestrel(int port)` and
  `UseKestrel(Action<KestrelServerOptions>)` to `WebApplicationFactory` (call before `CreateClient()` or `StartServer()`),
  or start the app as a separate process ([testing-recipes.md](../testing-recipes.md#c-playwright-end-to-end-for-a-blazor-web-app)).

## End-to-end with Playwright

- Packages: `Microsoft.Playwright.NUnit`, `.MSTest`, `.Xunit`, `.Xunit.v3` (core library `Microsoft.Playwright`).
- Setup:

```text
dotnet new nunit -n MyApp.E2E
dotnet add package Microsoft.Playwright.NUnit
dotnet build
pwsh bin/Debug/net10.0/playwright.ps1 install
```

- `PageTest` base class: a fresh `Page` in its own browser context per test. Override `ContextOptions()` to set
  `BaseURL`, viewport and more.

```csharp
public sealed class SendTests : PageTest
{
    [Test]
    public async Task SendButtonBecomesEnabledWhenInteractive()
    {
        await Page.GotoAsync("http://localhost:5000/chat");

        ILocator button = Page.GetByRole(AriaRole.Button, new() { Name = "Send" });

        await Expect(button).ToBeEnabledAsync();
        await button.ClickAsync();
        await Expect(Page.GetByText("Sent")).ToBeVisibleAsync();
    }
}
```

- `Expect(...)` assertions auto-retry (default 5 s; `new() { Timeout = 10_000 }` per assertion,
  `SetDefaultExpectTimeout` globally). Prefer role and text locators (`GetByRole`, `GetByLabel`, `GetByText`) over CSS.
- **Wait for interactivity** before acting on a prerendered Blazor page; clicks before the circuit or WebAssembly runtime
  is ready do nothing. Reliable markers: disable the control until `RendererInfo.IsInteractive` (`.NET 9+`) and assert
  `ToBeEnabledAsync`, or set a `data-interactive` attribute in `OnAfterRender` (it never runs during prerendering).
- Run: `dotnet test` (headless Chromium). `HEADED=1`, `BROWSER=webkit`, `PWDEBUG=1`; filter with `--filter`. Test classes run
  in parallel, tests inside a class sequentially.
- Start the app under test as a real process (or a custom factory that hosts Kestrel on a port) and wait for it to
  listen before tests run; reset data between tests.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/test?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/test/integration-tests?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/dotnet/api/microsoft.aspnetcore.mvc.testing.webapplicationfactory-1.usekestrel?view=aspnetcore-10.0
- https://bunit.dev/docs/getting-started/
- https://bunit.dev/docs/getting-started/writing-tests.html
- https://bunit.dev/docs/migrations/1to2.html
- https://bunit.dev/docs/interaction/awaiting-async-state.html
- https://bunit.dev/docs/interaction/render-modes.html
- https://bunit.dev/docs/test-doubles/emulating-ijsruntime.html
- https://bunit.dev/docs/providing-input/passing-parameters-to-components.html
- https://playwright.dev/dotnet/

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
