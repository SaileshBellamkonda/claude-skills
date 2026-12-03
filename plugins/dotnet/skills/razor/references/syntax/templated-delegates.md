# Templated delegates and render fragments

Razor templates (`@<tag>...</tag>`): delegates that produce markup, in `.cshtml` (`Func<T, object>`, `IHtmlContent`) and
in `.razor` (`RenderFragment`, `RenderFragment<T>`).

Applies to: ASP.NET Core 2.0 - 10 (`.cshtml` templates); .NET Core 3.0 - .NET 10 (`RenderFragment`)

## Contents

- [Two mechanisms, one idea](#two-mechanisms-one-idea)
- [`.cshtml`: Razor templates as delegates](#cshtml-razor-templates-as-delegates)
- [Passing a template to a helper](#passing-a-template-to-a-helper)
- [`.razor`: RenderFragment in markup](#razor-renderfragment-in-markup)
- [`.razor`: RenderFragment authored in C#](#razor-renderfragment-authored-in-c)
- [Templated components (parameters)](#templated-components-parameters)
- [Alternatives: local functions and tag helpers](#alternatives-local-functions-and-tag-helpers)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Two mechanisms, one idea

A Razor template is a UI snippet written as `@<tag>...</tag>` (the tag opens a markup context) assigned to a delegate. The
delegate is invoked later, possibly many times with different arguments.

| | `.cshtml` (Pages, MVC) | `.razor` (components) |
|---|---|---|
| Delegate type | `Func<T, object>` or `Func<T, IHtmlContent>` | `RenderFragment`, `RenderFragment<T>` |
| Implicit argument name | `item` | `context` |
| Output | Encoded as `IHtmlContent` (not double-encoded) | Appended to the render tree |
| Typical use | Reusable repeated markup, helper methods | Child content, templated components |

## .cshtml: Razor templates as delegates

The delegate takes the model for one piece of markup and returns `object` (the rendered content is `IHtmlContent`, so it is
written directly and is not HTML-encoded again). The parameter inside the template is always named `item`.

```csharp
public class Pet
{
    public string Name { get; set; } = string.Empty;
}
```

```razor
@{
    Func<dynamic, object> petTemplate = @<p>You have a pet named <strong>@item.Name</strong>.</p>;

    List<Pet> pets =
    [
        new Pet { Name = "Rin Tin Tin" },
        new Pet { Name = "Mr. Bigglesworth" },
        new Pet { Name = "K-9" }
    ];
}

@foreach (Pet pet in pets)
{
    @petTemplate(pet)
}
```

Rendered:

```html
<p>You have a pet named <strong>Rin Tin Tin</strong>.</p>
<p>You have a pet named <strong>Mr. Bigglesworth</strong>.</p>
<p>You have a pet named <strong>K-9</strong>.</p>
```

- The parameter type of the documented sample is `dynamic`; with `dynamic` there is no compile-time check on `item.Name`.
  A delegate typed with the model, such as `Func<Pet, object>` below, gives the template a typed `item` and compile-time
  checking.
- `@petTemplate(pet)` is an implicit expression whose result is `IHtmlContent`, so it renders as markup.

```razor
@{
    Func<Pet, object> typedTemplate = @<li>@item.Name</li>;
}
<ul>
    @foreach (Pet pet in pets)
    {
        @typedTemplate(pet)
    }
</ul>
```

## Passing a template to a helper

A helper method receives the template as a delegate and decides how often, and with what data, to invoke it. Define it in
`@functions` (or a C# class) and return `IHtmlContent`.

```razor
@using Microsoft.AspNetCore.Html

@functions {
    public static IHtmlContent Repeat(IEnumerable<dynamic> items, int times, Func<dynamic, IHtmlContent> template)
    {
        HtmlContentBuilder html = new();

        foreach (dynamic item in items)
        {
            for (int i = 0; i < times; i++)
            {
                html.AppendHtml(template(item));
            }
        }

        return html;
    }
}

<ul>
    @Repeat(pets, 3, @<li>@item.Name</li>)
</ul>
```

Rendered: each pet name three times, in order. The inline template is the last argument of the call; the implicit
argument is still `item`.

## .razor: RenderFragment in markup

In a component, a render fragment is the same snippet syntax assigned to a `RenderFragment` or
`RenderFragment<T>` field or property inside `@code`. A fragment defined once can be placed in several spots in the markup.

```razor
@RenderTimeTemplate

<p>Again:</p>
@RenderTimeTemplate

@RenderPetTemplate(new Pet { Name = "Nutty Rex" })

@code {
    private RenderFragment RenderTimeTemplate =
        @<p>The time is @DateTime.Now.ToString("HH:mm:ss").</p>;

    private RenderFragment<Pet> RenderPetTemplate =
        (pet) => @<p>Your pet's name is <strong>@pet.Name</strong>.</p>;
}
```

- A `RenderFragment` is invoked by writing it as an expression (`@RenderTimeTemplate`).
- A `RenderFragment<T>` is a function from `T` to a fragment: call it with an argument (`@RenderPetTemplate(pet)`). The
  implicit-parameter name `item` of `.cshtml` templates does not apply; you name the lambda parameter.
- Edge whitespace inside a `RenderFragment` or `RenderFragment<T>` parameter is removed by default; `@preservewhitespace true`
  keeps it.
- A field initializer cannot reference other instance members. For a fragment that reads component state, use a method or a
  property getter that returns the `RenderFragment`.

## .razor: RenderFragment authored in C#

Build the render tree directly with `RenderTreeBuilder` when markup is not practical (dynamic structure, generated code).

```csharp
private RenderFragment CreateParagraph(string text)
{
    return builder =>
    {
        builder.OpenElement(0, "p");
        builder.AddAttribute(1, "class", "note");
        builder.AddContent(2, text);
        builder.CloseElement();
    };
}
```

```razor
@CreateParagraph("Rendered from C#")
```

- Sequence numbers stand for source positions, not execution order: hard-code increasing literals. Never generate them
  with a counter; that discards the branch and loop structure the diff relies on and costs performance. In a loop the
  numbers repeat at run time by design. `OpenRegion` / `CloseRegion` give separate pieces of builder code their own
  numbering.
- Prefer markup over `RenderTreeBuilder`: in `.razor` files the compiler assigns the numbers. Manual builder code is for
  infrastructure components.

## Templated components (parameters)

Components accept fragments as parameters: `ChildContent` for the body, named `RenderFragment<T>` parameters for
per-item templates. The implicit parameter of a `RenderFragment<T>` is `context`; rename it with `Context="..."`.

```razor
@* PetList.razor *@
@typeparam TItem

<ul>
    @foreach (TItem item in Items)
    {
        <li @key="item">@ItemTemplate(item)</li>
    }
</ul>

@code {
    [Parameter, EditorRequired]
    public IReadOnlyList<TItem> Items { get; set; } = [];

    [Parameter, EditorRequired]
    public RenderFragment<TItem> ItemTemplate { get; set; } = default!;
}
```

```razor
<PetList Items="_pets">
    <ItemTemplate Context="pet">
        <strong>@pet.Name</strong>
    </ItemTemplate>
</PetList>
```

- `TItem` is inferred from `Items`; supply it explicitly with `TItem="Pet"` when inference fails.
- A single `RenderFragment` parameter named `ChildContent` receives the element body without a wrapper tag.
- Cascading and generics details: [../components/fundamentals.md](../components/fundamentals.md).

## Alternatives: local functions and tag helpers

| Need | Option |
|---|---|
| Reusable markup inside one `.cshtml` | Local function with markup in an `@{ }` block, or an `@functions` method |
| Reusable markup across views | Partial view or view component |
| Reusable markup in a component | Child component (preferred over a large fragment) |
| Server logic shaping an HTML element | Tag helper (`GetChildContentAsync`) |

```razor
@{
    void RenderName(string name)
    {
        <p>Name: <strong>@name</strong></p>
    }

    RenderName("Mahatma Gandhi");
}
```

## Pitfalls

- A Razor template needs a delegate target type. `var x = @<p>...</p>;` does not compile; declare `Func<...>` or
  `RenderFragment`.
- Do not return `string` from a helper and expect markup: it is encoded. Return `IHtmlContent` (or `HtmlString`).
- Inside the template body write `@item` / `@context.Prop`, not a C# string concatenation; the body is markup, not an
  expression.
- `.cshtml` and `.razor` templates do not cross: you cannot pass a `.cshtml` template as a component parameter. The
  `<component>` tag helper cannot take a `RenderFragment` (`param-ChildContent`); wrap the child content in a `.razor`
  component and render that instead.
- A fragment is evaluated every time it is rendered. Keep expensive work out of the template body, and prefer a child
  component for a large repeated fragment so unchanged items can skip rendering
  ([../components/performance.md](../components/performance.md#avoid-unnecessary-rerenders)).
- A fragment or lambda created in a `for` loop captures the loop variable itself; copy it to a local first when the
  delegate outlives the iteration (`foreach` variables are per iteration).
- `await` is not available in component markup; resolve data in lifecycle methods first.

## Sources

- [Razor syntax reference: templated Razor delegates](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/razor?view=aspnetcore-10.0)
- [ASP.NET Core Razor components: render fragments](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/?view=aspnetcore-10.0)
- [Blazor templated components](https://learn.microsoft.com/en-us/aspnet/core/blazor/components/templated-components?view=aspnetcore-10.0)
- [Blazor advanced scenarios (render tree construction)](https://learn.microsoft.com/en-us/aspnet/core/blazor/advanced-scenarios?view=aspnetcore-10.0)
- [Component Tag Helper](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/tag-helpers/built-in/component-tag-helper?view=aspnetcore-10.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
