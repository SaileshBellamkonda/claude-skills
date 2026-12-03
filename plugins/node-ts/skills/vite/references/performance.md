# Vite performance

Scope: diagnosing and fixing slow dev-server start, slow page loads and HMR, slow builds and large bundles in Vite 8.3.5.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Profile first](#profile-first)
- [Dev server](#dev-server)
- [Plugins](#plugins)
- [Builds](#builds)
- [Bundle size](#bundle-size)
- [Sources](#sources)

## Profile first

| Tool | Use |
|---|---|
| `vite --profile` then press `p` + Enter | Writes a `.cpuprofile` (open it in speedscope or Chrome DevTools). `vite build --profile`. `--profile <name>` names the file (since 8.3). |
| `vite --debug plugin-transform` | Per-plugin transform timings (rough). |
| `vite --debug` / `-d deps,resolve` / `-f <filter>` | Verbose logs per feature. |
| `vite-plugin-inspect` | Intermediate transform state per module (`/__inspect/`). |
| `build.rolldownOptions.checks.pluginTimings` | Rolldown reports slow plugins in the build. |
| `@vitejs/devtools` + `devtools: true` | Experimental build and dev analysis UI. |

## Dev server

- **Browser:** use a clean profile without extensions. Do not tick "Disable cache" in DevTools while using Vite, because it forces full re-fetches.
- **Warm up hot paths:** `server.warmup.clientFiles: ['./src/components/BigComponent.tsx', './src/utils/big-utils.ts']` (`ssrFiles` for SSR, `environments.X.dev.warmup` per environment). Only warm up files that are always used. `server.open` also warms up the entry.
- **Fewer resolutions:** write explicit extensions (`./Foo.tsx`). Narrow `resolve.extensions`. In tsconfig use `"moduleResolution": "bundler"` + `"allowImportingTsExtensions": true` to import `.ts` directly.
- **Avoid barrel files:** `import { x } from './utils'` through `index.ts` re-exports loads every file in the barrel. Import from the defining module.
- **Dependency pre-bundling:** add late-discovered deps to `optimizeDeps.include` to avoid "optimized dependencies changed, reloading". List deep-import globs. Use `--force` once after lockfile oddities. Keep `holdUntilCrawlEnd: true` (default) unless the scanner finds every dep.
- **Large monorepos:** `resolve.dedupe` for shared frameworks. Linked packages are not pre-bundled. Include them if they are CJS.
- **File watching:** on WSL2 against a Windows drive, network shares or Docker volumes, use `server.watch: { usePolling: true, interval: 100 }`, or better, keep the project on the Linux filesystem. Ignore generated dirs with `server.watch.ignored`.
- **CSS:** prefer plain CSS (+ PostCSS or Lightning CSS nesting) over Sass/Less/Stylus when you can. Keep `css.preprocessorMaxWorkers` at the default (`true`). `css.transformer: 'lightningcss'` (experimental) can be faster for large apps.
- **SVG:** import as URL or string (`?url`, `?raw`) instead of compiling SVGs into components.
- **Full bundle dev mode:** `experimental.bundledDev` / `vite --experimentalBundle`. Highly experimental. It can speed up apps with very many modules. HMR semantics differ (only acceptances that actually ran count, `hot.invalidate` is client-side).

## Plugins

- Use hook filters (`transform: { filter: { id, code }, handler }`). Without them, every module crosses the Rust/JS boundary. Wrap third-party plugins with `withFilter`.
- Keep `config`, `configResolved` and `buildStart` cheap. The server awaits them before it serves anything.
- Lazy-import heavy deps inside hooks (`const { parse } = await import('heavy')`).
- Bail out early in `resolveId`/`load`/`transform`. Call `this.resolve` only when needed.
- Babel-based plugins are the usual hot spot. Prefer the Oxc-based `@vitejs/plugin-react` defaults. Scope Babel to files that need it (e.g. decorators via a code filter on `@`).

## Builds

- `build.reportCompressedSize: false` skips gzip size reporting (noticeable on big outputs).
- `build.sourcemap: false` (or `'hidden'` for uploads only) when maps are not needed.
- Keep `build.minify: 'oxc'` and `cssMinify: 'lightningcss'`. `terser` is much slower.
- `build.license` and `manifest` cost little. Large `assetsInlineLimit` values bloat JS.
- Multi-environment builds: `builder.sharedPlugins` / `sharedDuringBuild` avoid re-creating plugins per environment (experimental).
- Watch mode: `vite build --watch` with `build.watch` options. Restart after config changes.

## Bundle size

- Analyze with `@vitejs/devtools` or a bundle-analyzer plugin. Check that the plugin supports Rolldown before relying on it.
- Split vendors with `output.codeSplitting.groups` (see `rolldown-and-oxc.md`). Use dynamic `import()` for routes and rarely used features.
- `build.chunkImportMap: true` (since 8.1, experimental) keeps hashes of unchanged chunks stable across deploys, which improves long-term caching.
- Drop dev-only code with `import.meta.env.DEV` branches, `output.minify.compress.dropConsole` or `transform.dropLabels`.
- Mark side-effect-free packages (`"sideEffects": false`) so tree shaking works. Use `treeshake.moduleSideEffects` for exceptions.
- Raising `chunkSizeWarningLimit` hides the warning but does not fix the chunk. Split instead.

## Sources
- https://vite.dev/guide/performance
- https://vite.dev/guide/dep-pre-bundling
- https://vite.dev/config/server-options#server-warmup
- https://rolldown.rs/in-depth/manual-code-splitting

Verified against Vite 8.3.5 on 2026-12-02.
