# Vite Environment API

Scope: configuring several module environments (client, SSR, edge, RSC…) and the plugin, dev-server and build APIs around them in Vite 8.3.5. Most of the API is release-candidate status. Items marked "experimental" may change in minors, so pin Vite when you use them.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Concepts](#concepts)
- [Config shape and inheritance](#config-shape-and-inheritance)
- [`EnvironmentOptions`](#environmentoptions)
- [Environment-aware plugins](#environment-aware-plugins)
- [Dev server: environments, module runner](#dev-server-environments-module-runner)
- [Build: `vite build --app`, `createBuilder`, `buildApp`](#build-vite-build---app-createbuilder-buildapp)
- [Migrating server APIs (`future` flags)](#migrating-server-apis-future-flags)
- [Sources](#sources)

## Concepts

- An **environment** is a named module graph plus a plugin pipeline and resolve rules for one runtime. Dev always has `client` and `ssr`. Build always has `client`, plus `ssr` only if configured (`environments.ssr` or `build.ssr`). The server environment may have any name (`server`, `edge`, `rsc`).
- `consumer: 'client' | 'server'`. Defaults to `'server'` for every environment except `client`.
- Plain SPAs need none of this. Top-level options configure the `client` environment.

## Config shape and inheritance

```ts
export default defineConfig({
  build: { sourcemap: false },          // inherited by all environments
  optimizeDeps: { include: ['lib'] },   // client only (non-inherited)
  environments: {
    ssr: {
      build: { outDir: 'dist/server', rolldownOptions: { input: 'src/entry-server.ts' } },
    },
    edge: {
      consumer: 'server',
      resolve: { noExternal: true, conditions: ['workerd', 'worker'] },
      build: { outDir: 'dist/edge' },
    },
  },
})
```

- Environments inherit top-level options unless documented otherwise. `optimizeDeps` and a few others apply only to `client`.
- Configure `client` through top-level options, not `environments.client`.
- Runtime providers may ship factories, e.g. `environments: { ssr: providerEnvironment({ ... }) }` (the Cloudflare plugin runs `workerd` this way).

## `EnvironmentOptions`

| Key | Notes |
|---|---|
| `define` | Per-environment replacements. |
| `resolve` | `mainFields`, `conditions`, `externalConditions`, `extensions`, `dedupe`, `noExternal`, `external`, `builtins`. `noExternal`/`external` replace `ssr.noExternal`/`ssr.external`. |
| `consumer` | `'client' \| 'server'`. |
| `keepProcessEnv` | Keep `process.env` as is instead of replacing it with `{}`. |
| `optimizeDeps` | Per-environment dep optimization. |
| `input` (since 8.2) | Entry points of this environment. |
| `isBundled` | Whether the environment produces bundled output. Experimental. Defaults to `true` in build, and in dev only for client with `experimental.bundledDev`. |
| `dev.warmup` | Globs to pre-transform. |
| `dev.preTransformRequests` | Default `true` for client, `false` for others. |
| `dev.sourcemap` | `boolean \| { js?, css? }`. |
| `dev.sourcemapIgnoreList` | As `server.sourcemapIgnoreList`. |
| `dev.createEnvironment(name, config, { ws })` | Return a custom `DevEnvironment`. |
| `dev.moduleRunnerTransform` | Apply the SSR/module-runner transform. Default: `false` for client, `true` otherwise. Replaces the removed `experimental.skipSsrTransform`. |
| `dev.recoverable` | Experimental. |
| `build.*` | Any `BuildEnvironmentOptions` (`outDir`, `ssr`, `emitAssets`, `rolldownOptions`, …), plus `build.createEnvironment(name, config)`. |

## Environment-aware plugins

```ts
const plugin: Plugin = {
  name: 'env-aware',
  configEnvironment(name, options) {
    if (name === 'rsc') return { resolve: { conditions: ['react-server'] } }
  },
  transform(code, id) {
    if (this.environment.config.consumer === 'server') { /* server-only rewrite */ }
  },
  hotUpdate({ modules, timestamp }) {
    if (this.environment.name !== 'client') return
    const seen = new Set()
    for (const mod of modules) this.environment.moduleGraph.invalidateModule(mod, seen, timestamp, true)
    this.environment.hot.send({ type: 'full-reload' })
    return []
  },
}
```

- `this.environment` is available in every non-global hook (not in `config`, `configResolved`, `configureServer`). `mode` is `'dev' | 'build' | 'scan' | 'unknown'`.
- State per environment: a `Map<Environment, State>`, or `const getState = perEnvironmentState((env) => ({ count: 0 }))`, then `getState(this)`.
- `perEnvironmentStartEndDuringDev: true` makes `buildStart`/`buildEnd` run per environment in dev. `perEnvironmentWatchChangeDuringDev: true` does the same for `watchChange`. Both are also server options.
- `applyToEnvironment(env) => boolean | PluginOption` activates a plugin for some environments, or returns a replacement plugin per environment. Shortcut: `perEnvironmentPlugin('name', (env) => somePlugin({ out: env.name }))`. Returned plugins should not use Vite-specific hooks (Vite warns since 8.3).
- `sharedDuringBuild: true` shares one plugin instance across environments in build (dev already shares). Project-wide: `builder.sharedPlugins` / `builder.sharedConfigBuild`.

## Dev server: environments, module runner

```ts
const server = await createServer({ server: { middlewareMode: true }, appType: 'custom' })
const ssrEnv = server.environments.ssr

import { isRunnableDevEnvironment } from 'vite'
if (isRunnableDevEnvironment(ssrEnv)) {
  const mod = await ssrEnv.runner.import('/src/entry-server.ts')   // replaces server.ssrLoadModule
}
```

- `DevEnvironment`: `name`, `config`, `moduleGraph` (`EnvironmentModuleGraph`), `hot`, `pluginContainer`, `depsOptimizer`, `transformRequest(url)`, `warmupRequest(url)`, `fetchModule(id)`, `reloadModule(mod)`, `waitForRequestsIdle()`.
- Factories: `createRunnableDevEnvironment(name, config, { runnerOptions })` (in-process module runner, the default for `ssr`), `createFetchableDevEnvironment(name, config, { handleRequest })` + `isFetchableDevEnvironment(env)` / `env.dispatchFetch(request)` (for runtimes reached through `fetch`).
- `createServerModuleRunner(env, { hmr, evaluator })`. Module runner package: `vite/module-runner` (`ModuleRunner`, `ESModulesEvaluator`, transports).
- `runnerImport(moduleId, inlineConfig)`: import a file once through a temporary Vite environment (e.g. load a TS config file). Experimental.
- `server.hotUpdateEnvironments(server, hmr)`: customize HMR order across environments. Experimental.

## Build: `vite build --app`, `createBuilder`, `buildApp`

- `vite build` builds one environment (client, or SSR with `--ssr`). `vite build --app` builds all configured environments. Setting `builder: {}` makes the app build the default.
- Custom orchestration:

```ts
export default defineConfig({
  builder: {
    async buildApp(builder) {
      await builder.build(builder.environments.client)
      await builder.build(builder.environments.ssr)
    },
  },
})
```

- Plugin hook `buildApp(builder)` (experimental). Plugins run in order and can skip environments already built (`env.isBuilt`).
- JS API: `const builder = await createBuilder(inlineConfig); await builder.buildApp()`.
- In build hooks (`renderChunk`, `generateBundle`, …), `this.environment` replaces the `ssr` flag.

## Migrating server APIs (`future` flags)

Not deprecated yet, but planned. Opt into warnings with `future: 'warn'` or per flag:

| Current API | Environment API replacement | `future` flag |
|---|---|---|
| `server.moduleGraph` (mixed) | `server.environments[name].moduleGraph` | `removeServerModuleGraph` |
| `server.reloadModule(mod)` | `environment.reloadModule(mod)` | `removeServerReloadModule` |
| `server.pluginContainer` | `environment.pluginContainer` | `removeServerPluginContainer` |
| `server.hot` / `server.ws.send` | `environment.hot` | `removeServerHot` |
| `server.transformRequest` | `environment.transformRequest` | `removeServerTransformRequest` |
| `server.warmupRequest` | `environment.warmupRequest` | `removeServerWarmupRequest` |
| `server.ssrLoadModule` | `environment.runner.import` | `removeSsrLoadModule` |
| `handleHotUpdate` hook | `hotUpdate` hook | `removePluginHookHandleHotUpdate` |
| `options.ssr` in `resolveId`/`load`/`transform` | `this.environment` | `removePluginHookSsrArgument` |

## Sources
- https://vite.dev/guide/api-environment
- https://vite.dev/guide/api-environment-instances
- https://vite.dev/guide/api-environment-plugins
- https://vite.dev/guide/api-environment-frameworks
- https://vite.dev/guide/api-environment-runtimes
- https://vite.dev/changes/

Verified against Vite 8.3.5 on 2026-12-02.
