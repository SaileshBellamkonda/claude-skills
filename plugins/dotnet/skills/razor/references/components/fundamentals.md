# Razor Component Fundamentals

Component anatomy, naming and namespaces, parameters, child content, cascading values, generic components, `@key`,
`@ref`, `DynamicComponent`, dependency injection and Razor class libraries.
Applies to: .NET 8–10 (Blazor Web App); version tags where a feature is newer.

## Contents

- [Anatomy](#anatomy)
- [Naming, namespaces and _Imports.razor](#naming-namespaces-and-_importsrazor)
- [Parameters](#parameters)
- [Child content and RenderFragment](#child-content-and-renderfragment)
- [Attribute splatting](#attribute-splatting)
- [Cascading values](#cascading-values)
- [Generic components](#generic-components)
- [@key](#key)
- [@ref](#ref)
- [DynamicComponent](#dynamiccomponent)
- [Dependency injection in components](#dependency-injection-in-components)
- [Razor class libraries](#razor-class-libraries)
- [Performance notes](#performance-notes)
- [Sources](#sources)

## Anatomy

A `.razor` file compiles to a C# partial class deriving from `ComponentBase`. Directive reference:
[directives](../syntax/directives-and-directive-attributes.md); syntax: [syntax](../syntax/syntax.md).

Single file (template style):

```razor
@page "/counter"
@rendermode InteractiveServer

<PageTitle>Counter</PageTitle>
<p role="status">Count: @_count</p>
<button class="btn btn-primary" @onclick="Increment">Add</button>

@code
{
    private int _count;

    private void Increment() => _count++;
}
```

Code-behind (keep non-trivial logic out of markup): `Counter.razor` holds markup and directives, `Counter.razor.cs`
holds the partial class.

```csharp
namespace MyApp.Components.Pages;

public partial class Counter
{
    private int _count;

    [Inject]
    private ILogger<Counter> Logger { get; set; } = default!;

    private void Increment() => _count++;
}
```

- Namespace and class name must match the generated class (derived from the file name and folder).
- `@using` in `_Imports.razor` applies to `.razor` files only; the `.razor.cs` file needs its own `using` lines.
- A base class shared by several components: `@inherits MyBase` where `MyBase : ComponentBase` (a plain `.cs` class).
  Use it for shared members; use a partial class only for one component.
- Directive order convention: `@page`, `@rendermode`, `@using` groups, then other directives alphabetically; no blank
  lines between directives, one blank line before markup.
- `@attribute [Authorize]` adds an attribute to the generated class; `@attribute [Route("...")]` can replace `@page`.
- Async methods return `Task` or `ValueTask`, never `void`.
- Extra whitespace is stripped; `@preservewhitespace true` (component or `_Imports.razor`) keeps it.
- Static assets: base-relative URLs (`/images/logo.png`); `~/` and tag helpers are not supported in components.

## Naming, namespaces and _Imports.razor

- Component names start with an uppercase letter and are PascalCase (`ProductDetail.razor`; `productDetail.razor` is not
  a component). Routable pages use kebab-case URLs by convention (`@page "/product-detail"`).
- Namespace resolution priority: `@namespace` in the file, then the project `RootNamespace`, then project namespace
  plus folder path (`MyApp` + `Components/Pages/Home.razor` becomes `MyApp.Components.Pages`).
- Use a component by simple name after a `@using`, or by full name (`<MyApp.Admin.ProductDetail />`). `global::` and
  partially qualified names (`<Layout.NavMenu>`) do not work. Aliased usings work.
- `_Imports.razor` (one per folder, cascading down) holds shared usings, `@inject`, `@layout`, `@attribute`:

```razor
@using Microsoft.AspNetCore.Components.Forms
@using Microsoft.AspNetCore.Components.Routing
@using Microsoft.AspNetCore.Components.Web
@using static Microsoft.AspNetCore.Components.Web.RenderMode
```

- Blazor Web App: an `@inject` in `Components/_Imports.razor` resolves two instances in page components (the static
  `App` plus the page); put it in `Components/Pages/_Imports.razor` instead.

## Parameters

A parameter is a public auto-property with `[Parameter]`.

```razor
@code
{
    [Parameter, EditorRequired]
    public string Title { get; set; } = string.Empty;

    [Parameter]
    public int Count { get; set; } = 1;

    [Parameter]
    public EventCallback<int> OnChanged { get; set; }
}
```

| Rule | Detail |
|---|---|
| Auto-properties only | no logic in `get`/`set` (causes extra renders, loops and overwrites); transform in `OnParametersSet` or a separate property |
| Never write to your own parameter after first render | a parent rerender overwrites the change; see patterns below |
| `[EditorRequired]` | build and design-time warning only, not a runtime check, not a null guarantee; valid only with `[Parameter]` |
| No `required` modifier, no `init` accessor | components are created by reflection, which bypasses both; use `[EditorRequired]` |
| Initial values allowed | `public int Count { get; set; } = 1;` |
| Attribute value | C# expression; literal string unless prefixed `@`; the attribute **name** never gets `@` |
| No `await`, no mixed text and code | `Title="Set by @(x)"` is a compile error (use `Title="@GetTitle()"`) |
| Route parameters | `@page "/item/{id:int}"` fills `[Parameter] public int Id`; see [routing-navigation.md](routing-navigation.md) |
| Tuples | allowed as parameter and `RenderFragment<T>` types |

Local mutable state derived from a parameter: either copy it once into a private field in `OnInitialized` (ignores later
parent changes), or use the two-way pattern below (`Expanded` plus `ExpandedChanged`; the parent uses `@bind-Expanded`):

```csharp
[Parameter]
public bool Expanded { get; set; }

[Parameter]
public EventCallback<bool> ExpandedChanged { get; set; }

private bool _expanded;

protected override void OnParametersSet() => _expanded = Expanded;

private async Task ToggleAsync()
{
    _expanded = !_expanded;
    await ExpandedChanged.InvokeAsync(_expanded);
}
```

A parent that rerenders (for example via `StateHasChanged`) resets a child that has unchecked parameter types such as
`ChildContent`, but not one without. Rerender rules: [lifecycle-and-rendering.md](lifecycle-and-rendering.md).

## Child content and RenderFragment

```razor
@* Card.razor *@
<div class="card">
    <header>@Header</header>
    <div class="card-body">@ChildContent</div>
</div>

@code
{
    [Parameter]
    public RenderFragment? Header { get; set; }

    [Parameter]
    public RenderFragment? ChildContent { get; set; }
}
```

- Named fragments are child elements: `<Card><Header><h3>Orders</h3></Header><ChildContent>Body</ChildContent></Card>`.
  The default content parameter must be named `ChildContent`; with only that parameter the child elements are the
  content directly (no `<ChildContent>` tag).
- Typed fragments for templates: `RenderFragment<TItem>`; the implicit variable is `context`, renamed with
  `Context="item"` on the component (all fragments) or on a child element:

```razor
@typeparam TItem

<ul>
    @foreach (TItem item in Items)
    {
        <li @key="item">@ItemTemplate(item)</li>
    }
</ul>

@code
{
    [Parameter, EditorRequired]
    public IReadOnlyList<TItem> Items { get; set; } = [];

    [Parameter, EditorRequired]
    public RenderFragment<TItem> ItemTemplate { get; set; } = default!;
}
```

Use it as `<ItemList Items="_pets" Context="pet"><ItemTemplate><b>@pet.Name</b></ItemTemplate></ItemList>`.

- Code-defined fragments: `private RenderFragment _welcome = @<p>Welcome</p>;` and
  `private RenderFragment<Pet> _petRow = pet => @<p>@pet.Name</p>;` (use `<text>` for several root nodes). See
  [templated delegates](../syntax/templated-delegates.md).
- `EventCallback` cannot stand in for a `RenderFragment`.
- Loop variables: copy a `for` variable to a local before using it in child content or a parameter
  (`int copy = i;`), or use `foreach`.
- Interactive components below a static parent cannot receive `RenderFragment` parameters (not serializable); see
  [render-modes-and-hosting.md](render-modes-and-hosting.md).

## Attribute splatting

```razor
<input @attributes="InputAttributes" class="form-control" />

@code
{
    [Parameter(CaptureUnmatchedValues = true)]
    public Dictionary<string, object>? InputAttributes { get; set; }
}
```

- One `CaptureUnmatchedValues` parameter per component; the type must be assignable from `Dictionary<string, object>`
  (`IReadOnlyDictionary<string, object>` also works).
- Order matters: attributes are processed right to left, so the **rightmost** wins. `<div @attributes="Attrs" extra="5" />`
  renders `extra="5"`; `<div extra="5" @attributes="Attrs" />` renders the dictionary's `extra`.
- Avoid in per-row or per-cell components (costly; [performance.md](performance.md)).

## Cascading values

```razor
<CascadingValue Value="_theme" Name="Theme" IsFixed="true">@Body</CascadingValue>

@code
{
    // consumer: [CascadingParameter(Name = "Theme")] private ThemeInfo? Theme { get; set; }
    private readonly ThemeInfo _theme = new();
}
```

- Binding is by **type**; use `Name` on both sides to disambiguate several values of one type.
- `IsFixed="true"` when the value never changes (avoids a subscription per consumer). A new `Value` instance rerenders
  consumers when not fixed.
- Declare cascading parameters `private` (`protected` if subclassed).
- A component may cascade itself (`Value="this"`), the TabSet / Tab pattern: children register in `OnInitialized`.
- Blazor Web App: wrap the `<Router>` in `Routes.razor` with `<CascadingValue>`; wrapping the `Routes` instance in
  `App.razor` is not supported. Authentication state uses `AddCascadingAuthenticationState` ([security.md](security.md)).
- `.NET 8` root-level cascading values (DI, available to interactive components):

```csharp
builder.Services.AddCascadingValue(sp => new AppState());                       // fixed
builder.Services.AddCascadingValue("Group", sp => new AppState());               // named
builder.Services.AddCascadingValue(sp => new CascadingValueSource<AppState>(new AppState(), isFixed: false));
```

  `CascadingValueSource<T>.NotifyChangedAsync()` pushes updates (subscribers must be interactive; static SSR cannot be
  notified). `isFixed: false` subscribes every recipient. Do not register component types this way.
- **Render-mode boundary:** cascading parameters do not cross from a static SSR parent into an interactive child (the
  values are not serializable). Use root-level cascading values (DI) instead. Library authors ship an
  `AddXxxCascadingParameters()` extension.

## Generic components

```razor
@typeparam TItem where TItem : class, IEntity
@attribute [CascadingTypeParameter(nameof(TItem))]
```

- `@typeparam` declares the type parameter; constraints use C# syntax. A component cannot be the generic argument
  (use `DynamicComponent`).
- Type is inferred from a parameter (`IEnumerable<TItem> Items`) or set explicitly: `<ItemList TItem="Pet" ... />`.
- **Cascading type parameter** (`[CascadingTypeParameter]`): descendants nested as child content in the same markup that
  declare a `@typeparam` with the **exact same name** and have no explicit or inferred value receive the ancestor's
  type. The nearest ancestor with the name wins; matching is by name only, so avoid generic names like `T`.
- With several cascaded type parameters all must be specified (`<GridColumn TValue="string" TEdit="TextEdit" TItem="User" />`).
- A cascaded type via data cascade (`<CascadingValue Value="data">`) still needs the type given explicitly.

## @key

`@key` controls how the differ maps items to component and DOM instances. Without it Blazor matches by position, so an
insert at the head shifts focus and state; with it an insert adds one instance, a delete removes one, a reorder moves
instances.

```razor
<ol>
    @foreach (Person person in _people)
    {
        <li @key="person.Id"><Details Data="person.Data" /></li>
    }
</ol>
```

- Scope is the parent container (siblings only). Put the key on the repeated element, not on a child inside an
  unkeyed wrapper (`<li><Details @key=... /></li>` keys only inside the `<li>`).
- Keys: model instances (reference equality) or unique ids (`int`, `string`, `Guid`). A duplicate under one parent
  throws.
- Also valid on a single element to force a subtree reset when the bound object changes.
- Small cost; add where state or focus must follow the item ([performance.md](performance.md)).

## @ref

`<Chart @ref="_chart" />` with a field `private Chart? _chart;`; call it from a lambda handler
(`@onclick="() => _chart?.Reset()"`), never directly in the attribute expression.

- The field is populated after render; use it in handlers or `OnAfterRender{Async}`, not in the first `OnInitialized`.
- Never use a reference to mutate child state; use parameters. A component reference is not a JS-interop reference.
- `ElementReference` (`<input @ref="_input" />`) is for JS interop and focus ([js-interop.md](js-interop.md)).

## DynamicComponent

`.NET 6+`. Renders a component chosen at runtime:

```razor
<DynamicComponent Type="_type" Parameters="_parameters" @ref="_dynamic" />

@code
{
    private Type _type = typeof(Alert);
    private DynamicComponent? _dynamic;
    private readonly Dictionary<string, object> _parameters = new() { [nameof(Alert.Message)] = "Saved" };
}
```

- `Parameters` is `IDictionary<string, object>`; pass callbacks with `EventCallback.Factory.Create<T>(this, handler)`.
- `_dynamic.Instance` gives the component (cast to an interface deriving `IComponent` to call it).
- Avoid catch-all parameters when forwarding values to `DynamicComponent`: its own parameters (`Type`, `Parameters`)
  are reserved and shadow same-named child parameters.
- Reflection-created: keep types referenced for the trimmer ([webassembly-aot-trimming.md](webassembly-aot-trimming.md)).

## Dependency injection in components

```razor
@inject IOrderService Orders
@inject ILogger<OrderList> Logger
```

| Form | Notes |
|---|---|
| `@inject Type Name` | generates a property marked `[Inject]` |
| `[Inject] private T Svc { get; set; } = default!;` | code-behind or base class (then derived components need only `@inherits`) |
| Primary constructor on the code-behind class | `.NET 9`: `public partial class OrderList(IOrderService orders)` |
| `[Inject(Key = "name")]` | keyed service, `.NET 8` |

- Services themselves (non-components) use constructor injection only; `@inject` and `[Inject]` do not apply.
- Lifetimes per hosting model, `OwningComponentBase`, disposable transients:
  [state-and-persistence.md](state-and-persistence.md).
- A component that prerenders on the server needs every injected service registered on the server even when the
  component lives in `.Client`; otherwise it throws `Cannot provide a value for {PROPERTY} ... no registered service`.
  Register in both projects, or share a `ConfigureCommonServices(IServiceCollection)` helper.

## Razor class libraries

- SDK `Microsoft.NET.Sdk.Razor` (`dotnet new razorclasslib`); leave "Support pages and views" off for component
  libraries. References `Microsoft.AspNetCore.Components.Web`.
- Consume by full type name or `@using ComponentLibrary`.
- Static web assets in the RCL's `wwwroot` are served at `_content/{PACKAGE ID}/{path}` (package id defaults to the
  assembly name): `<img src="_content/ComponentLibrary/logo.png" />`. Global stylesheet from an RCL in a Blazor Web App:
  `<link href="@Assets["_content/ComponentLibrary/extra.css"]" rel="stylesheet" />` (`.NET 9+`; plain `href` in
  standalone WebAssembly and `.NET 8`).
- CSS isolation bundles of library components are imported into the app's `{Assembly}.styles.css` automatically
  ([layouts-styling-assets.md](layouts-styling-assets.md)).
- Routable components in an RCL: `MapRazorComponents<App>().AddAdditionalAssemblies(typeof(X).Assembly)` (static SSR) and
  `<Router AppAssembly="..." AdditionalAssemblies="[typeof(X).Assembly]">` (interactive routing).
- Collocated JS: `Component.razor.js` is published to the web root; from an RCL import it as
  `./_content/{PACKAGE ID}/{PATH}/{Component}.razor.js` (leading `./` required) via `IJSRuntime` (not `[JSImport]`).
- RCLs, Blazor WebAssembly and Web Apps with WebAssembly auto-add `<SupportedPlatform Include="browser" />`; mark
  browser-unsafe APIs `[UnsupportedOSPlatform("browser")]`.
- Library components should be render-mode agnostic: no pinned `@rendermode`, no server-only assumptions.

## Performance notes

- A child skips a parameter-driven rerender only when all parameters are primitives or known immutable types and none
  changed; your own classes, collections and delegates always count as changed. Prefer immutable parameters and small
  child components.
- Put `@key` on repeated items, use `Virtualize` or paging for long lists, override `ShouldRender` only after measuring.
- Details: [performance.md](performance.md); rerender rules: [lifecycle-and-rendering.md](lifecycle-and-rendering.md#rendering-rules).

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/cascading-values-and-parameters?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/generic-type-support?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/dynamiccomponent?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/class-libraries?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/element-component-model-relationships?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/overwriting-parameters?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/dependency-injection?view=aspnetcore-10.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
