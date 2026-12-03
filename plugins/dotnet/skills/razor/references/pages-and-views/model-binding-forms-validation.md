# Model binding, forms, validation and uploads in Razor Pages

`[BindProperty]`, handler parameters, form tag helpers, antiforgery, DataAnnotations and `ModelState`, client-side
validation, file uploads, post-redirect-get with `TempData`.

Applies to: ASP.NET Core 2.0 - 10 (Razor Pages; MVC views use the same binding and validation)

## Contents

- [Model binding](#model-binding)
- [Form tag helpers](#form-tag-helpers)
- [Antiforgery](#antiforgery)
- [Validation](#validation)
- [Client-side validation](#client-side-validation)
- [File uploads](#file-uploads)
- [Performance](#performance)
- [Redirect after post and TempData](#redirect-after-post-and-tempdata)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Model binding

Binding fills properties and handler parameters from form values, route values and the query string.

```csharp
public class CreateModel : PageModel
{
    [BindProperty]
    public InputModel Input { get; set; } = new();

    [BindProperty(SupportsGet = true)]
    public string? ReturnUrl { get; set; }

    public void OnGet(int? templateId)
    {
        // templateId binds from route or query
    }

    public async Task<IActionResult> OnPostAsync(CancellationToken cancellationToken)
    {
        if (!ModelState.IsValid)
        {
            return Page();
        }

        await SaveAsync(Input, cancellationToken);

        return RedirectToPage("./Index");
    }

    public class InputModel
    {
        [Required, StringLength(60, MinimumLength = 3)]
        public string Title { get; set; } = string.Empty;

        [DataType(DataType.Date)]
        public DateTime? Due { get; set; }
    }
}
```

| Mechanism | Use |
|---|---|
| `[BindProperty]` on a property | Binds on non-GET verbs (POST, PUT, ...) |
| `[BindProperty(SupportsGet = true)]` | Also binds on GET (query strings, route values); opt in only after validating the input |
| `[BindProperties]` on the model class | Applies `[BindProperty]` to every public property |
| Handler parameters (`OnPost(int id)`) | Bind from route, query and form; preferred for a few scalars |
| `[FromQuery]`, `[FromRoute]`, `[FromForm]` | Force the source |
| `TryUpdateModelAsync(model, prefix, p => p.Title)` | Bind an explicit allow-list onto an existing entity |

Rules:

- **Overposting.** Do not bind the persistence entity directly if it has properties a client must not set (`IsAdmin`,
  `Id`, `CreatedBy`). Bind a dedicated input type (`InputModel`) and map it, or use `TryUpdateModelAsync` with an allow-list.
- Initialize a bound property (`new()`, `string.Empty`) to avoid null dereferences in the view on the first GET.
- Non-nullable reference types are implicitly required by validation. Make the type nullable when the field is optional.
- Binding failures (for example text in an `int` field) add `ModelState` errors; they do not throw.

## Form tag helpers

Tag helpers generate names, ids, values, `data-val-*` attributes and the antiforgery token. See
[tag-helpers.md](tag-helpers.md) for the full catalog.

```razor
@page
@model CreateModel

<form method="post">
    <div asp-validation-summary="ModelOnly" class="text-danger"></div>

    <div class="mb-3">
        <label asp-for="Input.Title" class="form-label"></label>
        <input asp-for="Input.Title" class="form-control" />
        <span asp-validation-for="Input.Title" class="text-danger"></span>
    </div>

    <div class="mb-3">
        <label asp-for="Input.Due" class="form-label"></label>
        <input asp-for="Input.Due" class="form-control" />
        <span asp-validation-for="Input.Due" class="text-danger"></span>
    </div>

    <select asp-for="Input.Category" asp-items="Model.Categories"></select>
    <textarea asp-for="Input.Notes"></textarea>

    <button type="submit">Create</button>
    <button type="submit" asp-page-handler="Draft">Save draft</button>
</form>

@section Scripts {
    <partial name="_ValidationScriptsPartial" />
}
```

- `asp-for` takes a model expression, not a string: `asp-for="Input.Title"`. The generated name is `Input.Title` and the id
  `Input_Title`.
- A `<form method="post">` with no `action` attribute receives the antiforgery token automatically; `asp-antiforgery="false"`
  opts out.
- `asp-validation-summary` values: `All`, `ModelOnly`, `None`. `ModelOnly` lists errors added with an empty key.
- C# is not allowed in the tag declaration: write `disabled="@(!canEdit)"`, not `@(cond ? "disabled" : "")` inside the tag.

## Antiforgery

- **Razor Pages are protected by default.** Validation runs through built-in filters on unsafe methods; no middleware is
  needed for Pages or MVC.
- The `FormTagHelper` emits `<input name="__RequestVerificationToken" type="hidden" ...>` (plus a cookie) into post forms.
- MVC controllers need `[ValidateAntiForgeryToken]` on each POST action (it requires a token for every method it covers) or
  `[AutoValidateAntiforgeryToken]` globally (a token is required for every method except GET, HEAD, OPTIONS and TRACE).
  `AddControllers` does not enable antiforgery; `AddControllersWithViews` does.
- `[IgnoreAntiforgeryToken]` removes the requirement and overrides `[ValidateAntiForgeryToken]` and
  `[AutoValidateAntiforgeryToken]` set at a higher level. Use it only for endpoints that do not rely on cookie
  authentication (for example token-authenticated webhooks).
- A form that sets its own `action`, or is not processed by the form tag helper, needs `asp-antiforgery="true"` or
  `@Html.AntiForgeryToken()` inside the form.
- For `fetch` and AJAX, send the request token in a header and configure the header name:

```csharp
builder.Services.AddAntiforgery(options => options.HeaderName = "X-CSRF-TOKEN");
```

```razor
@inject Microsoft.AspNetCore.Antiforgery.IAntiforgery Antiforgery

<script>
    const token = "@Antiforgery.GetAndStoreTokens(Context).RequestToken";
</script>
```

- Putting `[IgnoreAntiforgeryToken]` on a `PageModel` to silence AJAX 400 errors turns the protection off for the whole page.
  Send the token in a header instead.
- A failed check returns 400 before the handler runs; the usual causes are a missing token, an expired antiforgery cookie, or
  a form posted through a proxy that strips cookies.

## Validation

Validation attributes on the bound type are evaluated during binding; `ModelState` holds the result.

| Attribute | Purpose |
|---|---|
| `[Required]`, `[StringLength(max, MinimumLength = n)]`, `[MinLength]`, `[MaxLength]` | Presence and length |
| `[Range(min, max)]` | Numeric or date range |
| `[EmailAddress]`, `[Phone]`, `[Url]`, `[CreditCard]` | Format checks |
| `[RegularExpression("...")]` | Pattern |
| `[Compare(nameof(Password))]` | Match another property |
| `[DataType(...)]`, `[Display(Name = "...")]`, `[DisplayFormat(...)]` | Presentation and metadata |
| `IValidatableObject.Validate` | Cross-property checks |
| Custom `ValidationAttribute` subclass | Reusable rule |

```csharp
public async Task<IActionResult> OnPostAsync(CancellationToken cancellationToken)
{
    if (Input.Due < DateTime.Today)
    {
        ModelState.AddModelError("Input.Due", "Due date cannot be in the past.");
    }

    if (await _service.ExistsAsync(Input.Title, cancellationToken))
    {
        ModelState.AddModelError(string.Empty, "A task with this title already exists.");
    }

    if (!ModelState.IsValid)
    {
        return Page();
    }

    await _service.CreateAsync(Input, cancellationToken);

    return RedirectToPage("./Index");
}
```

- `ModelState.IsValid` is the only gate that matters. Always re-check on the server; client validation is a convenience.
- `AddModelError(string.Empty, msg)` creates a model-level error (shown by `asp-validation-summary="ModelOnly"`).
- `TryValidateModel(model)` re-runs validation after you change properties in code; clear stale entries first with
  `ModelState.Clear()` when you need a fresh result.
- Validation messages come from the attribute `ErrorMessage` or the localization resources.
- Server-side-only checks (uniqueness, existence) go in the handler, not in attributes.

## Client-side validation

The input tag helper writes `data-val-*` attributes; jQuery Validation plus jQuery Unobtrusive Validation turn them into
browser behavior. The project templates ship `_ValidationScriptsPartial.cshtml`.

```razor
@section Scripts {
    <partial name="_ValidationScriptsPartial" />
}
```

- Add the partial only on pages with forms; sections render only in the layout that declares `RenderSection`.
- Disable client validation for a form with `novalidate` on the `<form>`; the server still validates.
- A custom `ValidationAttribute` is validated on the server only unless it also implements `IClientModelValidator` and has
  a matching adapter script.
- Dynamically inserted form content needs `$.validator.unobtrusive.parse(form)` after insertion.

## File uploads

```razor
<form method="post" enctype="multipart/form-data">
    <input asp-for="Upload" type="file" accept=".pdf,.png" />
    <span asp-validation-for="Upload" class="text-danger"></span>
    <button type="submit">Upload</button>
</form>
```

```csharp
[RequestSizeLimit(6 * 1024 * 1024)]
public class UploadModel : PageModel
{
    private const long MaxBytes = 5 * 1024 * 1024;
    private static readonly HashSet<string> AllowedExtensions = new(StringComparer.OrdinalIgnoreCase) { ".pdf", ".png" };
    private readonly IWebHostEnvironment _environment;

    public UploadModel(IWebHostEnvironment environment)
    {
        _environment = environment;
    }

    [BindProperty]
    public IFormFile? Upload { get; set; }

    public async Task<IActionResult> OnPostAsync(CancellationToken cancellationToken)
    {
        if (Upload is null || Upload.Length == 0 || Upload.Length > MaxBytes)
        {
            ModelState.AddModelError(nameof(Upload), "Choose a file up to 5 MB.");

            return Page();
        }

        string extension = Path.GetExtension(Upload.FileName);

        if (!AllowedExtensions.Contains(extension))
        {
            ModelState.AddModelError(nameof(Upload), "File type is not allowed.");

            return Page();
        }

        string storedName = $"{Guid.NewGuid():N}{extension.ToLowerInvariant()}";
        string path = Path.Combine(_environment.ContentRootPath, "uploads", storedName);

        Directory.CreateDirectory(Path.GetDirectoryName(path)!);

        await using FileStream stream = new(path, FileMode.CreateNew);
        await Upload.CopyToAsync(stream, cancellationToken);

        return RedirectToPage("./Index");
    }
}
```

| Setting | Default | Scope |
|---|---|---|
| Kestrel `Limits.MaxRequestBodySize` / `IISServerOptions.MaxRequestBodySize` | 30,000,000 bytes (about 28.6 MB) | Server |
| `FormOptions.MultipartBodyLengthLimit` | 128 MB | Buffered form files |
| `[RequestSizeLimit(n)]` | Overrides the server limit; on a `PageModel` class (filters do not apply to individual handler methods) or an action | Per endpoint |
| `[RequestFormLimits(MultipartBodyLengthLimit = n)]` | Overrides the form limit for one page or action | Per endpoint |
| IIS `maxAllowedContentLength` | Separate IIS check; `[RequestSizeLimit]` cannot bypass it | Host |

Safe-handling rules:

- **Never trust `FileName`.** It is client-controlled; do not use it as a path or storage name. Generate the stored name
  (GUID) and keep the original only as display metadata after `Path.GetFileName`.
- Check an extension **allow-list**, the declared and sniffed content type (file signature), and `Length` before saving.
- Store outside `wwwroot` (or in blob storage) and serve through a controlled endpoint; uploaded files must not be directly
  executable or served as HTML.
- Use `CopyToAsync` with the request's `CancellationToken`; for large files stream with a multipart reader instead of
  buffering.
- Scan untrusted content with antivirus where the risk justifies it.
- Multiple files: bind `IReadOnlyList<IFormFile>` and validate each.

## Performance

- Bound `IFormFile` uploads are buffered: a file over 64 KB (`FormOptions.MemoryBufferThreshold`) goes to a temp file on
  disk, and many concurrent uploads can exhaust memory or disk. Cap sizes with `[RequestSizeLimit]`.
- Streaming with `MultipartReader` lowers memory and disk demand but does not make the upload itself notably faster.
  Benchmark both for your file sizes.

## Redirect after post and TempData

Post-redirect-get avoids duplicate submits on refresh. After success, redirect; after failure, return `Page()`.

```csharp
[TempData]
public string? StatusMessage { get; set; }

public async Task<IActionResult> OnPostAsync(CancellationToken cancellationToken)
{
    if (!ModelState.IsValid)
    {
        return Page();
    }

    await _service.CreateAsync(Input, cancellationToken);
    StatusMessage = "Saved.";

    return RedirectToPage("./Index");
}
```

```razor
@if (Model.StatusMessage is not null)
{
    <div class="alert alert-success" role="alert">@Model.StatusMessage</div>
}
```

- `[TempData]` persists until it is read; `TempData.Keep()` and `TempData.Peek()` read without deleting.
- Keep TempData values small and simple (strings, numbers); do not store entities or large objects.
- Messages are HTML-encoded on output like any expression.

## Pitfalls

- Binding an entity with sensitive properties (overposting); use an input type or an allow-list.
- Forgetting `enctype="multipart/form-data"` leaves `IFormFile` `null`.
- `[BindProperty(SupportsGet = true)]` on a property that is also posted: the value can come from the URL; validate it.
- Returning `RedirectToPage` after a failed validation: errors vanish. Return `Page()`.
- Adding `[IgnoreAntiforgeryToken]` globally to fix a header problem; send the token in a header.
- Storing uploads under `wwwroot` with the client file name.
- Relying on client validation alone.

## Sources

- [Razor Pages architecture and concepts](https://learn.microsoft.com/en-us/aspnet/core/razor-pages/?view=aspnetcore-10.0)
- [Model validation in ASP.NET Core MVC and Razor Pages](https://learn.microsoft.com/en-us/aspnet/core/mvc/models/validation?view=aspnetcore-10.0)
- [Prevent Cross-Site Request Forgery attacks in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/security/anti-request-forgery?view=aspnetcore-10.0)
- [Upload files in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/models/file-uploads?view=aspnetcore-10.0)
- [Tag Helpers in forms in ASP.NET Core](https://learn.microsoft.com/en-us/aspnet/core/mvc/views/working-with-forms?view=aspnetcore-10.0)
- [What's new in ASP.NET Core 9](https://learn.microsoft.com/en-us/aspnet/core/release-notes/aspnetcore-9.0?view=aspnetcore-9.0)

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
