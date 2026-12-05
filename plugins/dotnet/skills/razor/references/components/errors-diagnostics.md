# Errors, Reconnection, Logging and Diagnostics

Unhandled exceptions, `ErrorBoundary`, error UI, detailed errors, logging, the reconnection UI, `.NET 10` metrics and
tracing, and WebAssembly diagnostics.
Applies to: .NET 8–10 (Blazor Web App); `.NET 10` items tagged.

## Contents

- [Unhandled exceptions](#unhandled-exceptions)
- [Error UI and detailed errors](#error-ui-and-detailed-errors)
- [ErrorBoundary](#errorboundary)
- [Global error handling](#global-error-handling)
- [Page states](#page-states)
- [Logging in components](#logging-in-components)
- [Reconnection UI](#reconnection-ui)
- [Circuit retention options](#circuit-retention-options)
- [Metrics and tracing](#metrics-and-tracing)
- [WebAssembly diagnostics and debugging](#webassembly-diagnostics-and-debugging)
- [Sources](#sources)

## Unhandled exceptions

| Hosting model | Effect |
|---|---|
| Interactive Server | most unhandled exceptions are **fatal to the circuit**: the UI stops responding, the user must reload for a new circuit; other circuits and tabs are unaffected |
| Standalone WebAssembly / interactive WebAssembly | the error UI (`#blazor-error-ui`) appears; the app is single-user so only that tab is affected |
| Prerendering | exceptions are fatal to the prerender request |

Sources of fatal exceptions on Server: component constructors and `[Inject]` setters, lifecycle methods (sync or async),
rendering logic, event handlers, `Dispose`, and JS interop failures.

- **Not** fatal: an exception thrown by a `[JSInvokable]` method (the JS promise is rejected), and anything you catch.
- `InvokeAsync` JS calls time out after 1 minute by default (`OperationCanceledException`).
- Catch expected failures where they occur (a loading method) and show UI; log unexpected ones, not routine cases
  (an unknown id in the URL).
- Never use `async void` handlers; exceptions in them are not tracked.
- Exceptions caught outside the lifecycle (fire-and-forget, `Task.Run`): `await DispatchExceptionAsync(ex)` (`.NET 8+`)
  routes them to an `ErrorBoundary` or the normal handling ([lifecycle-and-rendering.md](lifecycle-and-rendering.md)).

```csharp
protected override async Task OnParametersSetAsync()
{
    try
    {
        _product = await Products.GetAsync(ProductId);
    }
    catch (Exception ex)
    {
        _loadFailed = true;
        Logger.LogWarning(ex, "Failed to load product {ProductId}", ProductId);
    }
}
```

## Error UI and detailed errors

```razor
@* MainLayout.razor (Blazor Web App) *@
@inject IHostEnvironment HostEnvironment

<div id="blazor-error-ui" data-nosnippet>
    @if (HostEnvironment.IsProduction())
    {
        <span>An error has occurred.</span>
    }
    else
    {
        <span>An unhandled exception occurred.</span>
    }
    <a href="" class="reload">Reload</a>
    <a class="dismiss">X</a>
</div>
```

- The element is `display: none` by default (`MainLayout.razor.css` in the template); Blazor sets `display: block` on an
  unhandled error. Standalone WebAssembly keeps the same element in `wwwroot/index.html`.
- `IHostEnvironment` replaces the Environment tag helper, which components do not support.
- Detailed errors (development only; they expose internals):

| Setting | Scope |
|---|---|
| `CircuitOptions.DetailedErrors = true` | circuit errors sent to the browser console |
| config key `DetailedErrors: true` (`appsettings.Development.json`) or env `ASPNETCORE_DETAILEDERRORS=true` | same, from configuration |
| `AddRazorComponents(o => o.DetailedErrors = builder.Environment.IsDevelopment())` | `.NET 8+`, static SSR errors (default `false`) |

Pair with `"Microsoft.AspNetCore.SignalR": "Debug"` (or `Trace`) in logging when diagnosing connection problems.

## ErrorBoundary

`ErrorBoundary` (`Microsoft.AspNetCore.Components.Web`) catches exceptions from its `ChildContent`, shows `ErrorContent`,
and keeps the rest of the app alive.

```razor
<ErrorBoundary @ref="_boundary">
    <ChildContent>
        <OrderList />
    </ChildContent>
    <ErrorContent Context="exception">
        <p class="text-danger">Something went wrong: @exception.Message</p>
        <button @onclick="() => _boundary?.Recover()">Retry</button>
    </ErrorContent>
</ErrorBoundary>

@code
{
    private ErrorBoundary? _boundary;
}
```

| Member | Notes |
|---|---|
| `ChildContent`, `ErrorContent` (`RenderFragment<Exception>`, implicit `context`) | normal and error UI |
| `CurrentException` | the caught exception, or `null` |
| `Recover()` | clears the error and rerenders children; no effect if not errored; also resets the error count |
| `OnErrorAsync(Exception)` | override in a derived boundary to log |
| `MaximumErrorCount` | errors above the limit are treated as fatal |

- Default UI is an empty `<div class="blazor-error-boundary">`; style it in the app stylesheet.
- **Never** call `Recover()` from rendering logic (infinite loop). Call it from a user gesture, or from
  `OnParametersSet` when navigating.
- Custom boundary: `@inherits ErrorBoundary`, override `OnErrorAsync` to log with `ILogger`, render `@ChildContent`
  when `CurrentException is null`, otherwise `@ErrorContent(CurrentException)`.
- Global boundary: wrap `@Body` in `MainLayout`. **Blazor Web App caveat:** a boundary in a statically rendered
  `MainLayout` is active only during static SSR and does not catch errors from interactive children. Use global
  interactivity (render mode on `Routes` and `HeadOutlet`) or place the boundary inside an interactive component.
  Standalone WebAssembly is fully interactive; no caveat.
- `ErrorBoundary` also covers `SectionContent` it wraps ([layouts-styling-assets.md](layouts-styling-assets.md)).

## Global error handling

Cascading error processor (works only with global interactivity; it fails across render-mode boundaries and in
static SSR):

```razor
@* ProcessError.razor wraps <Router> in Routes.razor *@
<CascadingValue Value="this" IsFixed="true">
    @ChildContent
</CascadingValue>

@code
{
    [Parameter]
    public RenderFragment? ChildContent { get; set; }

    [Inject]
    private ILogger<ProcessError> Logger { get; set; } = default!;

    public void LogError(Exception exception) => Logger.LogError(exception, "Unhandled UI error");
}
```

Children take it as `[CascadingParameter] ProcessError? ProcessError` and call `ProcessError?.LogError(ex)` inside
`catch`. Prefer framework logging plus an APM (for example Application Insights) over console-only logs.

## Page states

Data pages usually need loading, empty, error and ready states, plus sign-in required, forbidden and not found where they
apply. Render them through one shared component, so each page handles the same cases the same way instead of an ad-hoc
`if (_items is null)`.

| State | Shows |
|---|---|
| Loading | a placeholder or progress indicator, announced politely ([../accessibility.md](../accessibility.md)) |
| Empty | what would be here and how to create the first item |
| Error | a short message (never raw exception text in production) and a Retry action |
| Sign-in required | a sign-in action that returns to this page (local `returnUrl` only) |
| Forbidden | that the user lacks access; no data, no retry |
| Not found | that the item does not exist; a link back to the list |
| Ready | the content |

```razor
@* PageStateView.razor: the live region stays in the page and only its text changes, so screen readers announce it *@
<div role="status" class="visually-hidden">@(State == PageState.Loading ? "Loading" : null)</div>

@switch (State)
{
    case PageState.Loading:
        <p aria-hidden="true">Loading…</p>
        break;
    case PageState.Empty:
        @Empty
        break;
    case PageState.Error:
        <p role="alert">@ErrorMessage</p>
        <button type="button" @onclick="OnRetry">Retry</button>
        break;
    case PageState.SignInRequired:
        @SignIn
        break;
    case PageState.Forbidden:
        <p>You do not have access to this page.</p>
        break;
    case PageState.NotFound:
        <p>Not found.</p>
        break;
    default:
        @ChildContent
        break;
}

@code {
    [Parameter, EditorRequired] public PageState State { get; set; }
    [Parameter] public string? ErrorMessage { get; set; }
    [Parameter] public EventCallback OnRetry { get; set; }
    [Parameter] public RenderFragment? Empty { get; set; }
    [Parameter] public RenderFragment? SignIn { get; set; }
    [Parameter] public RenderFragment? ChildContent { get; set; }
}
```

- Map API outcomes to states once (401 to sign-in required, 403 to forbidden, 404 to not found, and whatever the API
  returns for a disabled feature), not in each page.
- An `ErrorBoundary` is still needed around the page for exceptions thrown while rendering.

## Logging in components

```razor
@inject ILogger<Counter> Logger
```

- Category is the type's full name (`MyApp.Components.Pages.Counter`). With implicit usings no `using` is needed.
- Server defaults: console, Development only, `Information` and above. Client: browser console, `Information` and
  above (the client console provider has no scopes; it cannot write to disk or network).
- Server config: `Logging:LogLevel` in `appsettings*.json`. Standalone WebAssembly: settings in `wwwroot`
  (`appsettings.json`, `appsettings.{Environment}.json`); never put secrets there.

```json
{ "Logging": { "LogLevel": { "Default": "Information", "Microsoft.AspNetCore": "Warning", "HubConnection": "Warning" } } }
```

```csharp
builder.Logging.SetMinimumLevel(LogLevel.Warning);
builder.Logging.AddFilter("Microsoft.AspNetCore.Components.RenderTree.*", LogLevel.None);
```

- Prerendering runs initialization twice (server then client), so lines appear in both places.
- `Trace` shows `Microsoft.AspNetCore.Components.RenderTree` messages (very verbose).
- SignalR client logging (Server, Web App): start Blazor manually (`autostart="false"`) and
  `Blazor.start({ circuit: { configureSignalR: builder => builder.configureLogging("information") } })`.
- WebAssembly authentication: category `Microsoft.AspNetCore.Components.WebAssembly.Authentication` at `Debug`.
- Use message templates (`{ProductId}`), not interpolation; log exceptions as the first argument.

## Reconnection UI

Interactive Server shows a UI while the SignalR connection is down; the framework default is used when the app defines none.

- `.NET 10`: the Blazor Web App template includes a `ReconnectModal` component
  (`Components/Layout/ReconnectModal.razor` with `.razor.css` and `.razor.js`) for Server or Auto interactivity. It does
  not insert styles at runtime, so it works with a strict `style-src` CSP.
- State is exposed by the `components-reconnect-state-changed` event (`.NET 10`) and `components-reconnect-*` CSS classes
  on `#components-reconnect-modal`:

| State | Meaning |
|---|---|
| `show` | connection lost, UI shown |
| `retrying` | `.NET 10`; a retry is in progress |
| `paused` | `.NET 10`; circuit paused ([state-and-persistence.md](state-and-persistence.md)) |
| `failed` | retries exhausted; call `Blazor.reconnect()` |
| `rejected` | server released the circuit; call `location.reload()` |
| `hide` | connected again |

- `.NET 9` improvements: immediate retry when the user returns to a sleeping tab, automatic page refresh when the server
  already dropped the circuit, and backoff retry timing.
- Tune retries (manual start with `autostart="false"`):

```javascript
Blazor.start({
    circuit: {
        reconnectionOptions: {
            maxRetries: 3,
            retryIntervalMilliseconds: (previousAttempts, maxRetries) =>
                previousAttempts >= maxRetries ? null : previousAttempts * 1000
        },
        reconnectionHandler: {
            onConnectionDown: (options, error) => console.warn('down', error),
            onConnectionUp: () => console.info('up')
        }
    }
});
```

- `retryIntervalMilliseconds` can be a number, a function, or an array (`.NET 9`); returning `null` or `undefined` stops
  retrying. Both handler callbacks must be given. `configureSignalR: b => b.withServerTimeout(30000).withKeepAliveInterval(15000)`
  tunes timeouts (server timeout at least double the keep-alive; defaults 30 s and 15 s).

## Circuit retention options

`CircuitOptions` (set in `AddInteractiveServerComponents(o => ...)`):

| Option | Default |
|---|---|
| `DisconnectedCircuitRetentionPeriod` | 3 minutes |
| `DisconnectedCircuitMaxRetained` | 100 |
| `DetailedErrors` | `false` |
| `JSInteropDefaultCallTimeout` | 1 minute |

`HubOptions.MaximumReceiveMessageSize` defaults to 32 KB. Persisted-circuit options (`.NET 10`) are in
[state-and-persistence.md](state-and-persistence.md).

## Metrics and tracing

`.NET 10`. Blazor emits metrics and traces for component lifecycle, navigation, event handling and circuits.

| Meter | Instruments |
|---|---|
| `Microsoft.AspNetCore.Components` | `aspnetcore.components.navigate` (counter of routes), `aspnetcore.components.handle_event.duration` (histogram, s; excludes child handler time) |
| `Microsoft.AspNetCore.Components.Lifecycle` | `aspnetcore.components.update_parameters.duration`, `aspnetcore.components.render_diff.duration` (histograms, s), `aspnetcore.components.render_diff.size` (elements per batch) |
| `Microsoft.AspNetCore.Components.Server.Circuits` | `aspnetcore.components.circuit.active`, `aspnetcore.components.circuit.connected` (up-down counters), `aspnetcore.components.circuit.duration` (s); circuits only |

Activity sources: `Microsoft.AspNetCore.Components` and `Microsoft.AspNetCore.Components.Server.Circuits`. Activities:
`Microsoft.AspNetCore.Components.Server.Circuits.StartCircuit` (`Circuit {circuitId}`),
`Microsoft.AspNetCore.Components.Navigate` (`Route {route} -> {componentType}`),
`Microsoft.AspNetCore.Components.HandleEvent` (`Event {attributeName} -> {componentType}.{methodName}`). Common tags:
`aspnetcore.components.type`, `aspnetcore.components.route`, `aspnetcore.components.attribute.name`,
`code.function.name`, `aspnetcore.components.circuit.id`, `error.type`. Activities link to the HTTP and SignalR traces.

```csharp
builder.Services.ConfigureOpenTelemetryMeterProvider(meters =>
{
    meters.AddMeter("Microsoft.AspNetCore.Components");
    meters.AddMeter("Microsoft.AspNetCore.Components.Lifecycle");
    meters.AddMeter("Microsoft.AspNetCore.Components.Server.Circuits");
});

builder.Services.ConfigureOpenTelemetryTracerProvider(tracing =>
{
    tracing.AddSource("Microsoft.AspNetCore.Components");
    tracing.AddSource("Microsoft.AspNetCore.Components.Server.Circuits");
});
```

(`ConfigureOpenTelemetry*Provider` comes from the OpenTelemetry hosting package.) The docs do not state whether the
component meters emit in client-side WebAssembly; the circuits meter is server only.

## WebAssembly diagnostics and debugging

- Debugging the app in the browser or an IDE is covered by the Blazor debugging guide linked below; `WasmEnableHotReload`
  is on by default for the `Debug` configuration (`.NET 10`; set it for custom configuration names).
- `.NET 10` diagnostics (need the `wasm-tools` workload; never enable diagnostics or profilers in production):
  - Properties: `<EnableDiagnostics>`, `<WasmPerformanceInstrumentation>`, `<MetricsSupport>`, `<EventSourceSupport>`,
    `<WasmDebugLevel>0</WasmDebugLevel>`.
  - Browser console helpers: `globalThis.getDotnetRuntime(0).collectGcDump()`, `.collectCpuSamples({ durationSeconds: 60 })`,
    `.collectMetrics({ durationSeconds: 60 })`; each downloads a `.nettrace` file for Visual Studio or PerfView (convert GC
    dumps with `dotnet-gcdump`).
  - Browser dev tools profiler: `<WasmProfilers>browser:interval=10;</WasmProfilers>` (or `browser:callspec={FILTER};`);
    works with or without AOT; names under AOT need the DWARF Chrome extension.
- Performance tuning: [performance.md](performance.md). Errors that appear only when published are usually trimming
  issues ([webassembly-aot-trimming.md](webassembly-aot-trimming.md)).

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/handle-errors?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/logging?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/signalr?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/startup?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/metrics/blazor?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/webassembly-browser-developer-tools-diagnostics?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/debug?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
