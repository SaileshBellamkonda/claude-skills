# Testing Recipes for Razor and Blazor

Project setup recipes: bUnit component tests, an EditForm test, Playwright end-to-end tests against a Blazor Web App,
`WebApplicationFactory` tests for Razor Pages with antiforgery, accessibility checks and CI notes.
Applies to: ASP.NET Core 8–10; bUnit 2.x; Playwright for .NET; commands are for you to run (this skill never runs them)

## Contents

- [Which recipe](#which-recipe)
- [a. bUnit project for components](#a-bunit-project-for-components)
- [b. Testing an EditForm](#b-testing-an-editform)
- [c. Playwright end-to-end for a Blazor Web App](#c-playwright-end-to-end-for-a-blazor-web-app)
- [d. WebApplicationFactory for Razor Pages with antiforgery](#d-webapplicationfactory-for-razor-pages-with-antiforgery)
- [e. Accessibility checks in tests](#e-accessibility-checks-in-tests)
- [f. CI notes](#f-ci-notes)
- [Sources](#sources)

## Which recipe

| Goal | Recipe | Speed | Covers |
|---|---|---|---|
| Component markup, parameters, events, services | a, b (bUnit) | milliseconds | no HTTP pipeline, render modes or antiforgery |
| Razor Pages and static SSR responses, antiforgery, auth, redirects | d (`WebApplicationFactory`) | tens of milliseconds | in-memory server; no browser, circuit or WebAssembly |
| Render modes, enhanced navigation, SignalR, WebAssembly, CSS, focus | c (Playwright) | seconds | real browser against a real server |
| Accessibility rules | e (axe, role locators, ARIA snapshots) | seconds | automated subset of WCAG |

- API reference per level: [components/testing.md](components/testing.md),
  [pages-and-views/testing.md](pages-and-views/testing.md); this file adds scaffolding and fixtures.

## a. bUnit project for components

```text
dotnet new install bunit.template
dotnet new bunit --framework xunitv3 --sdk net10.0 -o MyApp.Tests
dotnet sln add MyApp.Tests
dotnet add MyApp.Tests reference MyApp
```

`--framework`: `xunit`, `xunitv3`, `nunit`, `mstest`. `--sdk`: `net8.0`, `net9.0`, `net10.0` (always pass it: the omitted default
is newer). Manual setup: a test project, `dotnet add package bunit`, SDK `Microsoft.NET.Sdk.Razor`. TUnit has no template and cannot use `.razor` tests.

Project file essentials: SDK `Microsoft.NET.Sdk.Razor`, `net10.0`, `IsPackable` false; `PackageReference` items for `bunit`,
`Microsoft.NET.Test.Sdk`, `xunit` and `xunit.runner.visualstudio` (xUnit v3: `xunit.v3` plus `<OutputType>Exe</OutputType>`);
a `ProjectReference` to the app. Versions come from the central package file (bUnit 2.x targets `net8.0` and later).
Shared context and a first test:

```csharp
using Bunit;
using Microsoft.Extensions.DependencyInjection;

public abstract class AppTestContext : BunitContext
{
    protected AppTestContext()
    {
        Services.AddSingleton<IOrderService, FakeOrderService>();
        Services.AddLocalization();

        JSInterop.Mode = JSRuntimeMode.Loose;   // unplanned JS calls return defaults; Strict fails on them
    }
}

public sealed class OrderSummaryTests : AppTestContext
{
    [Fact]
    public void ConfirmButton_RaisesCallback_WithOrderId()
    {
        int? confirmed = null;
        IRenderedComponent<OrderSummary> cut = Render<OrderSummary>(parameters => parameters
            .Add(p => p.OrderId, 42)
            .Add(p => p.OnConfirm, (int id) => confirmed = id));

        cut.Find("button[type=button]").Click();

        Assert.Equal(42, confirmed);
    }
}
```

| Need | bUnit 2.x call |
|---|---|
| Register a service | `Services.AddSingleton<IFoo, FakeFoo>()` before the first `Render` |
| JS function | `JSInterop.SetupVoid("name")`, `JSInterop.Setup<string>("name").SetResult("x")` |
| Collocated JS module | `BunitJSModuleInterop module = JSInterop.SetupModule("./Components/ConfirmDialog.razor.js"); module.Mode = JSRuntimeMode.Loose;` (the path is the exact string the component imports) |
| Wait for async UI | `cut.WaitForAssertion(() => ...)`, `cut.WaitForState(() => ...)` (1 s default) |

- `.razor` tests: `@inherits BunitContext`, `_Imports.razor` with `@using Bunit`, `Render(@<Counter />)`.
- Not exercised: `[SupplyParameterFromForm]`, real render-mode hosting (prerender, mode boundaries), enhanced navigation, streaming (use c and d).

## b. Testing an EditForm

An interactive `EditForm` (no `FormName` / `[SupplyParameterFromForm]`) is testable with bUnit:

```csharp
public sealed class ContactFormTests : AppTestContext
{
    [Fact]
    public void Submit_WithEmptyEmail_ShowsMessageLinkedToTheInput()
    {
        IRenderedComponent<ContactForm> cut = Render<ContactForm>();

        cut.Find("form").Submit();

        cut.WaitForAssertion(() =>
        {
            Assert.Contains("The Email field is required.", cut.Find("#email-error").TextContent);
            Assert.Equal("true", cut.Find("#email").GetAttribute("aria-invalid"));
            Assert.Equal("email-error", cut.Find("#email").GetAttribute("aria-describedby"));
        });
    }
}
```

| Selector | Meaning |
|---|---|
| `input.invalid` / `.valid` / `.modified` | field state classes |
| `.validation-message` | one per message from `ValidationMessage` |
| `.validation-summary-errors` / `-valid` | `ValidationSummary` state |
| `[aria-invalid="true"]` | set by `InputBase` while the field has messages (unless you supplied the attribute) |

- `Change(value)` raises `onchange` (binds and validates the field); `Submit()` raises `onsubmit` (full validation):
  `cut.Find("#email").Change("ada@example.com"); cut.Find("form").Submit();` then assert your callback ran once and
  `cut.FindAll(".validation-message")` is empty.
- Models validated through `AddValidation()` (.NET 10) need that registration in the test context.
- Static SSR forms: post them over HTTP (recipe d) or drive them in a browser (recipe c). Markup under test:
  [CustomerEditForm.razor.template](../assets/templates/CustomerEditForm.razor.template); forms API:
  [components/forms-binding-validation.md](components/forms-binding-validation.md).

## c. Playwright end-to-end for a Blazor Web App

```text
dotnet new nunit -n MyApp.E2E
dotnet add MyApp.E2E package Microsoft.Playwright.NUnit
dotnet build MyApp.E2E
pwsh MyApp.E2E/bin/Debug/net10.0/playwright.ps1 install --with-deps chromium
dotnet test MyApp.E2E
```

- Runner packages: `Microsoft.Playwright.NUnit`, `.MSTest`, `.Xunit`, `.Xunit.v3`; core library `Microsoft.Playwright`.
- `playwright.ps1` exists only after a build and needs PowerShell; `--with-deps` installs Linux system libraries.
- Default is headless Chromium; env vars `BROWSER`, `HEADED=1`, `PWDEBUG=1` change that.

A `TestServer` cannot serve a browser: start the app once per run as a real process (or reuse a running one).

```csharp
using System.Diagnostics;

[SetUpFixture]
public sealed class GlobalSetup
{
    private static Process? _process;

    public static string BaseUrl { get; } = Environment.GetEnvironmentVariable("APP_BASE_URL") ?? "http://127.0.0.1:5057";

    [OneTimeSetUp]
    public async Task StartAppAsync()
    {
        if (Environment.GetEnvironmentVariable("APP_BASE_URL") is not null)
        {
            return;   // an already running or deployed app
        }

        ProcessStartInfo info = new("dotnet", "run --project ../../../../MyApp/MyApp.csproj --no-build --no-launch-profile")
        {
            UseShellExecute = false
        };
        info.Environment["ASPNETCORE_URLS"] = BaseUrl;
        _process = Process.Start(info) ?? throw new InvalidOperationException("The app did not start.");

        using HttpClient client = new();
        for (int attempt = 0; attempt < 120; attempt++)
        {
            try
            {
                using HttpResponseMessage response = await client.GetAsync(BaseUrl);
                return;
            }
            catch (HttpRequestException)
            {
                await Task.Delay(500);
            }
        }

        throw new TimeoutException("The app did not answer within 60 seconds.");
    }

    [OneTimeTearDown]
    public void StopApp()
    {
        if (_process is { HasExited: false })
        {
            _process.Kill(entireProcessTree: true);
        }

        _process?.Dispose();
    }
}

public abstract class AppPageTest : PageTest
{
    public override BrowserNewContextOptions ContextOptions()
    {
        return new BrowserNewContextOptions { BaseURL = GlobalSetup.BaseUrl, ColorScheme = ColorScheme.Light };
    }
}

[TestFixture]
public sealed class OrdersJourneyTests : AppPageTest
{
    [Test]
    public async Task Confirming_AnOrder_ShowsStatusMessage()
    {
        await Page.GotoAsync("/orders");
        await Expect(Page.GetByRole(AriaRole.Heading, new() { Name = "Orders", Level = 1 })).ToBeVisibleAsync();

        ILocator confirm = Page.GetByRole(AriaRole.Button, new() { Name = "Confirm order 42" });
        await Expect(confirm).ToBeEnabledAsync();      // enabled only once the circuit or runtime is interactive
        await confirm.ClickAsync();

        await Expect(Page.GetByRole(AriaRole.Status)).ToContainTextAsync("Order 42 confirmed");
    }
}
```

- Interactivity gate: prerendered buttons exist before the circuit or WebAssembly runtime is ready and clicks are lost.
  Render the control `disabled="@(!RendererInfo.IsInteractive)"` (.NET 9+) and wait for `ToBeEnabledAsync`.
- `Expect(...)` retries (5 s default); never `Task.Delay` in tests. Prefer `GetByRole`, `GetByLabel`, `GetByText`: they
  fail when accessible names are missing, which is the point.
- .NET 10 adds `UseKestrel()`, `UseKestrel(int port)` (0 picks a free port) and `UseKestrel(Action<KestrelServerOptions>)` to
  `WebApplicationFactory`, plus `StartServer()`: call them before the first `CreateClient()`; an alternative to this fixture.
- Test classes run in parallel, tests inside a class sequentially: give each fixture its own data and reset it.

## d. WebApplicationFactory for Razor Pages with antiforgery

Package `Microsoft.AspNetCore.Mvc.Testing`, test SDK `Microsoft.NET.Sdk.Web`, plus `AngleSharp` (third-party HTML parser).
Expose the entry point with `public partial class Program { }` (the .NET 10 SDK generates it for top-level-statement apps).

```csharp
using AngleSharp.Dom;
using AngleSharp.Html.Dom;
using AngleSharp.Html.Parser;

internal static class FormHelper
{
    public static async Task<IHtmlDocument> ParseAsync(HttpResponseMessage response, CancellationToken cancellationToken)
    {
        string html = await response.Content.ReadAsStringAsync(cancellationToken);
        return await new HtmlParser().ParseDocumentAsync(html, cancellationToken);
    }

    // Posts the form like a browser: every named field (the hidden __RequestVerificationToken and, for Blazor static SSR
    // forms, _handler included) plus the overrides.
    public static async Task<HttpResponseMessage> SubmitAsync(
        HttpClient client, HttpResponseMessage page, IHtmlDocument document, string formSelector,
        IReadOnlyDictionary<string, string> overrides, CancellationToken cancellationToken)
    {
        IElement form = document.QuerySelector(formSelector)
            ?? throw new InvalidOperationException($"Form '{formSelector}' was not found.");

        Dictionary<string, string> values = new();
        foreach (IElement field in form.QuerySelectorAll("input[name], textarea[name], select[name]"))
        {
            string type = field.GetAttribute("type") ?? "text";
            bool isUnselected = (type is "checkbox" or "radio") && field.GetAttribute("checked") is null;
            if (type is "submit" or "button" or "image" || isUnselected)
            {
                continue;
            }

            values[field.GetAttribute("name")!] =
                field is IHtmlTextAreaElement area ? area.Value : field.GetAttribute("value") ?? string.Empty;
        }

        foreach (KeyValuePair<string, string> item in overrides)
        {
            values[item.Key] = item.Value;
        }

        Uri target = new(page.RequestMessage!.RequestUri!, form.GetAttribute("action") ?? string.Empty);
        using FormUrlEncodedContent content = new(values);

        return await client.PostAsync(target, content, cancellationToken);
    }
}

public sealed class CreateOrderPageTests : IClassFixture<WebApplicationFactory<Program>>
{
    private readonly WebApplicationFactory<Program> _factory;

    public CreateOrderPageTests(WebApplicationFactory<Program> factory)
    {
        _factory = factory;
    }

    [Fact]
    public async Task Post_ValidForm_RedirectsToList()
    {
        HttpClient client = _factory.CreateClient(new WebApplicationFactoryClientOptions { AllowAutoRedirect = false });
        CancellationToken ct = TestContext.Current.CancellationToken;     // xUnit v3; CancellationToken.None in v2

        HttpResponseMessage page = await client.GetAsync("/Orders/Create", ct);
        IHtmlDocument document = await FormHelper.ParseAsync(page, ct);

        HttpResponseMessage response = await FormHelper.SubmitAsync(
            client, page, document, "form[method=post]",
            new Dictionary<string, string> { ["Input.Customer"] = "Ada" }, ct);

        Assert.Equal(HttpStatusCode.Redirect, response.StatusCode);
        Assert.Equal("/Orders", response.Headers.Location?.OriginalString);
    }
}
```

- Field names (`Input.Customer`) come from the markup; the helper reads the rest from the page so renames do not
  silently break tests. A POST without the token returns 400.
- Use the **same** client for the GET (antiforgery cookie; `HandleCookies` is on by default) and the POST.
- Invalid input returns 200 with the page re-rendered: assert `.validation-message` text and `aria-invalid`.
- Authenticated pages: test authentication scheme in [pages-and-views/testing.md](pages-and-views/testing.md).

## e. Accessibility checks in tests

| Layer | Check |
|---|---|
| bUnit | label association, `aria-*`, roles, structure on `cut.Markup` |
| Playwright locators | `GetByRole(..., Name = ...)`, `GetByLabel` fail when names are missing |
| Playwright assertions | `ToHaveAccessibleNameAsync`, `ToHaveAccessibleDescriptionAsync`, `ToHaveRoleAsync` (v1.44), `ToBeFocusedAsync`, `ToMatchAriaSnapshotAsync` (v1.49) |
| axe-core via `Deque.AxeCore.Playwright` | rule-based scan of the rendered page |

```text
dotnet add MyApp.E2E package Deque.AxeCore.Playwright
```

```csharp
using Deque.AxeCore.Commons;
using Deque.AxeCore.Playwright;

[TestFixture]
public sealed class AccessibilityTests : AppPageTest
{
    [TestCase("/")]
    [TestCase("/orders")]
    public async Task Page_HasNoAxeViolations(string path)
    {
        await Page.GotoAsync(path);
        await Expect(Page.GetByRole(AriaRole.Heading, new() { Level = 1 })).ToBeVisibleAsync();

        AxeResult result = await Page.RunAxe();

        string report = string.Join(Environment.NewLine, result.Violations.Select(v => $"{v.Id} ({v.Impact}): {v.HelpUrl}"));
        Assert.That(result.Violations, Is.Empty, report);
    }

    [Test]
    public async Task Navigation_MovesFocusToHeading()
    {
        await Page.GotoAsync("/");
        await Page.GetByRole(AriaRole.Link, new() { Name = "Orders" }).ClickAsync();

        await Expect(Page.GetByRole(AriaRole.Heading, new() { Level = 1 })).ToBeFocusedAsync();
    }
}
```

- `RunAxe()` is an extension from the package; every overload accepts an `AxeRunOptions` argument. Restrict the scan to
  WCAG tags or exclude regions as the package README describes (option property names are not on the NuGet page).
- Scan after the page is interactive and settled; test each state (errors shown, dialog open, dark theme).
- A clean axe run is not WCAG conformance ([accessibility.md](accessibility.md)); the focus test verifies
  `FocusOnNavigate` in your hosting mode.
- Run the axe scan at a 320 CSS px width (reflow) and a desktop width, in each theme the app ships
  (`Page.SetViewportSizeAsync`, `Page.EmulateMediaAsync(new() { ColorScheme = ColorScheme.Dark })` or the app's own theme
  switch). Contrast and reflow failures often appear in only one combination.
- Add keyboard-only flow tests for the main tasks: reach and operate each control with `Keyboard.PressAsync("Tab")`,
  `Enter`, `Space`, arrows and `Escape`, asserting focus with `ToBeFocusedAsync`, including confirm dialogs and hover
  previews that must also open on focus.
- Use each layer for what it catches: bUnit for component logic (against a fake API client), host tests for wiring
  (routes, options, sign-in), browser tests for scripts, focus, live updates and accessibility.

## f. CI notes

| Topic | Guidance |
|---|---|
| Order | restore, build, install browsers from the **built** `playwright.ps1`, then test |
| Browsers | `pwsh <test project>/bin/<Configuration>/net10.0/playwright.ps1 install --with-deps` |
| Headless | default; headed runs on Linux agents need Xvfb (`xvfb-run dotnet test`) |
| Caching | Playwright advises against caching browser binaries (restore time is about the download time; OS dependencies cannot be cached) |
| Containers | image `mcr.microsoft.com/playwright/dotnet:v<package version>-<distro>`; keep the tag equal to the `Microsoft.Playwright` package version; no install step |
| Workers | default is the core count; raising it causes timeouts on small agents |
| Base URL and ports | set `APP_BASE_URL` for a running or deployed app; fixed ports collide on shared agents |
| Jobs | tag slow tests (`[Category("E2E")]`), run them in a separate job; upload screenshots, traces and the axe report on failure |

- Typical steps: checkout, set up the .NET 10 SDK, `dotnet build`, the browser install above, `dotnet test --no-build`;
  build the app under test in the same job before the fixture starts it with `--no-build`.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/test?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/test/integration-tests?view=aspnetcore-10.0
- https://bunit.dev/docs/getting-started/create-test-project.html
- https://bunit.dev/docs/getting-started/writing-tests.html
- https://bunit.dev/docs/test-doubles/emulating-ijsruntime.html
- https://playwright.dev/dotnet/docs/intro
- https://playwright.dev/dotnet/docs/test-runners
- https://playwright.dev/dotnet/docs/ci
- https://playwright.dev/dotnet/docs/aria-snapshots
- https://playwright.dev/dotnet/docs/api/class-locatorassertions
- https://playwright.dev/dotnet/docs/emulation
- https://www.nuget.org/packages/Deque.AxeCore.Playwright
- https://learn.microsoft.com/en-us/dotnet/api/microsoft.aspnetcore.mvc.testing.webapplicationfactory-1.usekestrel?view=aspnetcore-10.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
