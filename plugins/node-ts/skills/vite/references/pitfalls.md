# Vite pitfalls

Scope: common mistakes and confusing errors in Vite 8.3.5, each with its cause and fix.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Config and env](#config-and-env)
- [Dev server](#dev-server)
- [Dependencies and CJS](#dependencies-and-cjs)
- [Build and output](#build-and-output)
- [Plugins](#plugins)
- [Upgrading to Vite 8](#upgrading-to-vite-8)
- [Sources](#sources)

## Config and env

| Symptom | Cause | Fix |
|---|---|---|
| `import.meta.env.API_KEY` is `undefined` in the browser | No `VITE_` prefix (or a custom `envPrefix`) | Rename to `VITE_API_KEY`, but only if it is not secret. Keep secrets server-side. |
| `process.env.X` is `undefined` or `process is not defined` in client code | Vite does not polyfill `process.env` | Use `import.meta.env.VITE_X`. For libs, `define: { 'process.env.NODE_ENV': JSON.stringify(mode) }`. |
| `.env` values missing inside `vite.config.ts` | Env files load after the config | `loadEnv(mode, process.cwd(), '')` in the function form. |
| Env var works in dev, `undefined` after build | Dynamic access `import.meta.env[name]` | Access each key literally. |
| `"false"` treated as truthy | Env values are strings | `=== 'true'`. |
| `vite-env.d.ts` augmentation ignored | The file has a top-level `import`/`export` | Remove it. Use `import('x').T` inline types. |
| `define` string becomes `ReferenceError` | Raw string used as code | `JSON.stringify(value)`. |
| `__dirname is not defined` in config | ESM config | `import.meta.dirname` / `fileURLToPath(new URL('.', import.meta.url))`. |
| Config change not applied | Server not restarted (env files, some deps) | Restart. Vite auto-restarts on config file edits only. |

## Dev server

| Symptom | Cause | Fix |
|---|---|---|
| "Blocked request. This host (`x`) is not allowed." | Host check (DNS-rebinding protection) | `server.allowedHosts: ['x', '.example.com']`. Avoid `true`. |
| 403 "The request url … is outside of Vite serving allow list" | `server.fs.strict` | `server.fs.allow: [searchForWorkspaceRoot(process.cwd()), '../shared']`. |
| `.env`, `.pem` or `.git` file returns 403 | `server.fs.deny` defaults | Intended. Do not serve them. |
| App opens on 5174 instead of 5173 | Port busy, auto-increment | Free the port, or `strictPort: true` to fail fast. |
| Not reachable from LAN, phone or container | Listens on localhost | `server.host: true` (`--host`). |
| HMR WebSocket fails behind a proxy, Docker or Codespaces | The browser sees another port/host | `server.ws.clientPort` / `host` / `protocol` (since 8.1, before that `server.hmr.*`). Proxy the WS upgrade. |
| HMR does nothing on WSL, Docker or network drives | FS events missing | `server.watch.usePolling: true` or move the repo onto the Linux FS. |
| Full reload instead of HMR | Module (or importer chain) does not accept HMR. Circular imports. Non-component exports in React files | Keep components and other exports in separate files. Break the cycles. Check the console for the reason. |
| CORS error calling the dev server from another origin | Default CORS allows localhost origins only | `server.cors: { origin: 'https://app.test' }`. |
| Proxy returns 404 or the wrong path | Path not rewritten, Host header not changed | `changeOrigin: true`, `rewrite: (p) => p.replace(/^\/api/, '')`. |
| Public file 404 at `/public/logo.png` | `public/` is served at the root | Use `/logo.png`. Do not import files from `public/`. |
| Deep link 404 in preview or static host | No SPA fallback on the host | Configure host rewrites to `index.html` (`appType: 'spa'` only covers dev and preview). |

## Dependencies and CJS

| Symptom | Cause | Fix |
|---|---|---|
| "new dependencies optimized: …, reloading" repeatedly | Deps found after the initial scan | Add them to `optimizeDeps.include`, or set `optimizeDeps.entries`. |
| 504 "Outdated Optimize Dep" | Stale optimized dep after a re-bundle | Reload. Once: `vite --force` or delete `node_modules/.vite`. |
| `does not provide an export named 'default'` / `X is not a function` from a CJS package | Vite 8 CJS interop (default = `module.exports` when `__esModule` is absent or the importer is ESM-typed) | Use a namespace or named import, `optimizeDeps.include` the dep, or temporarily `legacy.inconsistentCjsInterop: true`. |
| `require is not defined` in an ESM output | Externalized `require()` kept as is | `esmExternalRequirePlugin({ external: [...] })` from `vite`. |
| A package resolves to the wrong build (browser vs module) | Vite 8 no longer sniffs field formats. It follows the `mainFields` order | `resolve.alias` to the right file, or patch the package. |
| Two copies of React, Vue etc. | Linked or monorepo packages | `resolve.dedupe: ['react', 'react-dom']`. |
| Linked monorepo package not updating or failing in SSR | Linked deps are not externalized or pre-bundled | `optimizeDeps.include` (if CJS) / `ssr.noExternal`. |
| tsconfig `paths` aliases fail | Not enabled | `resolve.tsconfigPaths: true` (drop `vite-tsconfig-paths`), or `resolve.alias`. |

## Build and output

| Symptom | Cause | Fix |
|---|---|---|
| `[plugin] Unexpected token` on a custom file type | A `load`/`transform` hook returned JS without `moduleType` | Return `moduleType: 'js'`. |
| Decorator syntax error | Oxc does not lower TC39 decorators | `@rolldown/plugin-babel` + decorators plugin, or SWC via `withFilter`. Legacy TS decorators: `oxc.decorator.legacy: true`. |
| Build error object lacks plugin details | `build()` throws `BundleError` | Iterate `err.errors`. |
| `import.meta.url` is `undefined` in UMD/IIFE | No polyfill in Vite 8 | `define` + `build.rolldownOptions.output.intro`, or use ES output. |
| `output.format: 'system'`/`'amd'` fails | Not supported by Rolldown | Use `es`/`iife`/`umd`. |
| `manualChunks` object ignored or erroring | Object form removed | `output.codeSplitting.groups`. |
| Assets 404 under a sub-path | `base` not set | `base: '/sub/'` (or `'./'`). Use `import.meta.env.BASE_URL` for runtime URLs. |
| "emptyOutDir … outside of project root" warning | `outDir` is outside the root | Set `build.emptyOutDir: true` explicitly if intended. |
| Chunk-load errors after a deploy | Old HTML references deleted hashed chunks | Serve HTML with `Cache-Control: no-cache`. Handle `window.addEventListener('vite:preloadError', () => location.reload())`. |
| Library ships React or Vue inside | Deps not externalized | `build.rolldownOptions.external` from package.json deps and peers. |
| Lib mode "name is required" | `umd`/`iife` format without `build.lib.name` | Set `name`, or use only `es`/`cjs`. |
| Bigger CSS than before | Lightning CSS minifier (default in Vite 8) | Usually small. `cssMinify: 'esbuild'` (needs esbuild) if it matters. Set `cssTarget`. |
| `build.target` error about duplicate browsers | Two versions of one browser | One version per browser. |
| `vite build` succeeds but the output fails in old browsers | Default target is Baseline Widely Available (Safari 16.4 and newer) | Lower `build.target` (min `es2015`) or `@vitejs/plugin-legacy`. |

## Plugins

| Symptom | Cause | Fix |
|---|---|---|
| Plugin hook never called in dev | Output hooks (`renderChunk`, `generateBundle`) run only in build. `buildStart` runs once (client) | Use dev-time hooks, or `perEnvironmentStartEndDuringDev`. |
| Plugin added in `config` hook ignored | Plugins resolve before `config` | Return it from the factory or the `plugins` array. |
| Plugin runs in SSR but should not | Applies to all environments | `applyToEnvironment: (env) => env.config.consumer === 'client'`. |
| State leaks between client and SSR | One instance across environments | Key state by `this.environment` (`perEnvironmentState`). |
| `this.environment` undefined | Used in a global hook (`config`, `configResolved`, `configureServer`) | Use `server.environments` there. |
| `bundle[file] = …` has no effect | Rolldown bundle object | `this.emitFile(...)`. |
| `shouldTransformCachedModule`/`resolveFileUrl` do nothing | Not supported by Rolldown | Rework the logic. Use `renderBuiltUrl` for URLs. |
| Slow dev with many plugins | No hook filters | Add `filter`, or wrap with `withFilter`. |

## Upgrading to Vite 8

| Symptom | Fix |
|---|---|
| Warning about `esbuild` options | Move to `oxc` (see `rolldown-and-oxc.md`). |
| Warning about `rollupOptions` | Rename to `rolldownOptions` (build, worker, optimizeDeps). |
| `build.minify: 'esbuild'` errors that esbuild is missing | Use `'oxc'`, or install `esbuild` as a devDependency. |
| `build.commonjsOptions` has no effect | No-op. Rely on Rolldown's CJS support or `legacy.inconsistentCjsInterop`. |
| `import.meta.hot.accept('/abs/url', …)` breaks | Pass a module id (relative path), not a URL. |
| Plugin-legacy ES5 output fails | ES5 lowering is not supported with Rolldown. Target `es2015`+. |
| Node version error | Use Node `^20.19.0 \|\| >=22.12.0`. |

## Sources
- https://vite.dev/guide/troubleshooting
- https://vite.dev/guide/migration
- https://vite.dev/config/server-options
- https://vite.dev/guide/dep-pre-bundling

Verified against Vite 8.3.5 on 2026-12-02.
