# Component Lifecycle and Rendering

Lifecycle methods, render triggers, `StateHasChanged`, threading, async loading patterns, prerender double execution and disposal.
Applies to: .NET 8–10 (Blazor Web App; the lifecycle itself is unchanged since Blazor 3).

## Contents

- [Lifecycle order](#lifecycle-order)
- [SetParametersAsync](#setparametersasync)
- [OnInitialized and OnInitializedAsync](#oninitialized-and-oninitializedasync)
- [OnParametersSet and OnParametersSetAsync](#onparametersset-and-onparameterssetasync)
- [OnAfterRender and OnAfterRenderAsync](#onafterrender-and-onafterrenderasync)
- [Rendering rules](#rendering-rules)
- [ShouldRender](#shouldrender)
- [StateHasChanged](#statehaschanged)
- [InvokeAsync and the synchronization context](#invokeasync-and-the-synchronization-context)
- [Async state and loading patterns](#async-state-and-loading-patterns)
- [Prerender double execution](#prerender-double-execution)
- [Disposal](#disposal)
- [RendererInfo and AssignedRenderMode](#rendererinfo-and-assignedrendermode)
- [ComponentBase vs IComponent](#componentbase-vs-icomponent)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Lifecycle order

First render of an instance, then each later render:

| Step | Method | Runs |
|---|---|---|
| 1 | constructor, property injection | once per instance |
| 2 | `SetParametersAsync(ParameterView)` | every time the parent supplies parameters |
| 3 | `OnInitialized` then `OnInitializedAsync` | once per instance |
| 4 | `OnParametersSet` then `OnParametersSetAsync` | after init, and on each parameter update |
| 5 | render (`ShouldRender` consulted after the first render) | each render |
| 6 | `OnAfterRender(bool firstRender)` then `OnAfterRenderAsync(bool firstRender)` | after the DOM updated, interactive only |

- The synchronous method always runs before its async twin.
- If a lifecycle `Task` is incomplete, the component renders with the state it has, awaits the task, then rerenders.
- A parent renders before its children (rendering decides which children exist). With async init, completion order of
  parent and child is not guaranteed.
- DOM event: handler runs, an incomplete returned `Task` is awaited, rerender happens when the task is returned and
  again when it completes.
- Prerendering waits for quiescence: nothing is sent until every component in the tree finished its lifecycle (see
  [Prerender double execution](#prerender-double-execution)).

## SetParametersAsync

```csharp
public override async Task SetParametersAsync(ParameterView parameters)
{
    if (parameters.TryGetValue(nameof(Param), out string? value))
    {
        // inspect the incoming value before it is assigned
    }

    await base.SetParametersAsync(parameters);
}
```

- Default implementation assigns every `[Parameter]` / `[CascadingParameter]` that has a value in the `ParameterView`;
  missing ones stay unchanged.
- **Prefer** calling `base.SetParametersAsync(parameters)`; it triggers the other lifecycle methods and rendering.
  `await base.SetParametersAsync(ParameterView.Empty)` keeps the lifecycle but ignores incoming values.
- `TryGetValue` matches parameter names case-sensitively, even though route matching is case-insensitive.
- **Avoid** overriding it for ordinary change detection; use `OnParametersSet{Async}` instead.

## OnInitialized and OnInitializedAsync

- One-time setup: read injected services, start the first load. Use `OnInitializedAsync` for awaits.
- Call `await base.OnInitializedAsync()` only when you inherit a custom base class that has logic.
- Leave the component renderable after the synchronous part: an incomplete `Task` triggers a render before it finishes.
- **Pitfall:** runs twice when the component prerenders (once on the server for static HTML, once when it becomes
  interactive). See [Prerender double execution](#prerender-double-execution).

## OnParametersSet and OnParametersSetAsync

Called after initialization and whenever the parent rerenders and supplies either a changed primitive/known immutable
value or **any** complex-typed parameter (the framework cannot see mutation inside a complex object, so it assumes
changed). It can therefore run with unchanged values: compare before reloading.

```razor
@code
{
    [Parameter, EditorRequired]
    public int ProductId { get; set; }

    private int _loadedProductId;
    private Product? _product;

    protected override async Task OnParametersSetAsync()
    {
        if (ProductId == _loadedProductId)
        {
            return;
        }

        _loadedProductId = ProductId;
        _product = await ProductService.GetAsync(ProductId);
    }
}
```

- Route parameters also arrive here. Reload data keyed by the parameter, not in `OnInitializedAsync`, or navigation
  between two URLs of the same page (same component instance) shows stale data.
- Guard against overlapping loads when the parameter can change quickly (cancel the previous `CancellationTokenSource`).

## OnAfterRender and OnAfterRenderAsync

- Runs after the UI updated; element references (`@ref`) are populated. Use for JS interop that touches rendered DOM.
- **Never runs during prerendering or static SSR.** It first runs once the component is interactive.
- `firstRender` is `true` only on the first render of that instance: guard one-time work with it.
- Returning a `Task` does **not** schedule another render (avoids an infinite loop; the other lifecycle methods do).
  If state changed here, call `StateHasChanged()` yourself, guarded by a condition.

Load JS modules and touch the DOM here (guarded by `firstRender`); module lifetime and disposal:
[js-interop.md](js-interop.md).

## Rendering rules

`ComponentBase` rerenders a component:

- after the parent applies an updated parameter set, or a cascading value changes;
- after one of its own event handlers (`EventCallback` or `@onclick`-style handler) ran;
- after it calls `StateHasChanged`.

It **skips** a parameter-driven rerender when every parameter is a primitive or one of the framework's known immutable
types and none changed, or when `ShouldRender()` returns `false`. The known-type list is an implementation detail and
can change. Any other type (your own classes, collections, delegates) counts as changed.

- A parent render recursively rerenders children whose parameters may have changed; split hot UI into child components
  ([performance.md](performance.md)). Never write to your own `[Parameter]` properties
  ([fundamentals.md](fundamentals.md)).

## ShouldRender

```csharp
private bool _shouldRender = true;

protected override bool ShouldRender() => _shouldRender;
```

- Called on every render attempt; the **first render always happens** regardless of the result.
- Default returns `true`. Return `false` only when profiling shows wasted work on a large subtree.
- Suppressing a render does not discard state changes; they appear on the next render that is allowed.

## StateHasChanged

- Enqueues a render for when the renderer is free. Calls coalesce: five calls in a loop produce one render.
- Calls made inside a synchronous handler show up together after the handler returns. To flush an intermediate state,
  call `StateHasChanged()` then `await Task.Yield()` (prefer this to `Task.Delay(1)`).
- **Not needed** after ordinary event handlers or `OnInitialized{Async}` / `OnParametersSet{Async}`: `ComponentBase`
  renders for those.
- **Needed** when:
  1. An async handler has several awaits and you want intermediate renders (the framework only sees the first return
     and the final completion; an `IAsyncEnumerable<T>` loop gets no intermediate renders).
  2. Code outside Blazor's event system raises a change (timer, C# event from a service, SignalR callback).
  3. A component outside the event's subtree must update (state container event; see
     [state-and-persistence.md](state-and-persistence.md)).

## InvokeAsync and the synchronization context

Blazor renders on a per-circuit (Server) or single (WebAssembly) renderer synchronization context. `StateHasChanged`
and anything else that touches component state must run there, otherwise:

> `InvalidOperationException: The current thread is not associated with the Dispatcher. Use InvokeAsync() to switch
> execution to the Dispatcher when triggering rendering or component state.`

```razor
@implements IDisposable
@using System.Timers

<p>Count: @_count</p>

@code
{
    private readonly Timer _timer = new(1000);
    private int _count;

    protected override void OnInitialized()
    {
        _timer.Elapsed += OnElapsed;
        _timer.Start();
    }

    private void OnElapsed(object? sender, ElapsedEventArgs e)
    {
        _ = InvokeAsync(() =>
        {
            _count++;
            StateHasChanged();
        });
    }

    public void Dispose()
    {
        _timer.Elapsed -= OnElapsed;
        _timer.Dispose();
    }
}
```

- Use `InvokeAsync` for callbacks from timers, `Task.Run`, `ContinueWith`, `ConfigureAwait(false)` continuations,
  hardware/service events on other threads.
- Not needed when the call stack is already on the renderer context (lifecycle methods, event handlers, awaited
  continuations without `ConfigureAwait(false)`).
- **Avoid** `Task.Run` for component work on Server (adds thread hops, loses the context); **avoid** blocking calls
  (`.Result`, `.Wait()`): they can deadlock the circuit.
- Service events that fire from the renderer context need no `InvokeAsync`; events raised from background threads do.

## Async state and loading patterns

Render a placeholder while data is `null`, and treat failure as a third state (`_error`):

```razor
@if (_items is null)
{
    <p><em>@(_error ?? "Loading...")</em></p>
}
else
{
    @foreach (Item item in _items)
    {
        <ItemRow @key="item.Id" Item="item" />
    }
}

@code
{
    private Item[]? _items;
    private string? _error;

    protected override async Task OnInitializedAsync()
    {
        try
        {
            _items = await Service.GetItemsAsync();
        }
        catch (HttpRequestException)
        {
            _error = "The item list could not be loaded.";
        }
    }
}
```

- Prerendering has no loading UI for slow children: output waits for quiescence. Add streaming rendering to send
  the placeholder first: `@attribute [StreamRendering]` (`.NET 9+`; `.NET 8` uses `[StreamRendering(true)]`). Streaming
  applies to static SSR and prerendering, needs an unbuffered response, and child components inherit it
  (`[StreamRendering(false)]` opts a subtree out). See [render-modes-and-hosting.md](render-modes-and-hosting.md).
- Streaming plus prerendering loads data twice (static pass and interactive pass). Persist the result
  ([state-and-persistence.md](state-and-persistence.md)).
- Tie background work to a `CancellationTokenSource` cancelled in `Dispose`. `ComponentBase` ignores exceptions from
  canceled tasks returned by lifecycle methods; catch `OperationCanceledException` in your own code elsewhere.
- Components are re-entrant at every `await` of an incomplete task: leave a valid renderable state before awaiting, and
  check for disposal after awaiting a task that did not take your token.
- Do not use `async void` handlers; return `Task`. Unhandled exceptions end the circuit on Server
  ([errors-diagnostics.md](errors-diagnostics.md)). For exceptions caught outside the lifecycle (fire-and-forget,
  `Task.Run`), forward them with `await DispatchExceptionAsync(ex)` (`RenderHandle.DispatchExceptionAsync` for
  `IComponent`) so an `ErrorBoundary` or the normal error logging applies.

## Prerender double execution

Interactive render modes prerender by default: the component runs once on the server for static HTML, then a second
time (new instance) when the circuit or WebAssembly runtime starts. `OnInitialized{Async}` and
`OnParametersSet{Async}` run in both passes; `OnAfterRender{Async}` only in the second.

| Need | Do |
|---|---|
| Avoid refetching and UI flicker | persist state (`.NET 10` `[PersistentState]`, or `PersistentComponentState`) |
| Differ between passes | branch on `RendererInfo.IsInteractive` (`.NET 9+`) |
| JS interop, `localStorage`, measuring DOM | do it in `OnAfterRenderAsync` or an event handler only |
| Component cannot prerender | `@rendermode @(new InteractiveServerRenderMode(prerender: false))` |

- JS interop during prerender throws an `InvalidOperationException` (the component is being statically rendered).
- Internal navigation with interactive routing (a globally interactive `Routes`) has no prerender pass: the page is
  already interactive.
- A non-idempotent side effect (audit write, counter increment) in `OnInitializedAsync` runs twice. Move it to an event
  handler or guard it with `RendererInfo.IsInteractive`.

## Disposal

Implement `IDisposable` (`@implements IDisposable`) or `IAsyncDisposable` when the component owns subscriptions or
resources. The framework disposes the component when it leaves the tree. If a type implements both, only
`DisposeAsync` is called by the framework.

Dispose or unsubscribe:

- C# event handlers and `NavigationManager.LocationChanged` / location-changing handlers
- timers and `CancellationTokenSource` (cancel first)
- `DotNetObjectReference<T>`, `IJSObjectReference` modules (catch `JSDisconnectedException` on Server)
- `PersistingComponentStateSubscription`, `EditContext.OnFieldChanged` handlers

The module disposal pattern (`try`/`await _module.DisposeAsync()`/`catch (JSDisconnectedException)`) is in
[js-interop.md](js-interop.md).

- Do not call `StateHasChanged` from `Dispose` / `DisposeAsync` (not supported; the renderer may be torn down).
- Do not run JS interop DOM cleanup in `Dispose{Async}`: the DOM may already be gone. Use a JS `MutationObserver` or a
  custom element's `disconnectedCallback` instead.
- Disposal timing is not exact: `DisposeAsync` can run before or after an awaited lifecycle task completes, so
  null-check everything (`_timer?.Dispose()`). Keep async disposal short.
- Lambdas subscribed to events cannot be unsubscribed; subscribe a named method (a lambda is acceptable only when the
  publisher cannot outlive the component).
- `OwningComponentBase` disposes its scoped service scope for you ([state-and-persistence.md](state-and-persistence.md)).

## RendererInfo and AssignedRenderMode

`.NET 9` added two properties on `ComponentBase`:

| Member | Values |
|---|---|
| `RendererInfo.Name` | `Static` (server, never interactive), `Server`, `WebAssembly`, `WebView` (Hybrid) |
| `RendererInfo.IsInteractive` | `true` only once interactive; `false` while prerendering or static |
| `AssignedRenderMode` | `InteractiveServerRenderMode`, `InteractiveWebAssemblyRenderMode`, `InteractiveAutoRenderMode`, or `null` (static) |

```razor
<button @onclick="SendAsync" disabled="@(!RendererInfo.IsInteractive)">Send</button>
```

- Use `IsInteractive` to disable controls until handlers are wired; branch on `AssignedRenderMode is null` to emit a
  plain HTML `<form action="/search">` for static SSR and `@bind` plus `@onclick` otherwise.
- `Name` reports where the component executes now; with `InteractiveAuto` it is `Server` first, then `WebAssembly`.

## ComponentBase vs IComponent

`ComponentBase` supplies parameter assignment, the lifecycle methods, `StateHasChanged`, `InvokeAsync` and
`ShouldRender`. Razor files compile to a class inheriting it (change with `@inherits`; see
[directives](../syntax/directives-and-directive-attributes.md)).

Implement `IComponent` directly only for full control of rendering (rare; performance-critical leaf components):

```csharp
public sealed class StaticLabel : IComponent
{
    private RenderHandle _handle;

    [Parameter]
    public string Text { get; set; } = string.Empty;

    public void Attach(RenderHandle renderHandle) => _handle = renderHandle;

    public Task SetParametersAsync(ParameterView parameters)
    {
        parameters.SetParameterProperties(this);
        _handle.Render(builder => builder.AddContent(0, Text));
        return Task.CompletedTask;
    }
}
```

- `IComponent` has no lifecycle, no event auto-rerender (add `IHandleEvent`) and no `OnAfterRender` (add
  `IHandleAfterRender`). You decide when to call `_handle.Render`.
- **Prefer** `ComponentBase`; drop to `IComponent` only after measuring.

## Performance notes

- Rerenders cascade down: split hot UI into child components with primitive or immutable parameters (other types always
  count as changed, so `OnParametersSet{Async}` runs even when nothing changed; compare before reloading).
- Skip needless `StateHasChanged` calls (event handlers and lifecycle methods already render), key repeated items with
  `@key`, and use `Virtualize` for long lists. `ShouldRender` is a last resort, applied only after measuring.
- Details: [performance.md](performance.md).

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/lifecycle?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/component-disposal?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/synchronization-context?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/render-modes?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/prerender?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
