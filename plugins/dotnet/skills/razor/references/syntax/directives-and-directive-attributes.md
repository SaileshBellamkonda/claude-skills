# Directives and directive attributes

Every Razor directive and directive attribute: what it does, which file kinds accept it, a short example and the release
that introduced it.

Applies to: ASP.NET Core 2.0 - 10 (`.cshtml` directives); .NET Core 3.0 - .NET 10 (`.razor` directives and attributes)

## Contents

- [Directive support by file kind](#directive-support-by-file-kind)
- [Directives](#directives)
- [Directive attributes](#directive-attributes)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Directive support by file kind

A directive is an `@` plus a reserved word, written at the top of the file (a directive's position matters only for
`@page`, which must be first in a Razor Page). "Imports" are the shared files: `_ViewImports.cshtml` for Pages and
views, `_Imports.razor` for components. Imports apply to every file in the folder and its subfolders.

| Directive | `.cshtml` | `.razor` | `_ViewImports` | `_Imports.razor` |
|---|---|---|---|---|
| `@addTagHelper` | Yes | No | Yes | No |
| `@attribute` | Yes | Yes | No | Yes |
| `@code` | No | Yes | No | No |
| `@functions` | Yes | Yes (prefer `@code`) | No | No |
| `@implements` | Yes | Yes | No | No |
| `@inherits` | Yes | Yes | Yes | Yes |
| `@inject` | Yes | Yes | Yes | Yes |
| `@layout` | No (set the `Layout` property) | Yes | No | Yes |
| `@model` | Yes | No | Yes | No |
| `@namespace` | Yes | Yes | Yes | Yes |
| `@page` | Yes (Razor Pages only) | Yes (routable component) | No | No |
| `@preservewhitespace` | No | Yes `.NET 5+` | No | Yes |
| `@removeTagHelper` | Yes | No | Yes | No |
| `@rendermode` | No | Yes `.NET 8+` | No | Not documented |
| `@section` | Yes | No | No (definitions are not supported) | No |
| `@tagHelperPrefix` | Yes | No | Yes | No |
| `@typeparam` | No | Yes | No | No |
| `@using` | Yes | Yes | Yes | Yes |

`_ViewImports` supports exactly `@addTagHelper`, `@removeTagHelper`, `@tagHelperPrefix`, `@using`, `@model`, `@inherits`,
`@inject` and `@namespace`; functions and section definitions are not supported. The `@helper` directive is not supported
in ASP.NET Core. For `_Imports.razor` the Learn pages show `@using`, `@namespace`, `@layout`, `@inject` and
`@preservewhitespace`; a render mode in an imports file is not documented, so set it on the component, on `Routes`, or
through a static shorthand property.

Combining multiple imports files (closest to the file wins unless noted):

| Directive | Behavior across `_ViewImports` files |
|---|---|
| `@addTagHelper`, `@removeTagHelper` | All run, in order |
| `@tagHelperPrefix`, `@model`, `@inherits` | Closest file overrides |
| `@using` | All included; duplicates ignored |
| `@inject` | Per property name, closest file overrides |

## Directives

| Directive | Purpose | Example |
|---|---|---|
| `@attribute` | Adds a C# attribute to the generated class; supplies a constant route in a component | `@attribute [Authorize]`, `@attribute [Route(Constants.CounterRoute)]` |
| `@code` | `.razor` only. Members of the component (fields, properties, methods); alias of `@functions`; several blocks allowed | `@code { private int _count; }` |
| `@functions` | Members of the generated class; the only member directive in `.cshtml`; methods with markup act as templating methods | `@functions { string Hi() => "Hello"; }` |
| `@implements` | Implements an interface | `@implements IAsyncDisposable` |
| `@inherits` | Base class (`.cshtml`: derives from `RazorPage<TModel>`; `.razor`: from `ComponentBase`); combinable with `@model` | `@inherits CustomRazorPage<TModel>` |
| `@inject` | Injects a service into a property named by the second token | `@inject IJSRuntime JS` |
| `@layout` | `.razor` only. Layout component of a routable component; in `_Imports.razor` applies to the folder | `@layout MainLayout` |
| `@model` | `.cshtml` only. Type of `Model` (`T` in `RazorPage<T>`); `dynamic` without it. In a Razor Page it names the `PageModel` | `@model LoginViewModel` |
| `@namespace` | Generated namespace; in an imports file it sets the root and folders append; closest file wins, an explicit one in the file has top priority | `@namespace Hello.World` |
| `@page` | `.cshtml`: marks a Razor Page, must be the first directive. `.razor`: makes the component routable | `@page "{id:int?}"`, `@page "/product/{Id:int}"` |
| `@preservewhitespace` | Components only (`.razor`, `_Imports.razor`), `.NET 5+`. Default `false`: edge whitespace is removed | `@preservewhitespace true` |
| `@rendermode` | `.razor` only, `.NET 8+`. Render mode of the component definition | `@rendermode InteractiveServer` |
| `@section` | `.cshtml` only. Content for a layout section | `@section Scripts { <script src="~/js/page.js"></script> }` |
| `@typeparam` | `.razor` only. Generic type parameter; `where` constraints allowed | `@typeparam TItem where TItem : IEntity` |
| `@using` | Adds a C# `using`; in components it also scopes components; aliases and static usings work; in `_Imports.razor` it does not reach `.cs` files | `@using static Microsoft.AspNetCore.Components.Web.RenderMode` |
| `@addTagHelper` | Makes tag helpers available | `@addTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers` |
| `@removeTagHelper` | Removes previously added tag helpers | `@removeTagHelper *, Microsoft.AspNetCore.Mvc.TagHelpers` |
| `@tagHelperPrefix` | Requires a prefix to activate tag helpers | `@tagHelperPrefix th:` |

Tag helper directives are covered in [../pages-and-views/tag-helpers.md](../pages-and-views/tag-helpers.md). In `.cshtml`
set the layout with the property instead of a directive: `@{ Layout = "_Layout"; }`.

`@page` details: [../pages-and-views/pages-fundamentals.md](../pages-and-views/pages-fundamentals.md) and
[../components/routing-navigation.md](../components/routing-navigation.md).

`@rendermode` details: [../components/render-modes-and-hosting.md](../components/render-modes-and-hosting.md). The Blazor
Web App template puts a static using in the imports file so short names resolve; without it write
`@rendermode RenderMode.InteractiveServer`. Values: `InteractiveServer`, `InteractiveWebAssembly`, `InteractiveAuto`.

Namespace example: with `@namespace Hello.World` in `Pages/_ViewImports.cshtml`, `Pages/MorePages/Page.cshtml` compiles into
`Hello.World.MorePages`.

Generic component sketch:

```razor
@typeparam TItem where TItem : IEntity

@foreach (TItem item in Items)
{
    <li>@item</li>
}

@code {
    [Parameter]
    public IReadOnlyList<TItem> Items { get; set; } = [];
}
```

## Directive attributes

Directive attributes change how an element or component tag compiles. They exist **only in `.razor`**.

### `@attributes`

Splats a dictionary of attributes onto an element or component. Capture unmatched attributes with
`CaptureUnmatchedValues`; only one such parameter per component, typed assignable from `Dictionary<string, object>`.

```razor
<div @attributes="AdditionalAttributes" class="card"></div>

@code {
    [Parameter(CaptureUnmatchedValues = true)]
    public Dictionary<string, object>? AdditionalAttributes { get; set; }
}
```

Order matters: attributes are processed so that the **rightmost duplicate wins**. `<div @attributes="Attrs" extra="5" />`
always renders `extra="5"`; `<div extra="5" @attributes="Attrs" />` lets the caller override it. Put `@attributes` last
to let callers override, first to protect your own values.

### `@bind`

Two-way binding between an element or component parameter and a field or property. Default DOM event is `onchange`.

```razor
<input @bind="_name" />
<input @bind="_name" @bind:event="oninput" />
<InputText @bind-Value="_name" />        @* component parameter Value + ValueChanged *@
```

| Modifier | Purpose | Version |
|---|---|---|
| `@bind:event="oninput"` | Bind on `input` instead of `change` (`oninput` or `onchange`) | all |
| `@bind:format="yyyy-MM-dd"` | One `DateTime` format string (no currency or number formats) | all |
| `@bind:culture="culture"` | `CultureInfo` for parsing and formatting | all |
| `@bind:after="Method"` | Run (possibly async) logic after the value is assigned; delegate must return `Action` or `Task`; `EventCallback` is not supported | `.NET 7+` |
| `@bind:get="value"` + `@bind:set="Setter"` | Split read and write; the setter can change the applied value; always used together | `.NET 7+` |
| `@bind-Value:after`, `@bind-Value:get`, `@bind-Value:set` | Same modifiers for a component parameter named `Value` | `.NET 7+` |

```razor
@inject ISearchService SearchService

<input @bind="_searchText" @bind:event="oninput" @bind:after="SearchAsync" />

<input @bind:get="_text" @bind:set="OnTextChanged" @bind:event="oninput" />
<InputText @bind-Value:get="_text" @bind-Value:set="OnTextChanged" />

@code {
    private string? _searchText;
    private string _text = string.Empty;
    private string[]? _results;

    private async Task SearchAsync()
    {
        _results = await SearchService.FetchAsync(_searchText);
    }

    private void OnTextChanged(string value)
    {
        _text = value.Length > 4 ? "Long!" : value;
    }
}
```

Rules:

- Prefer `:get`/`:set` over `value="@x"` plus `@onchange`/`@oninput`. The legacy pattern can leave the element showing a
  different value than the variable; an event handler alone cannot implement two-way binding.
- Across components, a parameter pair `Value` + `ValueChanged` (`EventCallback<T>`) is what `@bind-Value` expects. These are
  equivalent: `<Child Value="@x" ValueChanged="@(v => x = v)" />` and `<Child @bind-Value:get="x" @bind-Value:set="@(v => x = v)" />`.
- An unparsable user value reverts to the previous value when the bind event fires. With `oninput`, a reversion happens on
  each keystroke (an `int` field blocks typing `.`); bind to `string` or use `:get`/`:set` to accept partial input.
- `@bind:format` works with a single `DateTime` format string; `@bind:culture` is the place for non-invariant parsing.

### `@on{EVENT}`

Attaches a delegate to a DOM event (`@onclick`, `@onchange`, `@oninput`, `@onsubmit`, `@onkeydown`, ...). Handlers may be
method groups, lambdas, `Task`-returning or `EventCallback`.

```razor
<button @onclick="IncrementAsync">Add</button>
<button @onclick="() => Remove(item.Id)">Remove</button>
<input @onkeydown="OnKeyDown" @onkeydown:preventDefault />
<div @onclick="OnParentClick">
    <button @onclick="OnChildClick" @onclick:stopPropagation="true">Child</button>
</div>

@code {
    private async Task IncrementAsync(MouseEventArgs args)
    {
        await Task.CompletedTask;
    }

    private void OnKeyDown(KeyboardEventArgs args)
    {
        // args.Key
    }
}
```

| Modifier | Effect |
|---|---|
| `@on{EVENT}:preventDefault` | Prevents the browser default. No value means `true`; a `bool` expression is allowed |
| `@on{EVENT}:stopPropagation` | Stops propagation **within the Blazor scope only**, not in the HTML DOM |

Rules:

- Return `Task` or `ValueTask`, never `async void`: Blazor does not track `void` async methods, so an uncaught exception
  fails the whole process.
- A delegate handler triggers a render automatically; no `StateHasChanged` call is needed.
- A lambda per row of a large loop creates many delegates on every render; move the row into a child component that owns
  its handler ([../components/performance.md](../components/performance.md#avoid-unnecessary-rerenders)). In a `for`
  loop copy the loop variable to a local before capturing it.
- In a Blazor Web App (`.NET 8+`) handlers run only in components with an **interactive** render mode. Under static SSR
  they never run, except form callbacks (`@onsubmit`, `EditForm` `OnSubmit` / `OnValidSubmit`) that handle a posted form.
- Custom events (`.NET 6+`): register the JavaScript event, then declare the mapping in a `.cs` file:

```csharp
[EventHandler("oncustomevent", typeof(CustomEventArgs), enableStopPropagation: true, enablePreventDefault: true)]
public static class EventHandlers
{
}
```

The class must be public, named `EventHandlers` and live in a `.cs` file (import its namespace in the component). The custom
event name must not collide with a built-in Blazor event name, and the JavaScript event must bubble to reach Blazor.

### `@key`

Forces the diffing algorithm to preserve elements or components by key. Keys are **local to the parent element or
component**, not global; keys that clash within one parent throw.

```razor
<ol>
    @foreach (Person person in _people)
    {
        <li @key="person">
            <Details Data="@person.Data" />
        </li>
    }
</ol>
```

- Use object references or unique ids (`int`, `string`, `Guid`) as keys.
- Place the key on the outermost element in the loop body. `<div><Details @key="person" /></div>` scopes the key to the
  inner `<div>` only and does not preserve across items.
- There is a small cost; add it when preserving state or focus matters. Changing the key discards the subtree.

### `@ref`

Captures a component instance or an `ElementReference`. The field is populated only after the element or child renders.

```razor
<Counter @ref="_counter" />
<input @ref="_input" />

@code {
    private Counter? _counter;
    private ElementReference _input;
}
```

- The reference is `null` until the first render; use it from event handlers and `OnAfterRender`/`OnAfterRenderAsync`,
  never in an expression that runs during render.
- Do not use a component reference to mutate child state; pass parameters instead.

### `@formname`

`.NET 8+`. Names a plain HTML form or an `EditForm` for static SSR form handling. The value must be unique so forms in one
component, or from libraries, do not collide. Pair with `[SupplyParameterFromForm]` and the `AntiforgeryToken` component.

```razor
<form method="post" @formname="contact" @onsubmit="SubmitAsync">
    <AntiforgeryToken />
    <InputText @bind-Value="Model!.Name" />
    <button type="submit">Send</button>
</form>

<EditForm Model="Model" FormName="contact-editform" OnValidSubmit="SubmitAsync" />
```

See [../components/forms-binding-validation.md](../components/forms-binding-validation.md).

### `@rendermode` (attribute)

`.NET 8+`. Sets the render mode on a component tag (an instance of a component).

```razor
<Dialog @rendermode="RenderMode.InteractiveServer" />
<Chart @rendermode="@(new InteractiveWebAssemblyRenderMode(prerender: false))" />
```

Passing `prerender: false` disables prerendering for that instance.

## Pitfalls

- `@code` in `.cshtml` and directive attributes in `.cshtml` are errors: the syntaxes belong to different file kinds.
- Directive attributes are case-sensitive: `@Bind`, `@BIND:EVENT` and `@bind:aftEr` are invalid.
- `@page` in a Razor Page must come before every other directive.
- `@using` in `_Imports.razor` does not reach `.cs` files; add a normal `using` there.
- `@bind:after` takes a method returning `Action` or `Task`, not an `EventCallback` parameter. (`@bind-Value:set` can be
  given the `EventCallback<T>` of a chained child, as in the Learn sample.)
- Do not write `@Title="@title"`; component parameters take no `@` on the name.

## Sources

- [Razor syntax reference for ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/razor?view=aspnetcore-10.0)
- [ASP.NET Core Razor components](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/?view=aspnetcore-10.0)
- [Blazor data binding](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/data-binding?view=aspnetcore-10.0)
- [Blazor event handling](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/event-handling?view=aspnetcore-10.0)
- [Attribute splatting and arbitrary parameters](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/splat-attributes-and-arbitrary-parameters?view=aspnetcore-10.0)
- [Retain element, component, and model relationships (`@key`)](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/element-component-model-relationships?view=aspnetcore-10.0)
- [Layout in ASP.NET Core (imports files)](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/layout?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
