# Vite plugin API

Scope: writing, ordering and filtering Vite 8 plugins (Rolldown-compatible hooks plus Vite-specific hooks), virtual modules, client/server messaging, and the official plugins.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Plugin shape](#plugin-shape)
- [Hook order and which hooks run in dev](#hook-order-and-which-hooks-run-in-dev)
- [Vite-specific hooks](#vite-specific-hooks)
- [Ordering: `enforce`, `order`, `apply`](#ordering-enforce-order-apply)
- [Hook filters](#hook-filters)
- [`moduleType` from `load`/`transform`](#moduletype-from-loadtransform)
- [Virtual modules](#virtual-modules)
- [Client/server communication](#clientserver-communication)
- [Build output metadata](#build-output-metadata)
- [Porting Rollup/esbuild plugins](#porting-rollupesbuild-plugins)
- [Official plugins](#official-plugins)
- [Conventions](#conventions)
- [Sources](#sources)

## Plugin shape

```ts
import type { Plugin } from 'vite'

export default function myPlugin(opts: { flag?: boolean } = {}): Plugin {
  let config: import('vite').ResolvedConfig
  return {
    name: 'vite-plugin-my',          // required, used in warnings and errors
    enforce: 'pre',                  // optional
    apply: 'build',                  // optional
    configResolved(c) { config = c },
    transform: {
      filter: { id: /\.ts$/, code: 'MY_MACRO' },
      handler(code, id) {
        return { code: code.replaceAll('MY_MACRO', '42'), map: null }
      },
    },
  }
}
```

`plugins` accepts `Plugin | Plugin[] | false | null | undefined | Promise<...>` (nested arrays are flattened).

## Hook order and which hooks run in dev

Dev server (per environment, unless noted):
1. `config` → `configEnvironment` → `configResolved` (global)
2. `options`, `buildStart` (once, client env only unless `perEnvironmentStartEndDuringDev: true`)
3. `configureServer` (global)
4. Per request: `resolveId` → `load` → `transform`
5. `transformIndexHtml` for HTML
6. On file change: `watchChange` (client only unless `perEnvironmentWatchChangeDuringDev`), `hotUpdate` (per env), `handleHotUpdate` (legacy, mixed graph)
7. On close: `buildEnd`, `closeBundle`, then `closeServer` (since 8.3)

Not called in dev: `moduleParsed` and output-generation hooks (`renderChunk`, `generateBundle`, `writeBundle`, …) except `closeBundle`.
Build: the full Rolldown hook set, per environment, with `this.environment` available.

## Vite-specific hooks

| Hook | Kind | Signature / use |
|---|---|---|
| `config(config, env)` | async, sequential | Return a partial config (deep-merged) or mutate. Plugins added here are ignored. `this` has no `environment`. |
| `configEnvironment(name, envConfig, env)` | async, sequential | Per-environment config tweaks. Prefer this over `config` for env-specific changes. |
| `configResolved(config)` | async, parallel | Store the final config. |
| `configureServer(server)` | async, sequential | Add middlewares (`server.middlewares.use`). Return a function to add them **after** Vite's internals (e.g. HTML fallbacks). |
| `configurePreviewServer(server)` | async, sequential | Same for `vite preview`. |
| `closeServer({ reason })` (since 8.3) | async, parallel | Clean up after the dev server stops. `reason`: `'restart' \| 'close'`. |
| `closePreviewServer()` (since 8.3) | async, parallel | Same for preview. |
| `transformIndexHtml(html, ctx)` | sequential | Return a string, `HtmlTagDescriptor[]`, or `{ html, tags }`. Object form `{ order: 'pre' \| 'post', handler }`. `ctx`: `path`, `filename`, `server` (dev) or `bundle`/`chunk` (build), `originalUrl`. |
| `hotUpdate(options)` | per env | `options`: `type` (`'create' \| 'update' \| 'delete'`), `file`, `timestamp`, `modules`, `read()`, `server`. Return a filtered module list, or `[]` after sending your own payload with `this.environment.hot.send(...)`. |
| `handleHotUpdate(ctx)` | legacy | Mixed client/SSR module graph. Use `hotUpdate` in new code. |
| `buildApp(builder)` | experimental | Orchestrates environment builds (see `environment-api.md`). |

HtmlTagDescriptor: `{ tag, attrs?, children?, injectTo?: 'head' | 'body' | 'head-prepend' | 'body-prepend' }` (default `'head-prepend'`).

```ts
configureServer(server) {
  server.middlewares.use('/__health', (_req, res) => { res.end('ok') })
  return () => {
    server.middlewares.use((req, _res, next) => { /* after Vite internals */ next() })
  }
}
```

## Ordering: `enforce`, `order`, `apply`

Resolved plugin order:
1. alias
2. `enforce: 'pre'` user plugins
3. Vite core plugins
4. normal user plugins
5. Vite build plugins
6. `enforce: 'post'` user plugins
7. Vite post-build plugins (minify, manifest, reporting)

- Per-hook `order: 'pre' | 'post'` (object hook form) reorders within that hook: `transform: { order: 'pre', handler }`.
- `apply: 'serve' | 'build' | ((config, { command, mode, isSsrBuild, isPreview }) => boolean)`.
- Build-only Rolldown plugins can go in `build.rolldownOptions.plugins` (they act as `enforce: 'post'` + `apply: 'build'`).
- `applyToEnvironment(env)` limits a plugin to some environments (see `environment-api.md`).

## Hook filters

Object-form hooks accept `filter`, so Rolldown skips calling into JS for non-matching modules. This is a big speed-up because of the Rust/JS boundary.

| Hook | Filter keys |
|---|---|
| `resolveId` | `id` (RegExp only) |
| `load` | `id` |
| `transform` | `id`, `code`, `moduleType` |

Filter value: `string | RegExp | Array<string | RegExp> | { include?, exclude? }`. String ids are globs (resolved against the root). `exclude` wins over `include`.

```ts
import { exactRegex, prefixRegex } from 'rolldown/filter' // also published as @rolldown/pluginutils

transform: {
  filter: {
    id: { include: /\.vue$/, exclude: /node_modules/ },
    code: { include: ['defineProps', /\bdefineEmits\b/] },
    moduleType: ['js', 'ts'],
  },
  handler(code, id) { /* ... */ },
}
```

- Add a filter to a plugin you don't own: `withFilter(somePlugin(), { transform: { id: /\.md$/ } })` from `vite`.
- Plugins that must also run in older Vite (<6.3) or Rollup (<4.38) should repeat the check inside the handler.

## `moduleType` from `load`/`transform`

Rolldown picks the parser from the file extension. When a hook turns non-JS content into JS, return `moduleType: 'js'` (or `'ts'`, `'jsx'`, `'tsx'`, `'json'`, …):

```ts
load: {
  filter: { id: /\.txt$/ },
  handler(id) {
    const text = fs.readFileSync(id, 'utf-8')
    return { code: `export default ${JSON.stringify(text)}`, moduleType: 'js' }
  },
},
```

The third `transform` argument has `options.moduleType`.

## Virtual modules

```ts
import { exactRegex } from 'rolldown/filter'

const id = 'virtual:my-module'
const resolved = '\0' + id

export const virtualPlugin = (): Plugin => ({
  name: 'my-virtual',
  resolveId: { filter: { id: exactRegex(id) }, handler: () => resolved },
  load: { filter: { id: exactRegex(resolved) }, handler: () => `export const msg = 'hi'` },
})
```

- The `virtual:` prefix is for users. The `\0` prefix tells other plugins to skip the module.
- In the browser, the id appears as `/@id/__x00__virtual:my-module`. Hooks see the decoded id.
- Add types: `declare module 'virtual:my-module' { export const msg: string }`.

## Client/server communication

```ts
// plugin (server)
configureServer(server) {
  server.ws.on('my:from-client', (data, client) => {
    client.send('my:ack', { ok: true })
  })
  server.ws.send('my:greetings', { msg: 'hello' })      // broadcast
}
```

```ts
// client code
if (import.meta.hot) {
  import.meta.hot.on('my:greetings', (data) => console.log(data.msg))
  import.meta.hot.send('my:from-client', { msg: 'hey' })
}
```

- Prefix event names (`my-plugin:`). `vite:` is reserved.
- Per environment: `server.environments.ssr.hot.on(...)` and `.send(...)`. Client lifecycle events: `vite:client:connect` and `vite:client:disconnect` (replace `hot.on('connection')`).
- Type events:

```ts
// events.d.ts
import 'vite/types/customEvent.d.ts'
declare module 'vite/types/customEvent.d.ts' {
  interface CustomEventMap { 'my:greetings': { msg: string } }
}
```

HMR client API: `import.meta.hot.accept()`, `.accept(dep, cb)`, `.accept([deps], cb)`, `.acceptExports(names, cb)` (needs `experimental.hmrPartialAccept`), `.dispose(cb)`, `.prune(cb)`, `.invalidate(msg?)`, `.data`, `.on`, `.off`, `.send`. Built-in events: `vite:beforeUpdate`, `vite:afterUpdate`, `vite:beforeFullReload`, `vite:beforePrune`, `vite:invalidate`, `vite:error`, `vite:ws:connect`, `vite:ws:disconnect`. `hot.accept` takes module ids, not URLs (removed in 8.0).

## Build output metadata

`chunk.viteMetadata.importedCss` and `importedAssets` (`Set<string>`) exist on `RenderedChunk` and `OutputChunk`/`OutputAsset` in `renderChunk`, `generateBundle` and `writeBundle`. Use them instead of reading the manifest.
Emit files with `this.emitFile({ type: 'asset', fileName, source })`. Do not assign to `bundle[...]`.

## Porting Rollup/esbuild plugins

- Most Rollup plugins work if they do not couple the build and output phases. Unsupported: `resolveImportMeta`, `renderDynamicImport`, `resolveFileUrl`, `shouldTransformCachedModule`.
- Parallel hooks run sequentially. Keep `buildStart`, `config` and `configResolved` cheap because the dev server awaits them.
- esbuild plugins in `optimizeDeps.esbuildOptions.plugins` have only partial auto-conversion. Rewrite them as Rolldown plugins in `optimizeDeps.rolldownOptions.plugins`.
- Check for Rolldown with `this.meta.rolldownVersion`. Read `this.meta.viteVersion` for the Vite version.
- Use `this.environment` (`.name`, `.mode`: `'dev' | 'build' | 'scan'`, `.config`) instead of `options.ssr`. Check `this.environment.mode === 'dev'`, not `!== 'build'`.
- Utilities from `vite`: `createFilter(include, exclude)`, `normalizePath`, `mergeConfig`, `transformWithOxc`, `perEnvironmentState`, `createIdResolver(config)` (replaces `config.createResolver`).

## Official plugins

| Package | Purpose |
|---|---|
| `@vitejs/plugin-react` | React Fast Refresh with the Oxc transformer (Babel only when you configure Babel plugins). |
| `@vitejs/plugin-react-swc` | React with SWC in dev (for SWC plugins). Build uses SWC + Oxc when plugins are set. |
| `@vitejs/plugin-rsc` | React Server Components on the Environment API. |
| `@vitejs/plugin-vue` | Vue 3 SFC. |
| `@vitejs/plugin-vue-jsx` | Vue 3 JSX/TSX. |
| `@vitejs/plugin-legacy` | Legacy-browser chunks and polyfills (production only). ES5 output is not supported with Rolldown. |
| `@vitejs/plugin-basic-ssl` | Self-signed cert for `server.https` in dev. |

Rolldown also has built-in plugins (see rolldown.rs). Vite re-exports `esmExternalRequirePlugin`.

## Conventions

- Name packages `vite-plugin-*` (Vite-only) or `rolldown-plugin-*` (works in plain Rolldown). Framework plugins: `vite-plugin-vue-*`, `vite-plugin-react-*`, …
- Add the `vite-plugin` keyword to package.json (plus `rolldown-plugin` when compatible).
- Export a factory function that returns the plugin object. Never export a shared mutable instance.
- Debug transforms with `vite --debug plugin-transform` or `vite-plugin-inspect`.

## Sources
- https://vite.dev/guide/api-plugin
- https://vite.dev/guide/api-hmr
- https://vite.dev/guide/api-environment-plugins
- https://vite.dev/plugins/
- https://rolldown.rs/apis/plugin-api
- https://rolldown.rs/apis/plugin-api/hook-filters

Verified against Vite 8.3.5 on 2026-12-02.
