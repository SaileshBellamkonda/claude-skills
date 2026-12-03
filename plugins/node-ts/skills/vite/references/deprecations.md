# Vite deprecations and removals (up to 8.3.5)

Scope: options, APIs and behaviours that are deprecated, no-ops or removed in Vite 8.x up to 8.3.5 (including carry-overs from Vite 6/7). Never generate the left column.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Config options](#config-options)
- [Rolldown output options (via `build.rolldownOptions`)](#rolldown-output-options-via-buildrolldownoptions)
- [Plugin and JS APIs](#plugin-and-js-apis)
- [Client APIs](#client-apis)
- [Removed in Vite 8](#removed-in-vite-8)
- [Removed earlier (still seen in old configs)](#removed-earlier-still-seen-in-old-configs)
- [Planned removals (`future` flags)](#planned-removals-future-flags)
- [Sources](#sources)

## Config options

| Deprecated / no-op | Use instead | Since |
|---|---|---|
| `esbuild` (transform options) | `oxc` | 8.0 |
| `esbuild.minify*`, `esbuild.drop` | `build.rolldownOptions.output.minify` (`compress.dropConsole`, …) | 8.0 |
| `build.rollupOptions` | `build.rolldownOptions` | 8.0 |
| `worker.rollupOptions` | `worker.rolldownOptions` | 8.0 |
| `optimizeDeps.rollupOptions` | `optimizeDeps.rolldownOptions` | 8.0 |
| `optimizeDeps.esbuildOptions` | `optimizeDeps.rolldownOptions` | 8.0 |
| `build.minify: 'esbuild'` | `'oxc'` (default). esbuild needs a manual install | 8.0 |
| `build.cssMinify: 'esbuild'` | `'lightningcss'` (default). Fallback only, needs esbuild | 8.0 |
| `build.commonjsOptions` | No-op. Remove it | 8.0 |
| `build.dynamicImportVarsOptions.warnOnError` | No-op. Remove it | 8.0 |
| `build.polyfillModulePreload` | `build.modulePreload: { polyfill }` | 4.x |
| `resolve.alias[].customResolver` | Plugin with `resolveId` + `enforce: 'pre'` | 8.0 |
| `optimizeDeps.disabled` | `optimizeDeps.noDiscovery: true` + empty `include` | 5.1 |
| `server.hmr.protocol`/`host`/`port`/`clientPort`/`path`/`timeout`/`server` | `server.ws.*` (`server.hmr.overlay` stays) | 8.1 |
| `InlineConfig.envFile: false` | `envDir: false` | |
| `ssr.target` | An environment with suitable `resolve.conditions` (to be removed in a future major) | |
| `vite-tsconfig-paths` plugin (warned) | `resolve.tsconfigPaths: true` | 8.0 |
| Rolldown `resolve.tsconfigFilename` | Top-level `tsconfig` | 8.3 |
| `vite optimize` CLI command | Not needed. Optimization runs automatically | |

## Rolldown output options (via `build.rolldownOptions`)

| Deprecated / removed | Use instead |
|---|---|
| `output.manualChunks` object form (removed) | `output.codeSplitting.groups` |
| `output.manualChunks` function | `output.codeSplitting.groups[].name` function |
| `output.advancedChunks` | `output.codeSplitting` |
| `output.inlineDynamicImports: true` | `output.codeSplitting: false` |
| `output.legalComments` | `output.comments.legal` |
| `output.format: 'system' \| 'amd'` (unsupported) | `es`, `cjs`, `iife`, `umd` |
| `watch.chokidar` (removed) | `watch.watcher` |
| `onwarn` | `onLog` |
| `checks.pluginTimings` | `checks.bundlerTimings` |
| `OutputAsset.name` / `originalFileName` | `names` / `originalFileNames` |

## Plugin and JS APIs

| Deprecated | Use instead |
|---|---|
| `transformWithEsbuild` | `transformWithOxc` |
| `parseAst` / `parseAstAsync` | `parseSync` / `parse` |
| `config.createResolver()` | `createIdResolver(config)` |
| `isFileServingAllowed(...)` | `isFileLoadingAllowed(config, filePath)` |
| `optimizeDeps()` JS function | Nothing (automatic) |
| `pluginContainer.resolveId(..., { skip })` | `{ skipCalls }` |
| `transformRequest(url, { ssr })` | Inferred from the environment (`server.environments.ssr.transformRequest`) |
| `hot.on('connection', …)` | `hot.on('vite:client:connect', …)` |
| `config.webSocketToken` | `import.meta.hot` (do not connect to the WS directly) |
| `customResolver` in alias | Pre plugin |
| `meta.vite.lang` in custom plugin options | No-op since 6.1 |
| `shouldTransformCachedModule` | Declared for types only, no-op under Rolldown |
| Hooks `resolveImportMeta`, `renderDynamicImport`, `resolveFileUrl` | Unsupported under Rolldown. Use `experimental.renderBuiltUrl` / `transform` |

## Client APIs

| Deprecated | Use instead |
|---|---|
| `import.meta.glob('./*.md', { as: 'raw' })` | `{ query: '?raw', import: 'default' }` |
| `import.meta.glob(..., { as: 'url' })` | `{ query: '?url', import: 'default' }` |

`import.meta.glob` options: `eager`, `import`, `query`, `base`, `exhaustive`, `caseSensitive` (since 8.1).

## Removed in Vite 8

- Rollup and esbuild as the bundler and transformer (`rolldown-vite` merged into `vite`).
- URL argument to `import.meta.hot.accept` (pass a module id).
- `import.meta.url` polyfill in UMD/IIFE output.
- Format sniffing of `browser`/`module` fields (the `mainFields` order is strict).
- `experimental.skipSsrTransform` → `environments.X.dev.moduleRunnerTransform: false`.
- ES5 lowering via plugin-legacy.
- Old CJS interop rules (temporary opt-in: `legacy.inconsistentCjsInterop`).
- Default target bumped (Chrome/Edge 111, Firefox 114, Safari 16.4).

## Removed earlier (still seen in old configs)

| Removed | Replacement | Removed in |
|---|---|---|
| Sass legacy API (`css.preprocessorOptions.scss.api: 'legacy'`) | Modern API (default) | 7.0 |
| `splitVendorChunkPlugin` | `output.codeSplitting.groups` | 7.0 |
| `transformIndexHtml` hook with `enforce`/`transform` keys | `{ order, handler }` | 7.0 |
| `build.target: 'modules'` | `'baseline-widely-available'` (default) | 7.0 |
| Node 18 | Node `^20.19.0 \|\| >=22.12.0` | 7.0 |

## Planned removals (`future` flags)

Not deprecated yet. Set `future: 'warn'` to find usages: `server.moduleGraph`, `server.reloadModule`, `server.pluginContainer`, `server.hot`, `server.transformRequest`, `server.warmupRequest`, `server.ssrLoadModule`, the `handleHotUpdate` hook, the `options.ssr` hook argument. Replacements are listed in `environment-api.md`.

## Sources
- https://vite.dev/guide/migration
- https://vite.dev/changes/
- https://v7.vite.dev/guide/migration
- https://github.com/vitejs/vite/blob/main/packages/vite/CHANGELOG.md
- https://rolldown.rs/reference/

Verified against Vite 8.3.5 on 2026-12-02.
