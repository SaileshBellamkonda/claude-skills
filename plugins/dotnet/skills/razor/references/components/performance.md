# Blazor Performance

Rendering cost, avoiding rerenders, `Virtualize`, `QuickGrid`, event throttling, JS interop batching, WebAssembly
download size and startup, Server scaling.
Applies to: .NET 8–10 (Blazor Web App); version tags where a feature is newer.

## Contents

- [Measure first](#measure-first)
- [Avoid unnecessary rerenders](#avoid-unnecessary-rerenders)
- [Parameters and cascading values](#parameters-and-cascading-values)
- [Lists: @key, Virtualize, QuickGrid](#lists-key-virtualize-quickgrid)
- [Events: throttling and debouncing](#events-throttling-and-debouncing)
- [JS interop cost](#js-interop-cost)
- [WebAssembly download size and startup](#webassembly-download-size-and-startup)
- [Static asset delivery](#static-asset-delivery)
- [Interactive Server scaling](#interactive-server-scaling)
- [Checklist](#checklist)
- [Sources](#sources)

## Measure first

- `.NET 10`: Blazor emits metrics and traces for component lifecycle, navigation, event handling and circuits
  (meter and activity names in [errors-diagnostics.md](errors-diagnostics.md)).
- Browser dev tools profiler and `dotnet-counters`-style diagnostics exist for WebAssembly (`.NET 10` docs; needs the
  `wasm-tools` workload; do not ship diagnostics or profilers enabled).
- Optimize measured hot spots only; most Blazor UIs are fast with default conventions.

## Avoid unnecessary rerenders

`ComponentBase` rerenders a child when its parent rerenders unless every parameter is an unchanged primitive or known
immutable type (string, int, bool, DateTime, ...). Custom classes, collections and `RenderFragment`s always count as
changed. Rules recap: [lifecycle-and-rendering.md](lifecycle-and-rendering.md).

| Technique | When |
|---|---|
| Pass primitives or ids instead of objects | child only needs a few values |
| `ShouldRender()` override | large subtree, parameters rarely change |
| Split state into smaller child components | a frequent update (ticker, input) should not rerender siblings |
| `@key` on list items | preserve DOM/component state, cheaper reordering |
| Skip rerender after handlers | handler changes no UI |
| Reusable `RenderFragment` fields | many repeated template instances |

```csharp
private bool _shouldRender;
private string? _previousId;

protected override void OnParametersSet()
{
    _shouldRender = !string.Equals(_previousId, ItemId, StringComparison.Ordinal);
    _previousId = ItemId;
}

protected override bool ShouldRender() => _shouldRender;
```

Skip the rerender after event handlers (disables automatic rerender for **every** handler in that component):

```razor
@implements IHandleEvent

@code
{
    Task IHandleEvent.HandleEventAsync(EventCallbackWorkItem callback, object? arg) =>
        callback.InvokeAsync(arg);
}
```

- Caveat: exceptions from such handlers do not flow to an `ErrorBoundary`. Call `StateHasChanged()` yourself where the
  UI must update.
- Each component instance has a fixed cost, so thousands of tiny components add up. Inline cheap markup, or use a
  `RenderFragment` field instead of a child component:

```razor
@code
{
    private readonly RenderFragment<Item> _row = item => @<tr><td>@item.Name</td></tr>;
}
```

- `RenderFragment` fields can only be assigned in `.razor` files and have no component boundary (no independent
  rerender). See [templated delegates](../syntax/templated-delegates.md).
- Do not call `StateHasChanged` after ordinary handlers or lifecycle methods; it adds renders.

## Parameters and cascading values

- Each parameter has a cost (measured around 15 ms per parameter for a cell component rendered 4,000 times). Bundling
  parameters into one object lowers the count but forces rerenders because the object is a non-primitive.
- `[Parameter(CaptureUnmatchedValues = true)]` with `@attributes` is expensive: avoid it in per-row or per-cell
  components.
- `<CascadingValue Value="x" IsFixed="true">`: with the default `IsFixed="false"` every consumer subscribes to changes
  (substantially more expensive). Set `IsFixed="true"` for values that never change (a service, `this`).
- Overriding `SetParametersAsync` to assign parameters manually yields little (under about 10 percent even at 10,000
  instances in `.NET 10`) and is not recommended.

## Lists: @key, Virtualize, QuickGrid

`@key` (sibling scope, under the same parent) takes a model instance or a unique id (`int`, `string`, `Guid`).
Duplicate keys under one parent throw. It has a small cost: use it for lists whose items carry state or identity
([fundamentals.md](fundamentals.md)). Do not place `@key` on a child inside a per-item wrapper `<div>`; it then scopes
to the wrapper only.

### Virtualize

Renders only visible rows. Use `Items` (an `ICollection<T>`) **or** `ItemsProvider`, never both.

```razor
<Virtualize ItemsProvider="LoadRowsAsync" ItemSize="48" OverscanCount="3" Context="row">
    <ItemContent>
        <div class="row" @key="row.Id">@row.Name</div>
    </ItemContent>
    <Placeholder><div class="row">Loading...</div></Placeholder>
    <EmptyContent><p>No rows.</p></EmptyContent>
</Virtualize>

@code
{
    private async ValueTask<ItemsProviderResult<Row>> LoadRowsAsync(ItemsProviderRequest request)
    {
        int total = await Repo.CountAsync(request.CancellationToken);
        int count = Math.Min(request.Count, total - request.StartIndex);
        Row[] rows = await Repo.PageAsync(request.StartIndex, count, request.CancellationToken);
        return new ItemsProviderResult<Row>(rows, total);
    }
}
```

| Parameter | Notes |
|---|---|
| `ItemSize` | pixels, default `50`; give the real row height (a wrong value costs a second render) |
| `OverscanCount` | extra rows rendered outside the viewport; default `3` in `.NET 10` |
| `Placeholder`, `EmptyContent` (`.NET 8`) | loading and no-data UI |
| `SpacerElement` | default `div`; use `tr` inside `<tbody>` |
| `RefreshDataAsync()` | reload provider data; call `StateHasChanged` if invoked outside an event or lifecycle method |

- Every item and placeholder must have identical height; items stack in one vertical column.
- The scroll container needs `display: block`, `table-row-group` or column `flex`; keyboard scrolling in Chromium
  needs a focusable container (`tabindex`).
- Do not virtualize small lists; the bookkeeping outweighs the gain.

### QuickGrid

Package `Microsoft.AspNetCore.Components.QuickGrid` (`.NET 8`); EF Core adapter
`Microsoft.AspNetCore.Components.QuickGrid.EntityFrameworkAdapter`. Documented as a reference architecture and
performance baseline.

```razor
<QuickGrid Items="_orders" Virtualize="true" ItemSize="40" ItemKey="o => o.Id" Pagination="_paging">
    <PropertyColumn Property="o => o.Number" Sortable="true" />
    <PropertyColumn Property="o => o.Total" Format="C" />
    <TemplateColumn Title="Actions">
        <button @onclick="() => OpenAsync(context.Id)">Open</button>
    </TemplateColumn>
</QuickGrid>
<Paginator State="_paging" />
```

- Data: `Items` (`IQueryable<T>`) or `ItemsProvider`. `ItemKey` supplies `@key` per row.
- With `Virtualize`, keep constant row height and set `ItemSize`; prefer not to virtualize paged or small data.
- `.NET 9`: `OverscanCount`; `.NET 10`: `RowClass` (per-row CSS class function) and `HideColumnOptionsAsync()`.

## Events: throttling and debouncing

High-frequency events (`onmousemove`, `onscroll`, `oninput`) each cross to .NET (and over SignalR on Server).

C# debounce for text input:

```csharp
private CancellationTokenSource? _debounce;

private async Task OnInputAsync(ChangeEventArgs e)
{
    _debounce?.Cancel();
    _debounce?.Dispose();
    _debounce = new CancellationTokenSource();
    CancellationToken token = _debounce.Token;

    try
    {
        await Task.Delay(300, token);
        _results = await Search.QueryAsync(e.Value?.ToString() ?? string.Empty, token);
    }
    catch (OperationCanceledException)
    {
        // superseded by a newer keystroke
    }
}

public void Dispose() => _debounce?.Dispose();
```

- Throttle `mousemove`/`scroll` in JavaScript (for example Lodash `_.throttle`, 500 ms) and call back into .NET through
  a `DotNetObjectReference` and `[JSInvokable]` method ([js-interop.md](js-interop.md)).
- Use `@bind:event="oninput"` with `@bind:after` only when live updates are needed; `onchange` is cheaper.
- Lambdas in large loops (`@onclick="@(e => ...)"`) create new delegates every render. For hundreds of items, precompute
  objects holding an `Action<MouseEventArgs>` and bind `@onclick="button.Action"` with `@key="button.Id"`.

## JS interop cost

- Classic interop is async and JSON-serialized: batch work into one call instead of many fine-grained calls.
- Blazor WebAssembly only: `((IJSInProcessRuntime)JS).Invoke<T>()` is synchronous and slightly cheaper (dispose
  `IJSInProcessObjectReference`). Use only for components that run solely in WebAssembly; they would fail on Server.
- `[JSImport]` / `[JSExport]` (`.NET 7`, WebAssembly) are faster and more stable than classic interop.
- `byte[]` and streams avoid Base64 (`DotNetStreamReference`, `IJSStreamReference`). Blazor's JSON interop uses
  reflection even with source generation.

## WebAssembly download size and startup

| Lever | How |
|---|---|
| IL trimming | on at Release publish, partial by default: [webassembly-aot-trimming.md](webassembly-aot-trimming.md) |
| Avoid AOT unless CPU-bound | AOT makes the download about twice as large; `WasmStripILAfterAOT` mitigates it (needs AOT on) |
| Lazy-load assemblies | `<BlazorWebAssemblyLazyLoad Include="Reports.wasm" />` plus `Router.OnNavigateAsync` ([routing-navigation.md](routing-navigation.md)); name ends `.dll` when Webcil is off |
| Compression | Brotli (highest) and gzip made at publish; the server must negotiate `Content-Encoding` (`br` / `gz`). `<CompressionEnabled>false</CompressionEnabled>` disables (`.NET 8+`) |
| Globalization | `<InvariantGlobalization>true</InvariantGlobalization>`; or pick a subset: `<BlazorIcuDataFileName>icudt_no_CJK.dat</BlazorIcuDataFileName>` (`icudt_EFIGS.dat`, `icudt_CJK.dat`, `icudt.dat`); `<BlazorWebAssemblyLoadAllGlobalizationData>true</BlazorWebAssemblyLoadAllGlobalizationData>` loads everything |
| Time zones | `<InvariantTimezone>true</InvariantTimezone>` (`.NET 8+`) trims zone code and data |
| JSON | `System.Text.Json` only (already the interop serializer); other serializers add weight |
| Runtime relinking | trims `dotnet.wasm`; needs `wasm-tools`, automatic on Release publish; largest win with globalization off |
| `<WasmEnableSIMD>false</WasmEnableSIMD>` | only for browsers without SIMD (on by default since `.NET 8`) |
| `<EmccMaximumHeapSize>` | default 2,147,483,648 bytes; lower it for mobile Safari |
| InteractiveAuto | first visit renders on the server while the bundle downloads, skipping the cold start |

- Assemblies ship in Webcil format (`.wasm` files, `.NET 8+`; `<WasmEnableWebcil>false</WasmEnableWebcil>` reverts to
  `.dll`).
- `.NET 10` startup and caching changes:
  - `blazor.boot.json` is gone: the boot config is inlined in `dotnet.js` with a fingerprinted manifest and content
    hashes; framework files are fingerprinted and cached by the browser.
  - `BlazorCacheBootResources` is removed (Blazor's own cache no longer exists). Integrity checks use the hashes; to
    skip them, load resources via `loadBootResource` and omit `integrity` from `fetch`.
  - Blazor Web App: `<ResourcePreloader />` (after `<base>` in `App.razor`) preloads framework assets (template default).
  - Standalone: opt in to fingerprinting with `<OverrideHtmlAssetPlaceholders>true</OverrideHtmlAssetPlaceholders>`,
    `<script type="importmap"></script>` in `<head>` and `src="_framework/blazor.webassembly#[.{fingerprint}].js"`;
    add `<link rel="preload" id="webassembly" />` to start the download early.
  - `HttpClient` response streaming is on by default in WebAssembly: `ReadAsStreamAsync` returns a
    `BrowserHttpReadStream` without synchronous reads. Opt out per request with
    `SetBrowserResponseStreamingEnabled(false)` or globally with `<WasmEnableStreamingResponse>false</WasmEnableStreamingResponse>`.
  - Tooling that read `blazor.boot.json` (integrity scripts, custom file extensions) must be updated.
- Custom loading: `Blazor.start({ webAssembly: { loadBootResource(type, name, defaultUri, integrity) { ... } } })`
  (documented types: `assembly`, `pdb`, `dotnetjs`, `dotnetwasm`, `timezonedata`; return `null` for default loading).
  Removing `ResourcePreloader` is advised if the callback rewrites URLs.
- Edge enhanced-security mode slows the interpreter; users can add a site exception.
- Show a loading indicator while the bundle downloads (template ships one); see the startup docs for the
  `blazor-load-progress` CSS variables.

## Static asset delivery

`MapStaticAssets` (`.NET 9`) replaces `UseStaticFiles` for assets known at build and publish time: build-time gzip (dev)
or gzip plus Brotli (publish), content-hash ETags, fingerprinting. Simpler and faster than dynamic response
compression. Keep `UseStaticFiles` for assets served from disk or embedded resources. Exclude files with `CompressionExcludePatterns`. Details:
[layouts-styling-assets.md](layouts-styling-assets.md).

## Interactive Server scaling

- Each interactive user holds a circuit: UI state and scoped services live in server memory, so memory is usually the
  first resource exhausted. A minimal app uses about 250 KB per circuit; the docs' sizing example budgets at least
  1.3 GB for 5,000 concurrent users. Measure your own app.
- Transport: WebSockets is best; Long Polling is the fallback. With more than one backend server, sticky sessions are
  required (otherwise "Invocation canceled due to the underlying connection being closed"). Azure SignalR Service is
  optional for scale-out and global reach; Azure App Service needs WebSockets on and session affinity on.
- `HubOptions.MaximumReceiveMessageSize` defaults to 32 KB (large parameters, uploads, JS interop payloads).
- Keep per-circuit state small; never cache large shared data in scoped services.
- Prefer streaming and virtualization over loading large datasets into component fields.
- Each UI event is a network round trip; latency-sensitive interactions (drag, per-keystroke validation) suit
  WebAssembly or client-side JS.
- `.NET 9`: WebSocket compression is on by default (reduces bandwidth, adds security caveats). Disable with
  `AddInteractiveServerRenderMode(o => o.DisableWebSocketCompression = true)` ([render-modes-and-hosting.md](render-modes-and-hosting.md),
  [security.md](security.md)).
- `.NET 10` circuit state persistence lets disconnected or paused circuits release memory
  ([state-and-persistence.md](state-and-persistence.md)).
- Load balancing, sticky sessions and SignalR scale-out: see the hosting guidance linked in Sources.

## Checklist

1. Profile before changing anything; keep a baseline.
2. Replace object parameters with ids or primitives in hot children; use `@key` for lists.
3. `Virtualize` or `QuickGrid` (paging) for lists beyond a few hundred rows.
4. Debounce input; throttle high-frequency DOM events in JS.
5. Batch JS interop; use `[JSImport]` or in-process calls in WebAssembly-only components.
6. Trim, compress, use invariant globalization where acceptable; lazy-load rarely used assemblies.
7. Use `MapStaticAssets`; serve precompressed Brotli for the WebAssembly bundle.
8. Test the published build, not just Debug.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/webassembly-runtime-performance?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/app-download-size?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/performance/javascript-interoperability?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/virtualization?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/quickgrid?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/host-and-deploy/webassembly/bundle-caching-and-integrity-check-failures?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
