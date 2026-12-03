# Vite configuration reference

Scope: shape of `vite.config.*` and the user-facing options of Vite 8.x up to 8.3.5 (excluding plugin, Environment API and Rolldown/Oxc details, which have their own files).

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Config file and `defineConfig`](#config-file-and-defineconfig)
- [Conditional and async config](#conditional-and-async-config)
- [Shared top-level options](#shared-top-level-options)
- [`resolve`](#resolve)
- [`server`](#server)
- [`preview`](#preview)
- [`build`](#build)
- [`optimizeDeps`](#optimizedeps)
- [`css`](#css)
- [`json`](#json)
- [`define`](#define)
- [`worker`, `html`, `experimental`, `legacy`, `future`](#worker-html-experimental-legacy-future)
- [CLI flags](#cli-flags)
- [JS API](#js-api)
- [Sources](#sources)

## Config file and `defineConfig`

- Vite looks for `vite.config.{js,mjs,ts,cjs,mts,cts}` in the project root. Use `--config <file>` or `-c <file>` for another path.
- `configLoader` (CLI `--configLoader`): `'bundle'` (default, bundles the config with Rolldown), `'runner'` (module runner, no temp file), `'native'` (the runtime imports it directly, so Node must be able to load TS). Experimental.
- ESM syntax works in every config, even without `"type": "module"`. Use `import.meta.dirname`, `import.meta.filename` (Node 20.11+) instead of `__dirname`.

```ts
import { defineConfig } from 'vite'

export default defineConfig({
  // options
})
```

`defineConfig` accepts an object, a promise, or a function `(env: ConfigEnv) => UserConfig | Promise<UserConfig>`. It only adds types.

## Conditional and async config

`ConfigEnv`: `{ command: 'serve' | 'build', mode: string, isSsrBuild?: boolean, isPreview?: boolean }`.

```ts
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(async ({ command, mode, isSsrBuild, isPreview }) => {
  const env = loadEnv(mode, process.cwd(), '') // '' = load all keys, not only VITE_
  return {
    base: command === 'build' ? '/app/' : '/',
    define: { __APP_ENV__: JSON.stringify(env.APP_ENV) },
  }
})
```

- `command` is `'serve'` for `vite` and `vite preview`. Use `isPreview` to tell them apart.
- `.env` files are **not** loaded into `process.env` before the config runs. Use `loadEnv`.
- `mergeConfig(defaults, overrides)` deep-merges two config objects (not functions). Call the function form first, then merge.

## Shared top-level options

| Option | Default | Notes |
|---|---|---|
| `root` | `process.cwd()` | Where `index.html` lives. Relative to the config file. |
| `base` | `'/'` | Public base path. `'./'` or `''` for relative (embedded) deploys. Exposed as `import.meta.env.BASE_URL`. |
| `mode` | `'development'` serve / `'production'` build | Overridden by `--mode`. |
| `input` (since 8.2) | `index.html` | Top-level entry points (string, array or record). Equivalent to `build.rolldownOptions.input`, and also used as the default for `build.lib.entry` and `optimizeDeps` crawling. |
| `tsconfig` (since 8.3) | auto | Path to the tsconfig used by transforms and resolution. Relative to the root. |
| `publicDir` | `'public'` | Served at `/` and copied as-is. `false` disables it. Reference files as `/file.png`, never `/public/file.png`. |
| `cacheDir` | `'node_modules/.vite'` | Pre-bundled deps cache. Delete it or pass `--force` to rebuild. |
| `plugins` | `[]` | Accepts nested arrays, promises and falsy values (`cond && plugin()`). |
| `define` | | See [define](#define). |
| `resolve` | | See [resolve](#resolve). |
| `css`, `json` | | See below. |
| `oxc` | | Oxc transform options, or `false`. See `rolldown-and-oxc.md`. Replaces the deprecated `esbuild`. |
| `assetsInclude` | | Extra picomatch patterns treated as static assets (importable as URL). |
| `logLevel` | `'info'` | `'info' \| 'warn' \| 'error' \| 'silent'`. |
| `customLogger` | | Use `createLogger()` and override methods. |
| `clearScreen` | `true` | `false` keeps the logs of the tools that run alongside. |
| `envDir` | `root` | Directory with `.env*`. `false` disables env-file loading. |
| `envPrefix` | `'VITE_'` | String or array. Must not be `''`. See `env-and-modes.md`. |
| `appType` | `'spa'` | `'spa'` (HTML fallback), `'mpa'` (no fallback), `'custom'` (no HTML middleware: SSR or a framework). |
| `environments` | | Per-environment overrides. See `environment-api.md`. |
| `builder` | | `{ sharedConfigBuild, sharedPlugins, buildApp }`. Experimental. Used by `vite build --app`. |
| `devtools` | `false` | Integrates `@vitejs/devtools` (must be installed). Experimental. Since 8.3 it also hooks into the dev server. |

## `resolve`

```ts
resolve: {
  alias: { '@': '/src' },                    // or [{ find: /^~(.*)/, replacement: '$1' }]
  dedupe: ['react', 'react-dom'],            // force a single copy (monorepos and linked deps)
  conditions: ['custom'],                    // extra package.json "exports" conditions
  mainFields: ['browser', 'module', 'jsnext:main', 'jsnext'], // client default
  extensions: ['.mjs', '.js', '.mts', '.ts', '.jsx', '.tsx', '.json'], // default
  preserveSymlinks: false,
  tsconfigPaths: true,                       // built-in tsconfig "paths" support (default false)
}
```

- Alias values must be absolute paths or URL-ish (`/src`). Use `fileURLToPath(new URL('./src', import.meta.url))`.
- `resolve.tsconfigPaths: true` replaces the `vite-tsconfig-paths` plugin. Vite warns when it detects that plugin.
- Vite 8 always follows the order of `mainFields`. It no longer sniffs the `browser` or `module` field format.
- Server-environment-only: `noExternal`, `external`, `externalConditions`, `builtins` (set them in `environments.ssr.resolve` or via the legacy `ssr.*`).
- `alias[].customResolver` is deprecated. Use a `resolveId` plugin with `enforce: 'pre'`.

## `server`

| Option | Default | Notes |
|---|---|---|
| `host` | `'localhost'` | `true` or `'0.0.0.0'` listens on all addresses (LAN, containers). CLI: `--host`. |
| `port` | `5173` | Tries the next port if busy unless `strictPort: true`. |
| `strictPort` | `false` | Exit if the port is taken. |
| `allowedHosts` | `[]` (localhost, `*.localhost` and IPs always allowed) | `'.example.com'` allows the domain and its subdomains. `true` allows all hosts and is vulnerable to DNS rebinding. Skipped when HTTPS is on. |
| `https` | | `https.ServerOptions` (`{ key, cert }`). TLS + HTTP/2, downgraded to TLS-only when `proxy` is used. `@vitejs/plugin-basic-ssl` makes a self-signed cert. |
| `open` | `false` | `true` or a path. |
| `proxy` | | `Record<string, string \| ProxyOptions>`. Uses `http-proxy-3`. Keys starting with `^` are RegExp. |
| `cors` | localhost, 127.0.0.1 and ::1 origins | `true` allows any origin and is discouraged. Use `{ origin: 'https://app.example.com' }`. |
| `headers` | | Response headers. |
| `hmr` | `true` | `false` disables HMR. `{ overlay: false }` hides the error overlay. |
| `ws` (since 8.1) | | `{ protocol, host, port, clientPort, path, timeout, server }`, or `false` to disable the WebSocket server. Replaces `server.hmr.{protocol,host,port,clientPort,path,timeout,server}`. |
| `warmup` | | `{ clientFiles: string[], ssrFiles: string[] }` globs to pre-transform. |
| `watch` | | chokidar options (`usePolling`, `interval`, `ignored`, ...). Since 8.3 it also accepts Rolldown watch options (used in bundled dev). `null` disables watching. |
| `middlewareMode` | `false` | Use Vite as connect middleware inside your own server. Pair with `appType: 'custom'` for SSR. |
| `fs.strict` | `true` | Deny files outside `fs.allow`. |
| `fs.allow` | workspace root | Absolute or root-relative. Since 8.2 the `input` entries are added automatically. Use `searchForWorkspaceRoot(process.cwd())` to extend instead of replacing. |
| `fs.deny` | `['.env', '.env.*', '*.{crt,pem,key,p12,pfx,cer,der}', '.npmrc', '.yarnrc.yml', '**/.git/**']` | Takes priority over `allow`. picomatch. The list was extended in 8.1. |
| `origin` | | Origin for generated asset URLs in dev (backend integration). |
| `preTransformRequests` | `true` | Pre-transform static imports. |
| `sourcemapIgnoreList` | ignores `node_modules` | `false` or `(sourcePath, sourcemapPath) => boolean`. |
| `forwardConsole` | | `true` or `{ unhandledErrors, logLevels }`. Forwards browser console output and errors to the terminal. |

Proxy example:

```ts
server: {
  proxy: {
    '/foo': 'http://localhost:4567',             // /foo/x -> http://localhost:4567/foo/x
    '/api': {
      target: 'http://localhost:3000',
      changeOrigin: true,
      rewrite: (path) => path.replace(/^\/api/, ''),
    },
    '^/fallback/.*': { target: 'http://jsonplaceholder.typicode.com', changeOrigin: true },
    '/socket.io': { target: 'ws://localhost:5174', ws: true, rewriteWsOrigin: true },
    '/raw': {
      target: 'http://localhost:3000',
      configure: (proxy, options) => { proxy.on('proxyReq', (req) => req.setHeader('x-dev', '1')) },
    },
  },
}
```

HMR behind a reverse proxy or in a container: set `server.ws.clientPort` to the port the browser sees (before 8.1: `server.hmr.clientPort`).

## `preview`

`vite preview` serves `build.outDir` (default port `4173`). It accepts the same `host`, `port`, `strictPort`, `allowedHosts`, `https`, `open`, `proxy`, `cors` and `headers` options as `server`. It is not a production server.

## `build`

| Option | Default | Notes |
|---|---|---|
| `target` | `'baseline-widely-available'` (Chrome/Edge 111, Firefox 114, Safari 16.4) | `'esnext'`, `'es2020'`, `['chrome100', 'safari15']`, or `false`. Minimum `es2015`. Syntax lowering only, no polyfills. Two versions of the same browser is an error. |
| `outDir` | `'dist'` | Emptied before build when it is inside the root. |
| `emptyOutDir` | `true` if `outDir` is inside root | Set it explicitly when `outDir` is outside root. |
| `assetsDir` | `'assets'` | Relative to `outDir`. |
| `assetsInlineLimit` | `4096` | Bytes, or `(file, content) => boolean \| undefined`. `0` disables inlining. |
| `cssCodeSplit` | `true` | `false` makes one CSS file. |
| `cssTarget` | `target` | Separate target for CSS. Overrides `css.lightningcss.targets` for minification. |
| `cssMinify` | `'lightningcss'` | `true`, `false`, `'lightningcss'`, `'esbuild'` (needs `esbuild` installed). |
| `minify` | `'oxc'` client, `false` SSR | `true`, `false`, `'oxc'`, `'terser'` (needs `terser`), `'esbuild'` (deprecated, needs `esbuild`). |
| `terserOptions` | | Includes `maxWorkers`. |
| `sourcemap` | `false` | `true`, `'inline'`, `'hidden'`. |
| `rolldownOptions` | | Merged into the internal Rolldown options. See `rolldown-and-oxc.md`. |
| `modulePreload` | `true` | `{ polyfill?: boolean, resolveDependencies?(filename, deps, { hostId, hostType }) }`, or `false`. |
| `manifest` | `false` | `true` writes `.vite/manifest.json`. A string sets a custom name. For backend integration. |
| `ssrManifest` | `false` | Writes `.vite/ssr-manifest.json` (client build). |
| `ssr` | `false` | `true` or an entry path. SSR build. |
| `ssrEmitAssets` / `emitAssets` | `false` / client only | Emit assets from non-client builds. |
| `lib` | `false` | See `library-and-ssr.md`. |
| `license` | `false` | `true` writes `.vite/license.md` with bundled deps' licenses. `{ fileName: 'licenses.json' }` writes JSON. |
| `chunkImportMap` (since 8.1) | `false` | Experimental. Chunks import each other through an import map for better cache stability. |
| `copyPublicDir` | `true` | |
| `write` | `true` | `false` keeps output in memory (JS API). |
| `reportCompressedSize` | `true` | `false` speeds up large builds. |
| `chunkSizeWarningLimit` | `500` | kB. |
| `watch` | `null` | Rolldown watcher options. Enables rebuild-on-change (`vite build --watch`). |
| `dynamicImportVarsOptions` | | `{ include, exclude }`. |

## `optimizeDeps`

Dev-only dependency pre-bundling (Rolldown in Vite 8). Applies to the client environment.

| Option | Notes |
|---|---|
| `entries` | Globs to crawl instead of `index.html` / `input`. |
| `include` | Force pre-bundling (CJS deps found late, linked packages, deep imports like `'lib > nested-dep'`). |
| `exclude` | Skip pre-bundling (ESM-only deps that must stay unbundled). CJS deps of an excluded dep may need `include`. |
| `needsInterop` | Force ESM interop for packages that claim ESM but use `require`. Experimental. |
| `rolldownOptions` | Options for the optimizer's Rolldown run (no `input`, `logLevel`, output `format`/`dir`/`sourcemap`/`banner`). |
| `extensions` | Extra extensions to optimize (needs a matching plugin). |
| `noDiscovery` | Only optimize `include`. |
| `holdUntilCrawlEnd` | Default `true`. Hold results until the static crawl ends to avoid reloads. |
| `ignoreOutdatedRequests` | Don't throw on requests for outdated optimized deps. Experimental. |
| `force` | Same as `--force`. |

## `css`

```ts
css: {
  transformer: 'postcss',                 // or 'lightningcss' (experimental)
  modules: { localsConvention: 'camelCaseOnly', generateScopedName: '[name]__[local]___[hash:base64:5]' },
  preprocessorOptions: {
    scss: { additionalData: `@use "@/styles/vars" as *;` }, // modern Sass API only
    less: { math: 'parens-division' },
  },
  preprocessorMaxWorkers: true,           // default true (CPU count - 1)
  postcss: './postcss.config.js',         // or inline { plugins: [...] }; auto-loaded if omitted
  devSourcemap: false,
  lightningcss: { targets: undefined, drafts: { customMedia: true } },
}
```

- `*.module.css` (and `.scss` etc.) are CSS modules. Import `?inline` to get the CSS as a string without injecting it.
- Sass needs `sass-embedded` or `sass` installed. Less needs `less`. Stylus needs `stylus`. The legacy Sass API was removed in Vite 7.

## `json`

- `json.namedExports` (default `true`): `import { version } from './package.json'`. Since 8.3 Vite warns on named imports from JSON in config files. Prefer the default import.
- `json.stringify` (default `'auto'`): emit `JSON.parse("...")` for JSON larger than 10 kB. `true` always does it and disables named exports.

## `define`

```ts
define: {
  __APP_VERSION__: JSON.stringify(process.env.npm_package_version),
  __DEV_TOOLS__: false,
  'globalThis.FEATURE_X': 'true',
}
```

- Values are inserted as code: strings must be `JSON.stringify`-ed, or they become identifiers.
- Replacement is static. Dynamic access (`obj[key]`) is not replaced. Each use gets its own copy, so object references are not shared (Vite 8).
- Add types: `declare const __APP_VERSION__: string` in a `.d.ts` file.
- Prefer `import.meta.env.VITE_*` for env values. Use `define` for computed constants.

## `worker`, `html`, `experimental`, `legacy`, `future`

- `worker.format`: `'iife'` (default) or `'es'`. Use `'es'` when workers use code splitting. `worker.plugins: () => PluginOption[]` must return new instances each call. `worker.rolldownOptions`.
- Workers: `new Worker(new URL('./w.ts', import.meta.url), { type: 'module' })`, or `import W from './w?worker'` (`?worker&inline`, `?worker&url`, `?sharedworker`).
- `html.cspNonce`: nonce placeholder added to generated tags. `html.additionalAssetSources` (since 8.1): `{ 'img': { srcAttributes: ['data-src'] }, 'my-el': { srcsetAttributes: ['srcset'] } }`.
- `experimental.renderBuiltUrl(filename, { type, hostId, hostType, ssr })`: return a URL string, `{ relative: true }` or `{ runtime: 'js expr' }`. `experimental.hmrPartialAccept`. `experimental.importGlobRestoreExtension`. `experimental.bundledDev`: full-bundle dev mode, highly experimental (CLI `--experimentalBundle`).
- `legacy.inconsistentCjsInterop`: restore pre-8 CJS default-import behaviour (temporary). `legacy.skipWebSocketTokenCheck`: insecure, avoid.
- `future: 'warn'` or `{ removeSsrLoadModule: 'warn', removePluginHookHandleHotUpdate: 'warn', ... }` warns about APIs planned for removal.

## CLI flags

`vite [root]` (dev), `vite build [root]`, `vite preview [root]`, `vite optimize` (deprecated: optimization runs automatically).

Common flags: `--host [host]`, `--port`, `--strictPort`, `--open [path]`, `--cors`, `--force`, `-m/--mode`, `-c/--config`, `--configLoader`, `--base`, `-l/--logLevel`, `--clearScreen`, `-d/--debug [feat]`, `-f/--filter`, `--profile [name]` (naming since 8.3).
Build flags: `--outDir`, `--assetsDir`, `--assetsInlineLimit`, `--sourcemap [output]`, `--minify [minifier]`, `--target`, `--manifest [name]`, `--ssrManifest [name]`, `--ssr [entry]`, `--emptyOutDir`, `-w/--watch`, `--app` (build all environments).

## JS API

```ts
import { createServer, build, preview, createBuilder, loadConfigFromFile, resolveConfig, mergeConfig } from 'vite'

const server = await createServer({ configFile: false, root: import.meta.dirname, server: { port: 1337 } })
await server.listen(); server.printUrls(); server.bindCLIShortcuts({ print: true })

await build({ root: './app', build: { outDir: 'out' } }) // throws BundleError: inspect err.errors[]
const previewServer = await preview({ preview: { port: 8080, open: true } })
```

`InlineConfig` adds `configFile` (`string | false`), `configLoader` and `forceOptimizeDeps`. Set `NODE_ENV` or `mode` explicitly when you call several APIs in one process.

## Sources
- https://vite.dev/config/
- https://vite.dev/config/shared-options
- https://vite.dev/config/server-options
- https://vite.dev/config/build-options
- https://vite.dev/config/dep-optimization-options
- https://vite.dev/guide/api-javascript
- https://github.com/vitejs/vite/blob/main/packages/vite/CHANGELOG.md

Verified against Vite 8.3.5 on 2026-12-02.
