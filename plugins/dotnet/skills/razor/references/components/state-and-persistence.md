# State and Persistence

Persistent component state across prerendering, circuit state persistence, state containers, browser storage, service
lifetimes and scope.
Applies to: .NET 8–10 (Blazor Web App); `[PersistentState]` and circuit persistence are `.NET 10`.

## Contents

- [Choosing a mechanism](#choosing-a-mechanism)
- [Persistent component state across prerender](#persistent-component-state-across-prerender)
- [Persisting service state](#persisting-service-state)
- [Manual PersistentComponentState](#manual-persistentcomponentstate)
- [Circuit state persistence and pause/resume](#circuit-state-persistence-and-pauseresume)
- [State containers and cascading state](#state-containers-and-cascading-state)
- [Live updates and polling](#live-updates-and-polling)
- [Browser storage](#browser-storage)
- [Service lifetimes and scope](#service-lifetimes-and-scope)
- [OwningComponentBase](#owningcomponentbase)
- [Avoid static state](#avoid-static-state)
- [Sources](#sources)

## Choosing a mechanism

| Need | Use |
|---|---|
| Parent to child / child to parent | parameters, `@bind`, `EventCallback` |
| Many descendants, one top-level object | `CascadingValue` or root-level cascading value ([fundamentals.md](fundamentals.md)) |
| Share across unrelated components | state container (DI service with change event) |
| Survive the prerender-to-interactive handoff | `[PersistentState]` (`.NET 10`) or `PersistentComponentState` |
| Survive reconnect or tab suspension (Server) | circuit state persistence (`.NET 10`) |
| Survive a page reload / new circuit | URL (route, query string), browser storage, database |
| Survive across devices or users | database or other server storage |

- Model transient navigation state in the URL (selected id, page number): it survives reloads and server failover.
- Only application state is persistable, not component instances or render trees; persist high-value, user-created
  state (multi-step forms, carts), not data you can refetch.

## Persistent component state across prerender

Prerendering runs `OnInitialized{Async}` twice (server pass, then interactive pass). Without persistence, data loads
twice and the UI flickers ([lifecycle-and-rendering.md](lifecycle-and-rendering.md)).

`.NET 10` `[PersistentState]` (namespace `Microsoft.AspNetCore.Components`) on a **public** property serializes it
during prerender and restores it when the component renders interactively:

```razor
@page "/movies"
@inject IMovieService Movies

@if (MoviesList is null)
{
    <p><em>Loading...</em></p>
}
else
{
    @foreach (Movie movie in MoviesList)
    {
        <p>@movie.Title</p>
    }
}

@code
{
    [PersistentState]
    public List<Movie>? MoviesList { get; set; }

    protected override async Task OnInitializedAsync()
    {
        MoviesList ??= await Movies.GetAsync();
    }
}
```

- The `??=` guard is the contract: skip the work when state was restored.
- Public properties are required because the framework reflects over them (trimming, source generation). Default
  serialization is `System.Text.Json` with default settings; it is not trimmer safe, so preserve the types
  ([webassembly-aot-trimming.md](webassembly-aot-trimming.md)).

| Option | Effect |
|---|---|
| `[PersistentState(AllowUpdates = true)]` | accept updates during enhanced navigation (read-only, rarely changing data) |
| `[PersistentState(RestoreBehavior = RestoreBehavior.SkipInitialValue)]` | do not restore the prerendered value |
| `[PersistentState(RestoreBehavior = RestoreBehavior.SkipLastSnapshot)]` | do not restore on reconnect (fresh data after reconnection) |
| `PersistentComponentState.RegisterOnRestoring` | imperative control over restoring |

- Several instances of one component type: give each a distinct `@key` so state maps to the right instance. Initialize
  complex properties in `OnInitialized` (`Element ??= new State();`).
- By default restored state applies only when an interactive component first loads, so later enhanced navigations do not
  overwrite edits. `AllowUpdates = true` opts into updates.
- Custom format: derive from `PersistentComponentStateSerializer<T>` and register
  `builder.Services.AddSingleton<PersistentComponentStateSerializer<TUser>, CustomUserSerializer>()`; it runs for that exact
  `T` (nullable and non-nullable types are separate).
- Exposure: with `InteractiveServer` the payload is protected by Data Protection; with `InteractiveWebAssembly` and
  `InteractiveAuto` it is visible to the browser. Never persist secrets or other users' data.
- No prerender pass happens on internal enhanced navigation to an interactive page; do a full reload to test.
- Razor Pages / MVC hosting a component needs `<persist-component-state />` before `</body>` in the layout.
- Before `.NET 10`: use `PersistentComponentState` directly (below).

## Persisting service state

`.NET 10`. Put `[PersistentState]` on public properties of a DI service and register the service for persistence:

```csharp
public sealed class CounterTracker
{
    [PersistentState]
    public int CurrentCount { get; set; }
}
```

```csharp
// server Program.cs
builder.Services.AddScoped<CounterTracker>();
builder.Services.AddRazorComponents()
    .RegisterPersistentService<CounterTracker>(RenderMode.InteractiveAuto);

// .Client Program.cs (InteractiveAuto or InteractiveWebAssembly)
builder.Services.AddSingleton<CounterTracker>();
```

- `RegisterPersistentService<T>(RenderMode.InteractiveServer | RenderMode.InteractiveWebAssembly | RenderMode.InteractiveAuto)`:
  the render mode cannot be inferred from the type. (Namespace `Microsoft.AspNetCore.Components.Web`.)
- Server: only **scoped** services can be persisted. Client: register as **singleton**, not scoped; a scoped
  registration resolves from the root provider, throws `DirectScopedResolvedFromRootException` in Development and
  leaves two instances so restored state never reaches the instance components use.
- Properties are read from the actual instance, so an abstraction can be marked persistent while implementations stay
  internal.

## Manual PersistentComponentState

`.NET 8+`. Full control; the only option before `.NET 10`:

```razor
@implements IDisposable
@inject PersistentComponentState ApplicationState

@code
{
    private int _count;
    private PersistingComponentStateSubscription _subscription;

    protected override void OnInitialized()
    {
        _count = ApplicationState.TryTakeFromJson<int>(nameof(_count), out int restored)
            ? restored
            : Random.Shared.Next(100);

        // register last to avoid a race at app shutdown
        _subscription = ApplicationState.RegisterOnPersisting(PersistAsync);
    }

    private Task PersistAsync()
    {
        ApplicationState.PersistAsJson(nameof(_count), _count);
        return Task.CompletedTask;
    }

    public void Dispose() => _subscription.Dispose();
}
```

Dispose the subscription. Prerendering can also be turned off for a component instead of persisting
([render-modes-and-hosting.md](render-modes-and-hosting.md)).

## Circuit state persistence and pause/resume

`.NET 10`, Interactive Server only. A Blazor Web App can persist a user's circuit state when the connection is lost for
a long time or a circuit is proactively paused, then resume into a new circuit initialized from that state. Scenarios:
browser tab throttling, mobile app switching, network interruptions, evicting idle circuits to free memory, enhanced
navigation. State is lost on a full page refresh.

- Enabled by default with `AddInteractiveServerComponents()`. Default store is in-memory (`MemoryCache`): up to 1,000
  persisted circuits for 2 hours.
- Component state and scoped service state are persisted using the same `[PersistentState]` properties. Use `@key` in
  loops, persist only what is needed, state must be JSON serializable (watch cycles and ORM entities).
- It is a best effort: on failure the app falls back to the default disconnected experience; nothing hibernates
  automatically.

```csharp
builder.Services.Configure<CircuitOptions>(options =>
{
    options.PersistedCircuitInMemoryMaxRetained = 2000;                         // default 1,000
    options.PersistedCircuitInMemoryRetentionPeriod = TimeSpan.FromHours(3);    // default 2 hours
});
```

Distributed store (persists circuit state across servers): register `HybridCache` with a distributed backend; it
becomes the persistence mechanism. `PersistedCircuitDistributedRetentionPeriod` defaults to 8 hours.

```csharp
builder.Services.AddStackExchangeRedisCache(o => o.Configuration = "{CONNECTION STRING}");   // L2 backend
builder.Services.AddHybridCache();
builder.Services.AddRazorComponents().AddInteractiveServerComponents();
```

Pause and resume from the browser (stores circuit details in browser storage and evicts the circuit):

```javascript
window.addEventListener('visibilitychange', () =>
{
    if (document.visibilityState === 'hidden')
    {
        Blazor.pauseCircuit();
    }
    else
    {
        Blazor.resumeCircuit();
    }
});
```

- The reconnect UI shows a `paused` state (`components-reconnect-state-changed` event, `components-reconnect-*` CSS
  classes); see [errors-diagnostics.md](errors-diagnostics.md).
- `[PersistentState(AllowUpdates = ...)]` does not control whether a value is captured when the circuit pauses.
  `RestoreBehavior.SkipLastSnapshot` skips restoring after reconnection (use it for data that must be fresh).
- Disconnected (not paused) circuits are kept by the server for `DisconnectedCircuitRetentionPeriod` (default 3
  minutes) up to `DisconnectedCircuitMaxRetained` (default 100); reconnect fails after that and the user gets a fresh
  circuit.

## State containers and cascading state

In-memory container service with a change event (not persistent):

```csharp
public sealed class StateContainer
{
    private string _value = string.Empty;

    public event Action? OnChange;

    public string Value
    {
        get => _value;
        set
        {
            _value = value;
            OnChange?.Invoke();
        }
    }
}
```

Register `AddScoped<StateContainer>()` in the server project and `AddSingleton<StateContainer>()` in `.Client` or
standalone WebAssembly.

```razor
@implements IDisposable
@inject StateContainer State

<p>@State.Value</p>

@code
{
    protected override void OnInitialized() => State.OnChange += OnStateChanged;

    private void OnStateChanged() => _ = InvokeAsync(StateHasChanged);

    public void Dispose() => State.OnChange -= OnStateChanged;
}
```

- Subscribe in `OnInitialized`, unsubscribe in `Dispose`. Wrap `StateHasChanged` in `InvokeAsync` when changes can
  originate outside the renderer context.
- A scoped container on Server is per circuit; on static SSR per request; client-side it behaves like a singleton.
  A static-SSR page cannot be notified of changes (no live connection).
- Root-level `CascadingValueSource<T>` with `NotifyChangedAsync()` gives the same effect without injecting the service
  everywhere; subscribers must be interactive. Prefer granular objects; any change rerenders all subscribers.

## Live updates and polling

A screen that follows changing data is easier to keep correct when one service owns the refresh, rather than timers in
each component.

- Prefer push (server-sent events, SignalR). When the stream drops, reconnect with backoff, and poll meanwhile if the
  data must stay fresh.
- One stream per tab: the service multiplexes every subscription in the tab over it rather than each component
  opening its own. For streams the browser opens (WebAssembly, JS `EventSource`, a stream through the host's
  forwarder): without HTTP/2, browsers cap server-sent event connections at six per browser and domain, shared by all
  tabs, so serve them over HTTP/2 as well. An Interactive Server feed opens its stream on the server.
- Stop polling while the tab is hidden (Page Visibility API: a JS module listens for `visibilitychange` and calls a
  `[JSInvokable]` method), and read once when the tab becomes visible again.
- If the backend can write trailing data after a terminal status, read once more after it.
- Take time from an injected `TimeProvider` (`new PeriodicTimer(interval, timeProvider)`, `.NET 8+`), so tests drive it
  with `FakeTimeProvider.Advance` instead of waiting.
- Update the UI from the service callback with `InvokeAsync(StateHasChanged)`; dispose the timer, the stream and the
  subscription with the component.

```csharp
public sealed class OrderFeed(IOrderApi api, TimeProvider timeProvider) : IAsyncDisposable
{
    private readonly CancellationTokenSource _stop = new();

    public event Func<OrderStatus, Task>? Changed;

    public async Task PollAsync(Guid orderId, TimeSpan interval, CancellationToken cancellationToken = default)
    {
        using CancellationTokenSource linked = CancellationTokenSource.CreateLinkedTokenSource(_stop.Token, cancellationToken);
        using PeriodicTimer timer = new(interval, timeProvider);
        try
        {
            while (await timer.WaitForNextTickAsync(linked.Token))
            {
                OrderStatus status = await api.GetStatusAsync(orderId, linked.Token);
                if (Changed is { } changed)
                {
                    // Await every subscriber, not only the last one a multicast delegate would return.
                    foreach (Func<OrderStatus, Task> handler in changed.GetInvocationList().Cast<Func<OrderStatus, Task>>())
                    {
                        await handler(status);
                    }
                }
            }
        }
        catch (OperationCanceledException) when (linked.IsCancellationRequested)
        {
            // Disposed or cancelled by the caller: stop quietly.
        }
    }

    public async ValueTask DisposeAsync()
    {
        await _stop.CancelAsync();
        _stop.Dispose();
    }
}
```

## Browser storage

`ProtectedLocalStorage` and `ProtectedSessionStorage` encrypt values with ASP.NET Core Data Protection before writing
to `localStorage` / `sessionStorage`. **Interactive Server only** (not WebAssembly).

```razor
@using Microsoft.AspNetCore.Components.Server.ProtectedBrowserStorage
@inject ProtectedLocalStorage Store

@if (_count is null)
{
    <p>Loading...</p>
}
else
{
    <p>Count: @_count</p>
}

@code
{
    private int? _count;

    protected override async Task OnInitializedAsync()
    {
        if (RendererInfo.IsInteractive)       // `.NET 9+`; JS interop is impossible while prerendering
        {
            ProtectedBrowserStorageResult<int> result = await Store.GetAsync<int>("count");
            _count = result.Success ? result.Value : 0;
        }
    }

    private async Task IncrementAsync()
    {
        _count = (_count ?? 0) + 1;
        await Store.SetAsync("count", _count.Value);
    }
}
```

| Store | Scope |
|---|---|
| `ProtectedLocalStorage` | per browser, shared across tabs, survives restarts, cleared with private browsing |
| `ProtectedSessionStorage` | per tab, survives reload, lost when tab or browser closes; safer (no cross-tab overwrite) |

- `GetAsync<T>` returns a result with `Success` and `Value`; always check `Success` (missing, tampered or
  undecryptable data).
- No browser exists while prerendering, so interop throws. Either defer loading until `RendererInfo.IsInteractive`
  (`.NET 9+`; earlier use `OnAfterRenderAsync` plus `StateHasChanged`), or disable prerendering on `Routes` and
  `HeadOutlet` (`new InteractiveServerRenderMode(prerender: false)`; also disables prerendering of head content).
- Load navigation-dependent values in `OnParametersSetAsync`: `OnInitializedAsync` runs once per instance.
- Keep values small (they cross the network); do not store secrets the user must not tamper with; data is protected
  by key, so share Data Protection keys across servers.
- For many consumers, wrap loading in a provider component that cascades itself
  (`<CascadingValue Value="this">@ChildContent</CascadingValue>` rendered after load); it does not rerender other
  subscribers by itself.
- WebAssembly: use your own JS interop around `localStorage` (values are readable and editable by the user).
- A choice the first paint depends on (light or dark color mode) goes in a cookie as well: browser storage is out of
  reach while prerendering, but `App.razor` reads the cookie from the cascading `HttpContext` and sets the mode on
  `<html>`, so the prerender starts in the right colors instead of flashing. Without the cookie, fall back to
  `prefers-color-scheme`. Write the cookie from JS (`document.cookie`) or an endpoint: an interactive component cannot
  set response headers.

## Service lifetimes and scope

| Lifetime | Interactive Server | WebAssembly (and Auto client side) | Static SSR |
|---|---|---|---|
| Singleton | shared by every user of the app | one per browser app instance | app-wide |
| Scoped | **per circuit** (new window, tab or reload = new circuit); not per message | no scopes: behaves like singleton | per HTTP request |
| Transient | new per resolve; disposable instances are held until the circuit ends | same, held for the app lifetime | per resolve |

- Defaults: `NavigationManager` and `IJSRuntime` are scoped on Server and singleton on the client; `HttpClient` is scoped
  and registered by the client app (not configured by default on the server).
- A server singleton cannot take `IJSRuntime`; make the service scoped or pass `IJSRuntime` as an argument.
- **Never** use `IDisposable` transients (the container keeps them for the circuit lifetime: a leak). Use scoped
  services or `OwningComponentBase`.
- Singleton state is shared across users: never keep per-user data there unless keyed per user. Scoped is the
  per-user unit on Server.
- Register shared services in both the server and `.Client` projects (or one `ConfigureCommonServices` method called from
  both) so prerendering works; prerendering resolves client services on the server.
- `HttpContext` exists only in static SSR / prerender requests; read what you need (claims, headers) during that phase
  and carry it as state. Do not depend on `IHttpContextAccessor` in interactive components.
- Server-side scoped services are disposed when the circuit is torn down (for example after
  `DisconnectedCircuitRetentionPeriod`).
- Outgoing `HttpClient` handlers reach circuit-scoped services through a `CircuitHandler` that stores the circuit's
  `IServiceProvider` in an `AsyncLocal` accessor (both registered scoped).

## OwningComponentBase

A DI scope tied to the **component** rather than the circuit: `@inherits OwningComponentBase<AppDbContext>`, then use
`Service.Users` in markup.

- `OwningComponentBase<TService>` exposes `Service`; `OwningComponentBase` exposes `ScopedServices`
  (`IServiceProvider`) for `GetRequiredService<T>()`. Services created there are disposed with the component.
- `@inject` and `[Inject]` services are **not** in that scope; they stay circuit-scoped.
- `.NET 10`: the type has `DisposeAsyncCore` and supports async disposal of the scope (`IAsyncDisposable`).
- Typical use: a short-lived `DbContext` per component rather than per circuit (a circuit-long context accumulates
  tracked entities and stale data).

## Avoid static state

- `static` fields are shared by every user and circuit in the process: data leaks between users, no cleanup, race
  conditions. Use scoped services (Server) or a container per user.
- `static` caches are fine only for immutable, non-user data guarded for thread safety. Never keep `HttpContext`,
  `ClaimsPrincipal` or request data in statics.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/prerendered-state-persistence?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/server?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/protected-browser-storage?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/state-management/?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/dependency-injection?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/prerender?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- https://learn.microsoft.com/en-us/dotnet/api/system.threading.periodictimer.-ctor
- https://learn.microsoft.com/en-us/dotnet/api/microsoft.extensions.time.testing.faketimeprovider
- https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API
- https://developer.mozilla.org/en-US/docs/Web/API/EventSource
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/httpcontext?view=aspnetcore-10.0
- https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-color-scheme

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
