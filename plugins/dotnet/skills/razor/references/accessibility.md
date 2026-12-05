# Accessibility for Razor and Blazor

WCAG 2.2 Level AA essentials applied to `.cshtml` and `.razor`: semantic markup, labels, validation messages, live
regions, focus, keyboard, dialogs, landmarks and testing.
Applies to: ASP.NET Core 8–10; WCAG 2.2 Level AA

## Contents

- [Principles and WCAG 2.2 map](#principles-and-wcag-22-map)
- [Semantic HTML first](#semantic-html-first)
- [Labels and inputs](#labels-and-inputs)
- [Validation messages](#validation-messages)
- [Live regions for async updates](#live-regions-for-async-updates)
- [Focus management](#focus-management)
- [Keyboard handling](#keyboard-handling)
- [Modal dialogs](#modal-dialogs)
- [Page title, language, landmarks, skip link](#page-title-language-landmarks-skip-link)
- [Images, tables, links](#images-tables-links)
- [Color, contrast and CSS isolation](#color-contrast-and-css-isolation)
- [Razor Pages and MVC specifics](#razor-pages-and-mvc-specifics)
- [Testing tools](#testing-tools)
- [Pitfalls](#pitfalls)
- [Sources](#sources)

## Principles and WCAG 2.2 map

1. Use the native element (`button`, `a`, `label`, `table`, `dialog`) before ARIA. ARIA only adds meaning; it adds no
   behavior and no keyboard support.
2. Every interactive control has an accessible name, a role, a state and is reachable and operable by keyboard.
3. Server-rendered HTML is the baseline: static SSR and Razor Pages work with assistive technology without JavaScript.
4. Dynamic changes (async results, errors, route changes) must be announced or must move focus.

| WCAG 2.2 criterion (level) | Razor / Blazor action |
|---|---|
| 1.1.1 Non-text content (A) | `alt` on every `<img>`; empty `alt=""` for decoration |
| 1.3.1 Info and relationships (A) | headings, lists, `<th scope>`, `<label for>`, landmarks |
| 1.4.1 Use of color (A) | status, validity and selection carry a second cue besides color (a text label preferred, or an icon or pattern) |
| 1.4.3 Contrast minimum (AA) | 4.5:1 text, 3:1 large text; check themes and CSS isolation files; a muted (3:1) gray is for large text and icons, never body copy |
| 1.4.10 Reflow (AA) | no horizontal scroll at 320 CSS px; avoid fixed widths |
| 1.4.11 Non-text contrast (AA) | 3:1 for input borders, focus rings, icons that carry meaning |
| 1.4.13 Content on hover or focus (AA) | a tooltip or preview can be dismissed without moving pointer or focus (Escape is the usual way), stays while the pointer is over it, and stays until hover or focus leaves, it is dismissed or it is no longer valid |
| 2.1.1 / 2.1.2 Keyboard, no trap (A) | native controls; `<dialog>` for modals; no click-only `div` |
| 2.4.1 Bypass blocks (A) | skip link before navigation |
| 2.4.2 Page titled (A) | `PageTitle` per Blazor page; `ViewData["Title"]` per Razor page |
| 2.4.3 Focus order (A) | DOM order equals visual order; avoid positive `tabindex` |
| 2.4.7 Focus visible (AA) | never `outline: none` without a replacement |
| 2.4.11 Focus not obscured, minimum (AA, new in 2.2) | sticky headers and cookie banners must not cover the focused control; use `scroll-padding-top` |
| 2.5.7 Dragging movements (AA, new in 2.2) | offer a non-drag alternative (buttons) for drag-and-drop lists |
| 2.5.8 Target size, minimum (AA, new in 2.2) | interactive targets at least 24 by 24 CSS px |
| 3.1.1 Language of page (A) | `<html lang>`; see [localization.md](localization.md) |
| 3.2.6 Consistent help (A, new in 2.2) | help link in the same place in every layout |
| 3.3.1 / 3.3.2 / 3.3.3 Errors and labels (A, AA) | text errors tied to fields, labels, suggestions |
| 3.3.7 Redundant entry (A, new in 2.2) | do not ask again for data already given in the same flow; keep form state |
| 3.3.8 Accessible authentication, minimum (AA, new in 2.2) | allow paste and password managers; `autocomplete="current-password"`; no cognitive tests |
| 4.1.2 Name, role, value (A) | custom widgets expose them; prefer native |
| 4.1.3 Status messages (AA) | `role="status"` / `role="alert"` regions |

- 4.1.1 Parsing was removed in WCAG 2.2.
- WCAG conformance is a page-and-flow property: automated tools find roughly the mechanical subset; always add a
  keyboard-only pass and a screen reader pass.

## Semantic HTML first

| Need | Use | Not |
|---|---|---|
| Action | `<button type="button" @onclick="...">` | `<div @onclick>` |
| Navigation | `<a href>` or `NavLink` | `<span @onclick="Navigate">` |
| Page structure | `<header>`, `<nav aria-label>`, `<main>`, `<footer>`, `<h1>`..`<h6>` in order | stacks of `<div class="header">` |
| Group of fields | `<fieldset><legend>` | bold `<div>` |
| Tabular data | `<table>`, `<caption>`, `<th scope="col">` | CSS grid of `div`s |
| Toggle | `<button aria-pressed>` or a checkbox | clickable icon |

- One `<h1>` per page (the Learn `FocusOnNavigate` sample selects `h1`); do not skip heading levels for styling.
- A `button` inside a `form` defaults to `type="submit"`; set `type="button"` for non-submit actions.
- `NavLink` adds the `active` CSS class to the matching link (`NavLinkMatch.All` for the home link). The Learn pages do
  not document an automatic `aria-current`; check the rendered markup and add `aria-current="page"` yourself when the
  current link must be announced.

```razor
<nav aria-label="Main">
    <ul>
        <li><NavLink href="" Match="NavLinkMatch.All">Home</NavLink></li>
        <li><NavLink href="orders">Orders</NavLink></li>
    </ul>
</nav>
```

## Labels and inputs

Every input needs a programmatic label. Placeholder text is not a label.

```razor
<label for="email">Email address</label>
<InputText id="email" @bind-Value="Model.Email" type="email" autocomplete="email" />
```

| Technique | Notes |
|---|---|
| `<label for="id">` plus `id` on the input | `InputText` and the other input components forward unmatched attributes (`id`, `autocomplete`, `aria-*`) to the element |
| Wrapping `<label>Name <InputText ... /></label>` | works; used by Learn samples; keep the visible text inside the label |
| `aria-label` / `aria-labelledby` | only when no visible text exists (icon buttons, search fields) |
| `<InputRadioGroup>` + `<fieldset><legend>` | radio and checkbox groups need a group name |
| `autocomplete` tokens | satisfies WCAG 1.3.5 (identify input purpose, AA) and helps password managers (3.3.8) |

- Generate unique ids per component instance when a component is reused (`$"{_prefix}-email"`); duplicate ids break
  `for` and `aria-describedby`.
- `.cshtml`: `<label asp-for="Input.Email">` and `<input asp-for="Input.Email">` emit matching `for` / `id` / `name`
  ([tag-helpers.md](pages-and-views/tag-helpers.md)).
- Mark required fields in text ("(required)") or with `required` / `aria-required="true"`; color alone is not enough.
- Group related inputs with `fieldset` and `legend`; use `<InputSelect>` with a label, never a bare `<select>`.

## Validation messages

Input components (`InputBase`) set `aria-invalid="true"` themselves while the field has validation messages (source of
the `release/10.0` branch); a value you supply wins. They do **not** link the message to the field: do that yourself.

```razor
<EditForm Model="Model" FormName="contact" OnValidSubmit="SaveAsync">
    <DataAnnotationsValidator />

    <div role="alert" aria-atomic="true">
        <ValidationSummary />
    </div>

    <label for="email">Email address</label>
    <InputText id="email" @bind-Value="Model.Email" aria-describedby="email-error" />
    <ValidationMessage id="email-error" For="() => Model.Email" />

    <button type="submit">Save</button>
</EditForm>
```

- `ValidationMessage` and `ValidationSummary` accept arbitrary HTML attributes (`id`, `class`, `role`). A custom `class`
  replaces the default `validation-message` class; re-add it if styles depend on it.
- `ValidationSummary` is not announced in interactive forms by default. Wrap it in `<div role="alert" aria-atomic="true">`
  that stays rendered when there are no errors (so the live region exists before its content changes). Never put
  `role="alert"` on the summary itself: it replaces the list semantics of its `ul`.
- Messages must say what is wrong and how to fix it in text (WCAG 3.3.1, 3.3.3); do not rely on red borders.
- `ValidationMessage` renders nothing when valid, so a dangling `aria-describedby` reference is harmless.
- Interactive forms: after an invalid submit move focus to the summary (see [Focus management](#focus-management)).
  Static SSR forms re-render the whole page on post: put a summary near the top and give it `tabindex="-1"`
  plus `autofocus`, or use `FocusOnNavigate` on a heading.
- Localize messages ([localization.md](localization.md)); the `lang` of an error must match the page.
- Details on the forms API: [components/forms-binding-validation.md](components/forms-binding-validation.md).

## Live regions for async updates

| Situation | Markup |
|---|---|
| Loading / result count / saved confirmation | `<div role="status" aria-live="polite" aria-atomic="true">` |
| Errors that block the task | `<div role="alert">` |
| Busy region | `aria-busy="true"` on the container while loading, plus a visible text or spinner label |

```razor
<div role="status" aria-live="polite" aria-atomic="true" class="visually-hidden">@_status</div>

@code {
    private string _status = string.Empty;

    private async Task SearchAsync()
    {
        _status = "Searching";
        List<Order> orders = await _orders.SearchAsync(_term, _cts.Token);
        _status = $"{orders.Count} orders found";
    }
}
```

- Render the live region once, empty, and change its text afterward; a region inserted together with its text is often
  not announced.
- Announce outcomes, not progress: debounce and never announce every keystroke or every render.
- Static SSR and streaming rendering: a `role="status"` element in the initial HTML is announced only if its content
  changes after load; use focus movement for page-level results.
- A `visually-hidden` utility class (clip, 1px, no `display:none`) hides text visually but keeps it in the accessibility
  tree; `display:none` and `hidden` remove it.
- Performance: each announcement is a DOM mutation; keep regions small and update at most once per user action.

## Focus management

| Moment | Technique |
|---|---|
| Route change (Blazor) | `<FocusOnNavigate RouteData="routeData" Selector="h1" />` inside `Router.Found` in `Routes.razor` |
| Route change (Razor Pages, MVC) | full page load resets focus; keep the skip link and a single `<h1>` |
| Invalid interactive submit | `ElementReference.FocusAsync()` on the summary wrapper |
| Dialog open / close | `<dialog>.showModal()` moves focus in and restores it on close |
| Popover, menu or command palette closes | return focus to the control that opened it (store an `ElementReference` and call `FocusAsync`); `<dialog>` does this for you, custom overlays do not |
| Content removed under focus | move focus to a logical neighbor (the heading or the next control) |

```razor
<Router AppAssembly="typeof(Program).Assembly" NotFoundPage="typeof(Pages.NotFound)">
    <Found Context="routeData">
        <RouteView RouteData="routeData" DefaultLayout="typeof(Layout.MainLayout)" />
        <FocusOnNavigate RouteData="routeData" Selector="h1" />
    </Found>
</Router>
```

```razor
<EditForm Model="Model" OnValidSubmit="SaveAsync" OnInvalidSubmit="FocusSummaryAsync">
    <DataAnnotationsValidator />
    <div @ref="_summary" tabindex="-1" role="alert" aria-atomic="true">
        <ValidationSummary />
    </div>
    ...
</EditForm>

@code {
    private ElementReference _summary;

    private async Task FocusSummaryAsync(EditContext editContext)
    {
        await _summary.FocusAsync();
    }
}
```

- `FocusOnNavigate` focuses the first element matching the CSS selector after the router navigates (the Learn sample
  targets `h1`); keep exactly one match. It is rendered by the router; verify with Playwright (`ToBeFocusedAsync`) that
  focus moves in your hosting mode (static SSR with enhanced navigation vs interactive routing).
- `tabindex="-1"` makes an element focusable by script without adding it to the tab order; never use `tabindex` above 0.
- `FocusAsync` is JS interop: it needs the element rendered and an interactive circuit or runtime, and it throws during
  static SSR and prerendering.
- Calling focus from `OnAfterRenderAsync(firstRender)` is the right place after load; never during prerender.
- Details: [components/routing-navigation.md](components/routing-navigation.md),
  [components/layouts-styling-assets.md](components/layouts-styling-assets.md).

## Keyboard handling

- `button` and `a` already handle Enter and Space (buttons) and Enter (links); `@onclick` on them is keyboard accessible.
- A click handler on a non-interactive element (`div`, `span`, `tr`, `li`) is mouse-only. Prefer a real `button` or link
  inside the element. If a custom widget is unavoidable it needs `role`, `tabindex="0"`, an accessible name, key handling
  and state attributes.
- `@onkeydown` receives `KeyboardEventArgs` (`Key`, `Code`, `CtrlKey`, `ShiftKey`). Handle `Enter` and `" "` (Space)
  for custom buttons; handle `Escape` for dismissable popups.
- Hover previews: close on `Escape` and stay open while the pointer is over the preview itself (WCAG 1.4.13). Open them
  on `@onfocusin` as well as `@onmouseenter`: a preview that only appears on hover is unreachable by keyboard (2.1.1).
- Custom interactive shapes (graph nodes, map pins, chart points) must be keyboard-operable, each with a name that states
  what it is and its state; native `<button>`s positioned over the drawing are the simplest way. Hide the drawing
  (`aria-hidden="true"`) only when the buttons or a text alternative convey everything it shows, connections included.
- `@onkeydown:preventDefault` is evaluated before the handler runs and applies to every key, including Tab; it cannot be
  made conditional on the key from inside a Blazor handler. Do not use it on focusable containers.
- Keyboard events on Interactive Server cross the network for each key; do not bind `@onkeydown` or `@oninput` on
  high-frequency paths without debouncing ([components/performance.md](components/performance.md)).
- Shortcuts: provide a way to turn off or remap single-character shortcuts (WCAG 2.1.4) and never override browser or
  screen reader keys.
- Roving focus for composite widgets (tabs, menus, toolbars): one `tabindex="0"`, others `-1`, arrow keys move; prefer the
  native `<details>` / `<summary>` and the HTML `popover` attribute where they fit.

```razor
<div role="toolbar" aria-label="Formatting" @onkeydown="OnToolbarKeyDown">
    @foreach (string tool in _tools)
    {
        <button type="button" tabindex="@(tool == _active ? 0 : -1)" @key="tool" @onclick="() => Select(tool)">
            @tool
        </button>
    }
</div>
```

## Modal dialogs

Use the native `<dialog>` element with `showModal()` (JS interop; there is no Razor attribute for it).

| Behavior | Native `showModal()` | Hand-rolled `role="dialog"` |
|---|---|---|
| Focus moves into the dialog | yes (first focusable, or the element with `autofocus`) | you code it |
| Rest of the page inert / focus trapped | yes (top layer, background inert) | `aria-modal="true"` is a hint only; trap focus yourself |
| Escape closes | yes: `cancel` then `close` events | you code it |
| Focus returns to the opener on close | yes | you code it |

- Blazor has `@onclose` and `@oncancel` event handlers for `<dialog>`; react to `close` to keep component state in sync
  however the dialog closed (button, Escape, form `method="dialog"`).
- Name the dialog with `aria-labelledby` (its heading) and describe it with `aria-describedby`; use
  `role="alertdialog"` for confirmations that need an immediate answer.
- Put `autofocus` on the least destructive button of a confirmation.
- Interop must run after render (`OnAfterRenderAsync` or an event handler), through a collocated JS module, and the module
  reference must be disposed (`IAsyncDisposable`; catch `JSDisconnectedException`). See
  [components/js-interop.md](components/js-interop.md).
- Complete example: [ConfirmDialog.razor.template](../assets/templates/ConfirmDialog.razor.template).

## Page title, language, landmarks, skip link

| Item | Blazor | Razor Pages / MVC |
|---|---|---|
| Title | `<PageTitle>Orders</PageTitle>` in each page (needs `<HeadOutlet />` in `App.razor`) | `ViewData["Title"] = "Orders";` and `<title>@ViewData["Title"] - App</title>` in `_Layout` |
| Language | `<html lang="en">` in `App.razor`; switch per culture ([localization.md](localization.md)) | `<html lang="@CultureInfo.CurrentUICulture.TwoLetterISOLanguageName">` |
| Landmarks | `<header>`, `<nav aria-label>`, `<main id="main-content" tabindex="-1">`, `<footer>` in the layout | same, in `_Layout.cshtml` |
| Skip link | first focusable element in the layout | same |

- Titles should start with the page-specific text; when several `PageTitle` components render on one page only the last
  rendered one is displayed. In a Blazor Web App `App.razor` can hold a default title.
- A skip link must be reachable first, become visible on focus and target the `<main>` element.
- With `<base href="/">` (Blazor templates) a bare `href="#main-content"` resolves against the base URL and navigates to
  `/#main-content` from any other page. Build the link from the current URL, as the layout template does
  ([MainLayout.razor.template](../assets/templates/MainLayout.razor.template)), and verify in a browser that Tab moves
  into `<main>` afterward.

```css
.skip-link { position: absolute; inset-inline-start: 0.5rem; inset-block-start: -4rem; }
.skip-link:focus { inset-block-start: 0.5rem; }
```

## Images, tables, links

- `alt` text describes purpose, not appearance; decorative images use `alt=""`; SVG icons used as controls need a name
  on the control (`aria-label`) and `aria-hidden="true"` on the SVG.
- Data tables: `<caption>`, `<th scope="col">` and `<th scope="row">`; do not use tables for layout. `QuickGrid` renders
  a real `<table>`; give it an accessible name with a heading or `aria-label` via `AdditionalAttributes` and verify the
  sort buttons are reachable ([OrderList.razor.template](../assets/templates/OrderList.razor.template)).
- Virtualized lists (`Virtualize`, `QuickGrid Virtualize="true"`) keep only visible rows in the DOM; for assistive
  technology prefer paging for tabular data, and announce position (`aria-rowcount`, `aria-rowindex`) when virtualizing.
- Link text must make sense out of context ("View order 42", not "Click here"); links that open a new tab say so and use
  `rel="noopener"`.
- Icon-only buttons need `aria-label`; do not repeat the name in `title`.

## Color, contrast and CSS isolation

- Verify contrast on the final computed colors, including `invalid`, `disabled`, hover, focus and dark-theme states.
  Disabled controls are exempt; their text must still be legible where it conveys information.
- Never use color alone for state: pair a status color (the red `invalid` border, a green "succeeded" chip) with a
  second cue, preferably a text label (an icon or pattern also works). Light, saturated yellows and oranges often fall
  below 3:1 on a light surface; darken them, or let the label carry the meaning.
- Check every color role as a pair: the role's contrast text on the role's fill, and on its hover and pressed shades. Do
  not assume white or black text works; a mid-green fill often needs dark text even in a light theme.
- Outlined and text variants draw the label in the status color itself, against the page surface. If that color is
  below 4.5:1 on the page, do not use it for text: use it as a fill with measured contrast text, or use a neutral outline.
- CSS isolation (`Component.razor.css`) scopes selectors with a generated attribute: a focus style declared in one
  isolated file does not reach child components. Put global focus, `visually-hidden` and skip-link rules in `wwwroot/app.css`
  or use `::deep` deliberately ([components/layouts-styling-assets.md](components/layouts-styling-assets.md)).
- Honor user preferences: `@media (prefers-reduced-motion: reduce)`, `prefers-color-scheme`, `forced-colors: active`
  (do not rely on background images for meaning), and zoom to 200% without loss.
- Target size: at least 24 by 24 CSS px, or spacing equal to it, for pointer targets (WCAG 2.5.8).

## Razor Pages and MVC specifics

- Form tag helpers output `for`/`id`/`name` consistently; `asp-validation-for` renders a span that the unobtrusive client
  script fills; add an `id` and reference it with `aria-describedby`, and give `asp-validation-summary` a
  `role="alert"` container.
- After a failed server post the page re-renders: set `autofocus` on the summary container or on the first invalid
  field so keyboard users land on the problem.
- `_Layout.cshtml` owns the skip link, landmarks and `<html lang>`; sections (`@RenderSection`) must not duplicate `<h1>`.
- View components and partials return fragments: give repeated widgets unique ids with the model key.
- Details: [pages-and-views/layouts-partials-view-components.md](pages-and-views/layouts-partials-view-components.md),
  [pages-and-views/model-binding-forms-validation.md](pages-and-views/model-binding-forms-validation.md).

## Testing tools

| Tool | Use |
|---|---|
| Browser dev tools accessibility pane, Lighthouse | quick tree and rule scan |
| axe DevTools / axe-core | rule-based checks; also scriptable in tests |
| Accessibility Insights for Web | FastPass plus guided manual assessment |
| Screen readers: NVDA, JAWS (Windows), VoiceOver (macOS, iOS), TalkBack (Android) | the real check for names, live regions, focus |
| Keyboard-only pass | Tab, Shift+Tab, Enter, Space, Escape, arrows through every flow; check visible focus and no trap |
| Zoom and reflow | 200% zoom and 320 px viewport |
| Playwright | role locators (`GetByRole`, `GetByLabel`) fail when names are missing; `ToHaveAccessibleNameAsync`, `ToBeFocusedAsync`; ARIA snapshots |
| `Deque.AxeCore.Playwright` | `await Page.RunAxe()` in end-to-end tests |

- Role and label locators double as accessibility assertions: a test that cannot find `GetByRole(AriaRole.Button,
  new() { Name = "Save" })` has found a bug.
- Automated rules cover a minority of WCAG success criteria; they do not judge alt-text quality, reading order, or
  whether a live region is actually announced.
- Setup and code: [testing-recipes.md](testing-recipes.md); test levels:
  [components/testing.md](components/testing.md), [pages-and-views/testing.md](pages-and-views/testing.md).

## Pitfalls

| Pitfall | Fix |
|---|---|
| `<div @onclick>` as a button | `<button type="button">` |
| Status shown by color alone, or white text assumed readable on every fill | icon plus label; measure each role's contrast text on its fill and hover shade |
| Preview that opens on hover only | also open on focus, close on Escape |
| Placeholder as the only label | real `<label>` |
| `ValidationMessage` not linked to the input | `aria-describedby` plus `id` on the message |
| `role="alert"` on `ValidationSummary` | wrap it in a `div` with the role |
| Live region created together with its text | render empty first |
| `outline: none` | visible `:focus-visible` style at 3:1 |
| Duplicate ids from repeated components | per-instance id prefix |
| Skip link `href="#main"` under `<base href="/">` | current-URL based href, verify |
| Focus calls during prerender | `OnAfterRenderAsync` or an event handler |
| Isolated CSS expected to style children | `::deep` or global stylesheet |
| `@onkeydown:preventDefault` on containers | handle keys on native controls |
| Hiding text with `display:none` for screen readers | `visually-hidden` utility class |

## Sources

- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/routing?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/forms/validation?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/control-head-content?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/components/event-handling?view=aspnetcore-10.0
- https://learn.microsoft.com/en-us/aspnet/core/blazor/fundamentals/navigation?view=aspnetcore-10.0
- https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/
- https://www.w3.org/TR/WCAG22/
- https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html
- https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
- https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html
- https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html
- https://www.w3.org/WAI/WCAG22/Understanding/focus-order.html
- https://www.w3.org/WAI/ARIA/apg/
- https://playwright.dev/dotnet/docs/api/class-locatorassertions
- https://www.nuget.org/packages/Deque.AxeCore.Playwright

Verified against ASP.NET Core 10.0 documentation (.NET SDK 10.0.100) on 2026-12-02.
