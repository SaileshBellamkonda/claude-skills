# Browser mode

Scope: running tests in a real browser (Chromium/Firefox/WebKit) with Playwright, WebdriverIO or preview providers; locators, interactions, `expect.element`, screenshots, traces. Prefer `environment: 'jsdom' | 'happy-dom'` for simple DOM logic; use browser mode for layout, real events, CSS, focus, Web APIs.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Install and config
- Browser + node projects
- Writing tests
- Assertions
- Visual regression and traces
- Mocking in the browser
- CI
- Gotchas

## Install and config

```sh
pnpm add -D vitest @vitest/browser-playwright   # or @vitest/browser-webdriverio, @vitest/browser-preview
pnpm exec playwright install chromium
# or scaffold: vitest init browser
```
```ts
import { defineConfig } from 'vitest/config'
import { playwright } from '@vitest/browser-playwright'

export default defineConfig({
  test: {
    browser: {
      enabled: true,
      provider: playwright(),            // object factory, not a string (since 4.0)
      instances: [{ browser: 'chromium' }, { browser: 'firefox' }],  // at least one
      headless: true,                    // default: process.env.CI
      viewport: { width: 1280, height: 720 },  // default 414x896
    },
  },
})
```
- `@vitest/browser` and reference comments are no longer needed (4.0). Import runtime APIs from `vitest/browser` (not `@vitest/browser/context`).
- `instances[]` entries accept most project options (`setupFiles`, `include`, ...) and `provider` per instance.
- Options: `locators: { testIdAttribute: 'data-testid', exact: true, errorFormat: 'html' | 'aria' | 'all' }`, `screenshotFailures`, `screenshotDirectory`, `testerHtmlPath`, `orchestratorScripts`, `commands`, `connectTimeout`, `trackUnhandledErrors`, `detailsPanelPosition` (4.1), `trace` (Playwright traces), `traceView` (Vitest trace view, since 5.0, experimental), `dependencySourcemaps`.
- `browser.api` and `browser.isolate` are deprecated (5.0): use top-level `api` / `isolate`.
- CLI: `vitest --browser.headless`, `--browser.traceView`, `--project browser`.

## Browser + node projects

```ts
test: {
  projects: [
    { test: { name: 'unit', include: ['src/**/*.test.ts'], environment: 'node' } },
    {
      test: {
        name: 'browser',
        include: ['src/**/*.browser.test.{ts,tsx}'],
        browser: { enabled: true, provider: playwright(), instances: [{ browser: 'chromium' }] },
      },
    },
  ],
}
```

## Writing tests

```tsx
import { expect, test } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { render } from 'vitest-browser-react'   // vue/svelte/lit/preact/angular/qwik variants exist
import { LoginForm } from './LoginForm'

test('submits credentials', async () => {
  const screen = await render(<LoginForm />)
  await screen.getByLabelText(/username/i).fill('alice')
  await screen.getByRole('button', { name: 'Sign in' }).click()
  await expect.element(page.getByText('Welcome, alice')).toBeVisible()
})
```
- `vitest/browser` exports `page`, `userEvent`, `commands`, `server`, `utils`, `locators`, `cdp`.
- Locators (Testing-Library style, lazy, auto-retrying): `getByRole`, `getByText`, `getByLabelText`, `getByPlaceholder`, `getByAltText`, `getByTitle`, `getByTestId`, plus `.nth()`, `.first()`, `.last()`, `.filter()`, `.and()`, `.or()`, `.element()`, `.elements()`, `.query()`, `.all()`.
- Interactions go through the provider (real events): `click`, `dblClick`, `fill`, `clear`, `selectOptions`, `hover`, `upload`, `dragTo`, `userEvent.keyboard('{Enter}')`, `userEvent.tab()`.
- `locators.exact` defaults to `true` since 5.0: `getByText('Item')` no longer matches `Item 1` — pass `{ exact: false }`.
- Multiple matches throw a strict-mode error on interactions (all providers since 4.1); narrow the locator or pass `{ strict: false }`.
- `render` is async in `vitest-browser-vue` / `vitest-browser-svelte` (5.0) — `await` it.
- `page.mark('step', async () => {...})` / `locator.mark()` (4.1) group steps in traces.
- Custom server-side commands: `browser.commands: { readFixture: async (ctx, path) => ... }`, then `commands.readFixture(path)`.

## Assertions

Always `await expect.element(locator)...` — it retries until pass or timeout (defaults from `expect.poll` config). Plain `expect(el)` does not retry.

Matchers: `toBeInTheDocument`, `toBeVisible`, `toBeInViewport`, `toBeDisabled`, `toBeEnabled`, `toBeChecked`, `toBePartiallyChecked`, `toBeEmptyDOMElement`, `toBeInvalid`, `toBeValid`, `toBeRequired`, `toContainElement`, `toContainHTML`, `toHaveAccessibleName`, `toHaveAccessibleDescription`, `toHaveAccessibleErrorMessage`, `toHaveAttribute`, `toHaveClass`, `toHaveFocus`, `toHaveFormValues`, `toHaveStyle`, `toHaveTextContent`, `toMatchTextContent`, `toHaveValue`, `toHaveDisplayValue`, `toHaveRole`, `toHaveSelection`, `toMatchScreenshot` (experimental).
- Since 5.0 `toHaveTextContent` is **strict equality** and rejects RegExp; use `toMatchTextContent('part' | /re/)` for partial matches.

## Visual regression and traces

```ts
await expect.element(page.getByTestId('chart')).toMatchScreenshot('chart')
```
- Reference images: `browser.expect.toMatchScreenshot.screenshotDirectory` (default `__screenshots__`; `browser.screenshotDirectory` no longer controls references since 5.0). Comparator `pixelmatch` by default.
- Update references with `vitest -u`. Pin browser, OS and fonts (run in the same container locally and on CI).
- Failure screenshots go to `.vitest/attachments/failure-screenshots/` (5.0).
- `traceView: true` records DOM snapshots per action for replay in the UI / HTML reporter (5.0, experimental). Playwright traces: `trace: 'on-first-retry' | 'retain-on-failure' | ...`.

## Mocking in the browser

- `vi.mock` works via the provider's module interception; automocked modules return `undefined` by default (5.0) — use `{ spy: true }` or a factory.
- `vi.spyOn` on ES module exports does not work in browser mode — use `vi.mock(path, { spy: true })`.
- Network: mock at the HTTP layer (e.g. MSW) rather than stubbing `fetch` per test.

## CI

- `headless` defaults to `true` when `CI` is set. Install browsers in CI (`playwright install --with-deps chromium`) or use the official Playwright image.
- Shard like node tests (`--shard`), merge with `--merge-reports`.
- The Vitest UI requires token auth (5.0): open the printed URL with `?token=`.

## Gotchas

- Node-only APIs (`fs`, `process`) are unavailable in browser tests — use `commands` or `server`.
- Control dialogs explicitly: `vi.spyOn(window, 'confirm').mockReturnValue(true)`.
- Do not mix `@testing-library/user-event` with provider events; use `userEvent` from `vitest/browser`.
- Keep component tests small; one `render` per test.

## Sources
- https://vitest.dev/guide/browser/
- https://vitest.dev/config/browser
- https://vitest.dev/api/browser/locators
- https://vitest.dev/api/browser/assertions
- https://vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5

Verified against Vitest 5.0.5 on 2026-12-02.
