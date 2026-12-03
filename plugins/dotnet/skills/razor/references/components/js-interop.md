# JavaScript Interop

Calling JavaScript from .NET, calling .NET from JavaScript, isolation modules, object references, streams, `.NET 10`
APIs, `[JSImport]`/`[JSExport]`, JS initializers and scripts under static SSR.
Applies to: .NET 8–10 (Blazor Web App); version tags where newer.

## Contents

- [When interop is allowed](#when-interop-is-allowed)
- [Calling JavaScript from .NET](#calling-javascript-from-net)
- [Isolation modules and collocated files](#isolation-modules-and-collocated-files)
- [Disposal and JSDisconnectedException](#disposal-and-jsdisconnectedexception)
- [Calling .NET from JavaScript](#calling-net-from-javascript)
- [Constructors and properties (.NET 10)](#constructors-and-properties-net-10)
- [Byte arrays and streams](#byte-arrays-and-streams)
- [JSImport and JSExport](#jsimport-and-jsexport)
- [JS initializers](#js-initializers)
- [Scripts with static SSR and enhanced navigation](#scripts-with-static-ssr-and-enhanced-navigation)
- [Limits, timeouts and security](#limits-timeouts-and-security)
- [Sources](#sources)

## When interop is allowed

| Situation | Rule |
|---|---|
| Prerendering and static SSR | JS calls are impossible (no browser yet); `OnAfterRender{Async}` does not run either |
| After interactivity | call from `OnAfterRenderAsync(bool firstRender)` or from event handlers |
| `ElementReference` (`@ref`) | valid only after render; an unpopulated reference reaches JS as `null` |
| Interactive Server | calls cross the network (async, can time out, can fail with a disconnected circuit) |
| WebAssembly | in process; sync calls possible; no circuit |

- Interop is always asynchronous at the API level, even for synchronous JS functions.
- `ElementReference` is a struct and cannot be a component parameter; share it with a child through an
  `IObservable<ElementReference>` the parent notifies from `OnAfterRender`.
- Only mutate DOM that Blazor never renders into (empty elements); otherwise the next diff conflicts with your changes.
- APIs requiring a user gesture (Fullscreen, clipboard in some browsers) cannot go through Server interop: trigger them
  from a JS `onclick`, not `@onclick`.
- Prefer a Blazor-native approach when one exists; keep interop small and batched ([performance.md](performance.md)).

## Calling JavaScript from .NET

```razor
@inject IJSRuntime JS

@code
{
    private async Task CopyAsync(string text)
    {
        await JS.InvokeVoidAsync("navigator.clipboard.writeText", text);
        string title = await JS.InvokeAsync<string>("getPageTitle");
    }
}
```

- Identifiers are relative to `window`: `"someScope.someFunction"` calls `window.someScope.someFunction`. No registration.
- Arguments and results must be JSON serializable (System.Text.Json: lowercase member names, public get/set, no fields,
  no circular references). Serialization is always reflection based. JS Promises are awaited.
- Overloads take a `CancellationToken` or `TimeSpan` (per-call timeout).
- Class fields of type `function` are unsupported; use methods or arrow-function fields.
- WebAssembly only: sync calls through `IJSInProcessRuntime` (`Invoke<T>`) or `IJSInProcessObjectReference`:

```csharp
IJSInProcessRuntime inProcess = (IJSInProcessRuntime)JS;
string value = inProcess.Invoke<string>("getValue");
```

- Detect WebAssembly with `OperatingSystem.IsBrowser()`. Components that run on both sides must use the async API.
- Avoid inline `onclick` attributes (CSP). Put `<script>` tags in `App.razor` / layouts, not in `.razor` components
  (a component script is only safe when it is guaranteed static SSR without enhanced navigation).

## Isolation modules and collocated files

JS modules avoid global pollution and load on demand.

```javascript
// Components/Pages/Chart.razor.js
export function init(canvas, options)
{
    // draw into canvas
}
```

```razor
@implements IAsyncDisposable
@inject IJSRuntime JS

<canvas @ref="_canvas"></canvas>

@code
{
    private ElementReference _canvas;
    private IJSObjectReference? _module;

    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender)
        {
            _module = await JS.InvokeAsync<IJSObjectReference>("import", "./Components/Pages/Chart.razor.js");
            await _module.InvokeVoidAsync("init", _canvas, new { smooth = true });
        }
    }

    async ValueTask IAsyncDisposable.DisposeAsync()
    {
        if (_module is not null)
        {
            try
            {
                await _module.DisposeAsync();
            }
            catch (JSDisconnectedException)
            {
                // Server circuit already gone
            }
        }
    }
}
```

- `import` path is the static web asset path: `./Components/Pages/Chart.razor.js` for a collocated file
  (`{Component}.razor.js` next to the component; `.NET 8+` template layout includes the `Components/` folder), moved to
  `wwwroot` on publish. Never add a `<script>` tag for it; `import()` loads and caches it.
- From a Razor class library: `./_content/{PACKAGE ID}/{PATH}/{Component}.razor.js` (package id defaults to the assembly
  name; the leading `./` is required).
- Dynamic `import("/module.js")` works for plain wwwroot modules. In a Blazor Web App the import map resolves fingerprinted
  module names ([layouts-styling-assets.md](layouts-styling-assets.md)).

## Disposal and JSDisconnectedException

- Dispose every `IJSObjectReference` / `IJSInProcessObjectReference` you create (the reference map leaks otherwise) and
  every `DotNetObjectReference`. At minimum always dispose the .NET-side objects.
- On Interactive Server, calls and `Dispose{Async}` on object references throw `JSDisconnectedException` once the circuit
  is gone: catch it in `DisposeAsync`. WebAssembly has no circuit, so no try/catch is needed there.
- In `.NET 10` the list of members that can throw it also includes `InvokeConstructorAsync`, `GetValueAsync` and
  `SetValueAsync` (and their sync twins).
- Do **not** run DOM cleanup JS from `Dispose`: the DOM may already be gone and the server renderer disposed. Observe
  removal with a `MutationObserver` on a scoped ancestor (not `document.body`) or a custom element's
  `disconnectedCallback`.
- Lifecycle details: [lifecycle-and-rendering.md](lifecycle-and-rendering.md).

## Calling .NET from JavaScript

Static method (public, static, `[JSInvokable]`, optional custom identifier):

```csharp
public static class Callbacks
{
    [JSInvokable("Notify")]
    public static Task NotifyAsync(string message) => Task.CompletedTask;
}
```

```javascript
await DotNet.invokeMethodAsync('MyApp', 'Notify', 'saved');
```

Instance method through `DotNetObjectReference`:

```razor
@implements IDisposable
@inject IJSRuntime JS

@code
{
    private DotNetObjectReference<Resizer>? _self;

    protected override async Task OnAfterRenderAsync(bool firstRender)
    {
        if (firstRender)
        {
            _self = DotNetObjectReference.Create(this);
            await JS.InvokeVoidAsync("watchSize", _self);
        }
    }

    [JSInvokable]
    public void OnResize(int width) => _width = width;

    private int _width;

    public void Dispose() => _self?.Dispose();
}
```

```javascript
window.watchSize = (dotNetHelper) =>
{
    window.addEventListener('resize', () => dotNetHelper.invokeMethodAsync('OnResize', window.innerWidth));
};
```

- Instance callbacks take no assembly name. Dispose the reference from .NET (`Dispose()`), or from JS with
  `dotNetHelper.dispose()`. A scoped pattern: `using DotNetObjectReference<T> reference = DotNetObjectReference.Create(helper);`.
- `DotNet.invokeMethod` (sync) works only client-side for non-async targets. Open generic methods are unsupported on
  static methods but supported on instance methods.
- A callback that changes component state must call `StateHasChanged` through `InvokeAsync` (it arrives on the renderer
  context, but completion order of async calls is unpredictable).
- Helper classes outside components need `[DynamicDependency(nameof(Method))]` on the constructor so trimming and AOT keep
  the method ([webassembly-aot-trimming.md](webassembly-aot-trimming.md)).
- With many component instances or users, wrap the callback in a helper class with `[JSInvokable]`.
- JS object references: `DotNet.createJSObjectReference(obj)` and `DotNet.disposeJSObjectReference(ref)` (the reference of
  `window` needs no disposal).

## Constructors and properties (.NET 10)

`.NET 10` adds object-model access on `IJSRuntime` / `IJSObjectReference` (and sync twins `InvokeConstructor`, `GetValue`,
`SetValue` on `IJSInProcessRuntime` / `IJSInProcessObjectReference`), each with `CancellationToken` / `TimeSpan` overloads:

```csharp
// JS: window.TestClass = class { constructor(text) { this.text = text; } getTextLength() { return this.text.length; } };
IJSObjectReference instance = await JS.InvokeConstructorAsync("TestClass", "Blazor!");
string text = await instance.GetValueAsync<string>("text");
int length = await instance.InvokeAsync<int>("getTextLength");
await JS.SetValueAsync("testObject.num", 20);
int num = await JS.GetValueAsync<int>("testObject.num");
```

- `InvokeConstructorAsync` calls the constructor with `new`.
- `GetValueAsync` throws `JSException` if the property is missing or set-only. `SetValueAsync` throws if the property is
  get-only or not writable; it creates the property when it is undefined and the object is extensible.
- Dispose the returned `IJSObjectReference`.

## Byte arrays and streams

- `byte[]` crosses without Base64 (`.NET 6+`; JS sees `Uint8Array`) in both directions.
- .NET to JS stream: `new DotNetStreamReference(stream: s, leaveOpen: false)` passed via `InvokeVoidAsync`; JS reads
  `await streamRef.arrayBuffer()` or `await streamRef.stream()`. The stream is disposed after transmission unless
  `leaveOpen: true`.
- JS to .NET stream: JS returns a `Uint8Array`; C# receives `IJSStreamReference` and calls
  `await reference.OpenReadStreamAsync(maxAllowedSize: 10_000_000)` (default limit 512,000 bytes).
- Server JS-to-.NET payloads are capped by `HubOptions.MaximumReceiveMessageSize` (default 32 KB); there is no limit hub
  to client and none on WebAssembly. Use streams for large data.
- Unmarshalled interop (`IJSUnmarshalledRuntime`) is obsolete since `.NET 7`; use `[JSImport]` / `[JSExport]`.

## JSImport and JSExport

`.NET 7+`, client-side only (standalone WebAssembly and `InteractiveWebAssembly`); not for Server. `IJSRuntime` remains the
cross-mode API. Requires `<AllowUnsafeBlocks>true</AllowUnsafeBlocks>` in the project file.

```csharp
using System.Runtime.InteropServices.JavaScript;
using System.Runtime.Versioning;

[SupportedOSPlatform("browser")]
public static partial class Interop
{
    [JSImport("getMessage", "Interop")]
    internal static partial string GetMessage();

    [JSImport("globalThis.console.log")]
    internal static partial void Log([JSMarshalAs<JSType.String>] string message);

    [JSExport]
    internal static string GetMessageFromDotNet() => "Hello from .NET";
}
```

```csharp
await JSHost.ImportAsync("Interop", "../Components/Pages/Interop.razor.js");   // before the first call
```

- The module name is unique and must match between `ImportAsync` and `[JSImport]` (prefix with your namespace in
  libraries). The path is relative to the `dotnet.js` base. `ImportAsync` can run repeatedly without significant cost; for an
  app-wide import call it in `Program.cs` before `RunAsync`, guarded by `OperatingSystem.IsBrowser()`.
- Global functions need no module (`globalThis.console.log`).
- JS calls an export: `const { getAssemblyExports } = await globalThis.getDotnetRuntime(0);` then
  `(await getAssemblyExports("MyApp.dll")).MyApp.Interop.GetMessageFromDotNet()`.
- Marshalling is automatic; `JSMarshalAs<JSType.X>` picks the JS type (for example `long` as Number or BigInt). `Action` /
  `Func` become callable functions, `Task` a Promise.
- Collocated JS in a Razor class library is not supported for `[JSImport]`: place the file under the RCL's `wwwroot` and use
  `_content/{PACKAGE ID}/{PATH}`.
- Faster and more stable than classic interop ([performance.md](performance.md)).

## JS initializers

A file `wwwroot/{ASSEMBLY NAME}.lib.module.js` (RCL: `{PACKAGE ID}.lib.module.js`) is detected automatically; never add a
`<script>` for it.

```javascript
export function afterWebStarted(blazor)
{
    blazor.addEventListener('enhancedload', () => console.log('page updated'));
}
```

| App type | Hooks |
|---|---|
| Blazor Web App (`.NET 8+`) | `beforeWebStart(options)`, `afterWebStarted(blazor)`, `beforeServerStart(options, extensions)`, `afterServerStarted(blazor)`, `beforeWebAssemblyStart(options, extensions)`, `afterWebAssemblyStarted(blazor)` |
| Blazor Server, standalone WebAssembly, Hybrid | `beforeStart(options, extensions)`, `afterStarted(blazor)` |
| WebAssembly runtime (`.NET 8+`) | `onRuntimeConfigLoaded(config)`, `onRuntimeReady({ getAssemblyExports, getConfig })`; may return a Promise |

- In a Web App the legacy `beforeStart` / `afterStarted` do not run unless `Blazor.start({ enableClassicInitializers: true })`.
- Initializers can append `<script>` tags to `<head>` (order preserved) but only guarantee load order, not completion of what the
  scripts await.
- Manual start: `<script src="_framework/blazor.web.js" autostart="false"></script>` then `Blazor.start({ ... })` with
  `ssr`, `circuit` and `webAssembly` option groups ([errors-diagnostics.md](errors-diagnostics.md)).
- MVC and Razor Pages apps do not auto-load initializers.

## Scripts with static SSR and enhanced navigation

A page-specific `<script>` outside the layout does not rerun on enhanced navigation. Subscribe to
`blazor.addEventListener('enhancedload', cb)` (fires on every enhanced update, including streaming updates;
`enhancednavigationstart` and `enhancednavigationend` fire before and after each enhanced navigation) from an
`afterWebStarted` initializer, and
use a `MutationObserver` for specific elements. The documented pattern is a small library component that renders a
custom `<page-script src="...">` element whose module exports `onLoad()`, `onUpdate()` and `onDispose()`.

- Scripts loaded through `HeadContent` are not unloaded on navigation (except in static SSR without enhanced navigation).
- `data-permanent` keeps script-modified DOM across enhanced updates ([render-modes-and-hosting.md](render-modes-and-hosting.md)).

## Limits, timeouts and security

- Server interop has a 1 minute default timeout, surfacing as `OperationCanceledException`. Change globally or per call:

```csharp
builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents(options => options.JSInteropDefaultCallTimeout = TimeSpan.FromSeconds(80));

string result = await JS.InvokeAsync<string>("longRunning", TimeSpan.FromSeconds(80), ["arg"]);
```

- Cancel long JS work with a JS `AbortController` plus a C# `CancellationTokenSource`.
- Treat every `[JSInvokable]` method as a public endpoint: validate input, authorize, bound resources and allocate DI
  instances as scoped ([security.md](security.md)). Treat values returned from JS as untrusted.
- Wrap interop in `try`/`catch` on Server (calls can fail or time out); never write user data with `innerHTML`.
- `.NET 10` serves `blazor.web.js` as a fingerprinted static asset ([layouts-styling-assets.md](layouts-styling-assets.md)).

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/javascript-interoperability/call-javascript-from-dotnet?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/javascript-interoperability/call-dotnet-from-javascript?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/javascript-interoperability/import-export-interop?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/javascript-interoperability/static-server-rendering?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/startup?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
