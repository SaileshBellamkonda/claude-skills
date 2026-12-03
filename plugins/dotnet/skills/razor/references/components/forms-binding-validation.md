# Forms, Data Binding and Validation

`@bind` and its modifiers, event handling, `EditForm`, `EditContext`, input components, validation (including the
.NET 10 validation system) and static SSR forms.
Applies to: .NET 8–10 (Blazor Web App); features tagged with the version that introduced them.

## Contents

- [Data binding](#data-binding)
- [Event handling](#event-handling)
- [EditForm and EditContext](#editform-and-editcontext)
- [Input components](#input-components)
- [Validation](#validation)
- [Custom validation](#custom-validation)
- [.NET 10 validation system](#net-10-validation-system)
- [Static SSR forms](#static-ssr-forms)
- [Performance](#performance)
- [Sources](#sources)

## Data binding

`@bind` is two-way: the value is rendered from the field and an event writes the parsed value back. Directive-attribute
reference: [directives](../syntax/directives-and-directive-attributes.md).

| Syntax | Meaning |
|---|---|
| `@bind="_value"` | binds `value`, updates on `change` (blur or Enter) |
| `@bind="_value" @bind:event="oninput"` | update on every keystroke (`onchange` and `oninput` are the documented events) |
| `@bind="_date" @bind:format="yyyy-MM-dd"` | display format; `DateTime` (nullable too) and `DateTimeOffset`; with `type="date"` only `yyyy-MM-dd` works; no number or currency formats |
| `@bind:culture="culture"` | parsing and formatting culture; `date` and `number` input types always use the invariant culture |
| `@bind:get="_value" @bind:set="OnSetAsync"` | `.NET 7`; true two-way binding where the setter can change the value; `:get` and `:set` go together |
| `@bind="_value" @bind:after="OnChangedAsync"` | `.NET 7`; runs a sync or async method after the value is assigned (not an `EventCallback` parameter; pass a method) |
| `@bind-Value="_value"` | component binding: parameter `Value` plus `EventCallback<T> ValueChanged` |
| `@bind-Value:after`, `@bind-Value:get` / `:set` | same modifiers for component binding |

```razor
<input @bind:get="_search" @bind:set="SetSearchAsync" @bind:event="oninput" />

@code
{
    private string _search = string.Empty;
    private int _hits;

    private async Task SetSearchAsync(string value)
    {
        _search = value;
        _hits = await Catalog.CountAsync(value);
    }
}
```

- **Prefer** `@bind:get` / `@bind:set` or `@bind:after` over a property setter with side effects. Plain
  `value="@x" @oninput=...` is one-way and can desynchronize from the DOM.
- **Avoid** `@bind` and `@onchange` on the same element.
- An unparsable value reverts to the previous value when the event fires; with `oninput` that happens per keystroke (an
  `int` field blocks typing "."). Use `onchange`, a string with `:get`/`:set`, or `InputNumber` / `InputDate` with
  validation.
- `<select multiple>` binds to an array.

Component binding contract (`Value`, `ValueChanged`, and `ValueExpression` so validation messages work):

```razor
@* Rating.razor: <Rating @bind-Value="_stars" /> *@
<button type="button" @onclick="() => ValueChanged.InvokeAsync(Value + 1)">+</button> @Value

@code
{
    [Parameter]
    public int Value { get; set; }

    [Parameter]
    public EventCallback<int> ValueChanged { get; set; }

    [Parameter]
    public Expression<Func<int>>? ValueExpression { get; set; }
}
```

The child never assigns `Value`; it raises `ValueChanged` and the parent updates the field
([fundamentals.md](fundamentals.md)).

## Event handling

```razor
<button @onclick="SaveAsync">Save</button>
<button @onclick="() => Select(item.Id)">Pick</button>
<a href="/x" @onclick="OnLink" @onclick:preventDefault>Link</a>
<div @onclick="OnOuter"><button @onclick="OnInner" @onclick:stopPropagation>Go</button></div>
<input @onkeydown="OnKey" @onkeydown:preventDefault="@_blockKeys" />
```

| Rule | Detail |
|---|---|
| Handler shapes | `void`, `Task`, `ValueTask`; the event-args parameter is optional |
| Event args | `MouseEventArgs`, `KeyboardEventArgs`, `ChangeEventArgs`, `FocusEventArgs`, `PointerEventArgs`, `WheelEventArgs`, `TouchEventArgs`, `DragEventArgs`, `ClipboardEventArgs`, `ProgressEventArgs`, `ErrorEventArgs` |
| Rerender | automatic after the handler (and after an awaited `Task`); no `StateHasChanged` needed; exceptions are logged |
| Never `async void` | untracked exceptions can crash the process or circuit |
| `:preventDefault` / `:stopPropagation` | bare means true; or a bool expression; `stopPropagation` stops propagation only within Blazor, not the DOM |
| Loop closures | copy a `for` variable to a local (`int copy = i;`) or use `foreach` |
| `KeyboardEventArgs.IsComposing` | `.NET 9`; true during IME composition |
| Interactivity | handlers run only in interactive render modes; static SSR never fires them |

`EventCallback<T>` (typed) and `EventCallback` (no value) are the types for component event parameters
(`await OnSelected.InvokeAsync(order)`; safe when nothing is bound). Invoking one runs the delegate on the owner and
rerenders it; plain delegates do not rerender the receiver.

Many lambdas in big loops hurt rendering; debounce patterns: [performance.md](performance.md). Focus an element with
`ElementReference.FocusAsync()`.

## EditForm and EditContext

```razor
<EditForm Model="_order" OnValidSubmit="SubmitAsync" OnInvalidSubmit="OnInvalid" FormName="order">
    <DataAnnotationsValidator />
    <ValidationSummary />

    <label>Name <InputText @bind-Value="_order.Name" /></label>
    <ValidationMessage For="() => _order.Name" />

    <button type="submit">Save</button>
</EditForm>
```

- Parameters: `Model`, `EditContext`, `FormName`, `OnSubmit`, `OnValidSubmit`, `OnInvalidSubmit`, `Enhance`. Unmatched
  attributes land on the rendered `<form>`.
- Pass **either** `Model` **or** `EditContext`, never both. A new `Model` instance builds a fresh `EditContext`
  (no modified fields, no messages). Swapping an assigned `EditContext` is not supported.
- `OnSubmit` runs regardless of validity: call `editContext.Validate()` yourself (synchronous in `.NET 10`). Do not
  combine `OnSubmit` with `OnValidSubmit` / `OnInvalidSubmit`.
- A plain HTML form is also supported (`.NET 8`): `<form method="post" @onsubmit="Submit" @formname="x">` plus
  `<AntiforgeryToken />`.

Use an explicit `EditContext` (`_editContext = new EditContext(_order);`, then `<EditForm EditContext="_editContext">`)
for field-level control; the custom validator below shows the event wiring.

| `EditContext` member | Use |
|---|---|
| `Validate()` | run validators, returns `bool` |
| `IsModified()`, `IsValid(field)` (`.NET 8`), `GetValidationMessages()` | state queries |
| `NotifyFieldChanged(field)`, `NotifyValidationStateChanged()` | tell validators and UI |
| `Field(nameof(Model.Prop))` | build a `FieldIdentifier` |
| `OnFieldChanged`, `OnValidationRequested`, `OnValidationStateChanged` | events; unsubscribe in `Dispose` |
| `SetFieldCssClassProvider(...)`, `FieldCssClass(() => Model.X)` | custom `valid` / `invalid` / `modified` classes |

Child components receive the context via `[CascadingParameter] EditContext? EditContext`.

## Input components

| Component | Notes |
|---|---|
| `InputText`, `InputTextArea` | `string` |
| `InputNumber<TValue>` | numeric `TValue`, nullable supported; `type="range"` supported since `.NET 9` |
| `InputDate<TValue>` | date types, nullable supported |
| `InputSelect<TValue>` | binding to an array adds `multiple` (combine with `[MinLength]`/`[MaxLength]`) |
| `InputCheckbox` | `bool` |
| `InputRadioGroup<TValue>` + `InputRadio<TValue>` | group provides `@bind-Value`; without `Name` radios group by nearest group |
| `InputFile` | `OnChange` with `InputFileChangeEventArgs`; interactive modes only |
| `InputHidden` | `.NET 10`; hidden `string` field, handy with `[SupplyParameterFromForm]` |

- Unparsable `InputDate` / `InputNumber` values become validation errors; `ParsingErrorMessage` customizes the text;
  `DisplayName` (on `InputBase`) names the field in messages.
- These components also work outside an `EditForm` (`.NET 7+`) and accept arbitrary attributes. Inside a form the CSS
  class reflects field state (`valid`, `invalid`, `modified`).
- Static SSR `<select>`: set `selected` / `checked` from the model on each option so the choice survives the server
  rerender.
- Custom input: derive from `InputBase<T>` (override `TryParseValueFromString`; use `CurrentValue`,
  `CurrentValueAsString`, `CssClass`, `AdditionalAttributes`; set `name="@NameAttributeValue"` for static SSR).
  Per-keystroke updates for `InputText` need a derived component binding `CurrentValueAsString` with
  `@bind:event="oninput"` (the docs still show this workaround).

```razor
<InputFile OnChange="OnFilesAsync" multiple />

@code
{
    private async Task OnFilesAsync(InputFileChangeEventArgs e)
    {
        foreach (IBrowserFile file in e.GetMultipleFiles(maximumFileCount: 3))
        {
            await using Stream stream = file.OpenReadStream(maxAllowedSize: 2 * 1024 * 1024);
            await Storage.SaveAsync(Guid.NewGuid().ToString("N"), stream);
        }
    }
}
```

- `OpenReadStream` throws above `maxAllowedSize` (default 500 KB): always pass an explicit limit, do not trust
  `file.Size`, stream to disk or storage instead of buffering, and never use the client file name as a path.
- Each selection replaces the previous one. Large files on Interactive Server cross the circuit; use an API endpoint
  for big uploads.

## Validation

| Piece | Role |
|---|---|
| `DataAnnotationsValidator` | applies `DataAnnotations` attributes (without it the attributes are ignored) on field change and submit |
| `ValidationSummary` | all messages (optional `Model=` filter) |
| `ValidationMessage For="() => _model.Prop"` | messages for one field |
| `ValidationMessageStore` | custom validators add and clear messages |
| `IValidatableObject` | cross-property rules; runs only when property validation passed |

```csharp
public sealed class Order : IValidatableObject
{
    [Required, StringLength(40, MinimumLength = 2)]
    public string? Name { get; set; }

    [Range(1, 100)]
    public int Quantity { get; set; } = 1;

    public IEnumerable<ValidationResult> Validate(ValidationContext validationContext)
    {
        if (Quantity > 10 && string.IsNullOrWhiteSpace(Name))
        {
            yield return new ValidationResult("Bulk orders need a name.", [nameof(Name)]);
        }
    }
}
```

- A `ValidationResult` without a member name shows only in `ValidationSummary`; include `context.MemberName` /
  `nameof(...)` for field messages.
- Field validation runs on change, whole-form validation on submit; static SSR has no live validation between requests.
- **No JavaScript client validation**: the model is validated in C# on the server (static SSR, Interactive Server) or in
  the browser (WebAssembly). Revalidate on the server whatever a WebAssembly client posts to an API. `[Remote]` and
  jQuery validation are not supported.
- Accessibility: wrap in `<div role="alert" aria-atomic="true"><ValidationSummary /></div>`; never set `role` on the
  component itself.
- Before `.NET 10`, `DataAnnotationsValidator` validates top-level properties only.

## Custom validation

Custom attribute: derive from `ValidationAttribute`, override `IsValid(object? value, ValidationContext context)` and return
`new ValidationResult("message", [context.MemberName!])` or `ValidationResult.Success` (services via
`context.GetService<T>()`).

Server-side errors (for example from an API) through a validator component placed inside the `EditForm`:

```razor
@implements IDisposable

@code
{
    private ValidationMessageStore _store = default!;

    [CascadingParameter]
    private EditContext EditContext { get; set; } = default!;

    protected override void OnInitialized()
    {
        _store = new ValidationMessageStore(EditContext);
        EditContext.OnFieldChanged += OnFieldChanged;
    }

    public void ShowErrors(IReadOnlyDictionary<string, string[]> errors)
    {
        _store.Clear();

        foreach ((string field, string[] messages) in errors)
        {
            _store.Add(EditContext.Field(field), messages);
        }

        EditContext.NotifyValidationStateChanged();
    }

    private void OnFieldChanged(object? sender, FieldChangedEventArgs e) => _store.Clear(e.FieldIdentifier);

    public void Dispose() => EditContext.OnFieldChanged -= OnFieldChanged;
}
```

## .NET 10 validation system

`.NET 10`. Adds validation of nested objects and collection items with source-generated metadata (trim and AOT friendly).
Opt in:

1. `builder.Services.AddValidation();` in `Program.cs` (a source generator emits metadata for the assembly that calls it).
2. Declare model types in `.cs` files, **not** in `.razor` files (a generator cannot consume another generator's output).
3. Annotate the root model type with `[ValidatableType]` (reachable types are found automatically).

```csharp
[ValidatableType]
public sealed class OrderForm
{
    public Customer Customer { get; set; } = new();

    public List<OrderLine> Lines { get; set; } = [];
}

public sealed class Customer
{
    [Required(ErrorMessage = "Name is required.")]
    public string? FullName { get; set; }

    [SkipValidation]
    public string? InternalNotes { get; set; }
}
```

Bind as usual: `<ValidationMessage For="() => _form.Customer.FullName" />` inside an `EditForm` with
`<DataAnnotationsValidator />`.

- Without the metadata `DataAnnotationsValidator` silently falls back to top-level properties (no error, no log).
  `AddValidation` is not needed for plain top-level validation.
- Error paths are nested: `Customer.FullName`, `Lines[0].Description`.
- Order per instance: member properties (recursive), the value's items, type-level attributes, then
  `IValidatableObject.Validate`; a failing step skips later ones.
- `[SkipValidation]` excludes a property, parameter or type. Both attributes are marked experimental in `.NET 10`.
- Models in another assembly (class library or `.Client`): each assembly exposes an extension that calls
  `services.AddValidation()` and the host calls it; plain class libraries reference `Microsoft.Extensions.Validation`
  and may need `<NoWarn>` for `ASP0029`.
- `Validate` stays synchronous; async validation attributes and localization pipeline are not in `.NET 10`.

## Static SSR forms

`.NET 8+`. A static page has no handlers: the form posts, the page executes again with posted values bound, then the
submit handler runs.

```razor
@page "/contact"
@inject IContactService Contacts
@inject NavigationManager Navigation

<EditForm Model="Model" FormName="contact" OnValidSubmit="SubmitAsync" Enhance>
    <DataAnnotationsValidator />
    <ValidationSummary />
    <label>Email <InputText @bind-Value="Model!.Email" type="email" /></label>
    <button type="submit">Send</button>
</EditForm>

@code
{
    [SupplyParameterFromForm]
    private ContactModel? Model { get; set; }

    protected override void OnInitialized() => Model ??= new();

    private async Task SubmitAsync()
    {
        await Contacts.SendAsync(Model!);
        Navigation.NavigateTo("/contact/thanks");   // post-redirect-get
    }
}
```

| Piece | Rule |
|---|---|
| `FormName` / `@formname` | required for every static form, unique per page; checked at POST time. Optional (recommended) for interactive forms |
| `[SupplyParameterFromForm]` | binds posted values before `OnInitialized`; may be private; `Name` sets the field prefix, `FormName` picks the handler |
| Several forms on a page | `[SupplyParameterFromForm(FormName = "a")]` plus matching `FormName="a"`; `<FormMappingScope Name="...">` resolves collisions (library forms) |
| Antiforgery | `AddRazorComponents` registers services; `app.UseAntiforgery()` after authentication and authorization. `EditForm` emits the token itself; plain `<form>` needs `<AntiforgeryToken />`. Failure returns 400 |
| `Enhance` / `data-enhance` | post via `fetch`, patch the DOM; not inherited from an ancestor; works only against Blazor endpoints; `Enhance="false"` disables |
| `data-permanent`, `Blazor.addEventListener('enhancedload', ...)` | preserve script-modified DOM and reapply after the update |

- `OnInitialized{Async}` and `OnParametersSet{Async}` run on the GET **and again on every POST**: that is why
  `Model ??= new()` and seeding only when empty (`if (Model!.Id == default) { Load(); }`) matter.
- On POST only updates inside the form handlers stream; updates in `OnInitializedAsync` stream only on GET.
- Binding is not MVC binding: `[BindNever]` / `[BindRequired]` are unsupported. Bind to a dedicated view model (overposting).
  Defaults on `AddRazorComponents(o => ...)`: `MaxFormMappingCollectionSize` 1024, `MaxFormMappingErrorCount` 200,
  `MaxFormMappingKeySize` 2048, `MaxFormMappingRecursionDepth` 64, `FormMappingUseCurrentCulture` true.
- Do not catch `NavigationException` from `NavigateTo`; it implements the redirect. `.NET 10`:
  `<BlazorDisableThrowNavigationException>true</BlazorDisableThrowNavigationException>` stops the throw (template
  default); code after `NavigateTo` then runs, so add `return`.
- Disable the form until handlers exist when the page prerenders: `RendererInfo.IsInteractive`
  ([lifecycle-and-rendering.md](lifecycle-and-rendering.md)).
- Validate and authorize on the server for every post; the posted model is untrusted ([security.md](security.md)).
- `.NET 10` static SSR forms validate server-side only; client-side validation needs a circuit.

## Performance

- Prefer `@bind` on `change` (the default) over `@bind:event="oninput"` unless live feedback is needed: on Interactive
  Server every keystroke is a network round trip. Debounce live search ([performance.md](performance.md)).
- `AddValidation` metadata comes from a build-time source generator rather than reflection, which also helps trimming
  and AOT.
- Stream large uploads to storage or post them to an API endpoint instead of buffering them through the circuit.

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/forms/?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/forms/validation?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/forms/input-components?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/data-binding?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/event-handling?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/file-uploads?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-10.0

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
