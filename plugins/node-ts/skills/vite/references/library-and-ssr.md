# Library mode and SSR

Scope: `build.lib` (browser-oriented libraries), externalizing dependencies, and server-side rendering in dev (middleware mode) and production builds with Vite 8.3.5.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Library mode](#library-mode)
- [Externalizing dependencies (library)](#externalizing-dependencies-library)
- [package.json for a library](#packagejson-for-a-library)
- [Types and CSS in libraries](#types-and-css-in-libraries)
- [SSR: project layout](#ssr-project-layout)
- [SSR dev server (middleware mode)](#ssr-dev-server-middleware-mode)
- [SSR production build](#ssr-production-build)
- [SSR externals and targets](#ssr-externals-and-targets)
- [SSR in plugins and app code](#ssr-in-plugins-and-app-code)
- [Sources](#sources)

## Library mode

```ts
import { resolve } from 'node:path'
import { defineConfig } from 'vite'

export default defineConfig({
  build: {
    lib: {
      entry: resolve(import.meta.dirname, 'src/index.ts'), // string | string[] | Record<name, path>
      name: 'MyLib',              // global name; required for 'umd' and 'iife'
      fileName: 'my-lib',         // or (format, entryName) => `${entryName}.${format}.js`
      formats: ['es', 'cjs'],     // 'es' | 'cjs' | 'umd' | 'iife'
      cssFileName: 'style',       // name of the extracted CSS
    },
    rolldownOptions: {
      external: ['vue', /^vue\//],
      output: { globals: { vue: 'Vue' } }, // only for umd/iife
    },
  },
})
```

| Fact | Detail |
|---|---|
| Default formats | Single entry: `['es', 'umd']`. Multiple entries: `['es', 'cjs']`. `umd` and `iife` cannot have multiple entries. |
| `entry` | Optional since 8.2. Falls back to the top-level `input`. |
| File extensions | With `"type": "module"`: `.js` (es) and `.cjs` (cjs/umd). Without it: `.mjs` (es) and `.js` (cjs). |
| `fileName` default | `package.json` `name`. |
| `cssFileName` default | `fileName` if it is a string, else the package name. |
| `import.meta.env.*` | Statically replaced. `process.env.*` is **not**. Add `define: { 'process.env.NODE_ENV': JSON.stringify('production') }` for browser libs that reference it. |
| `build.modulePreload` | Does not apply to library mode. |
| `publicDir` | Still copied. Set `copyPublicDir: false` for libraries. |
| `import.meta.url` | Undefined in UMD/IIFE output in Vite 8 (not polyfilled). |

When to use something else: Node-only packages, many unbundled files with declaration bundling, or dual ESM/CJS with exact `exports` control. See the `tsdown` skill (or Rolldown directly).

## Externalizing dependencies (library)

Vite does not externalize `dependencies` automatically in library mode. Do it yourself:

```ts
import pkg from './package.json' with { type: 'json' }

const deps = [...Object.keys(pkg.dependencies ?? {}), ...Object.keys(pkg.peerDependencies ?? {})]
const external = (id: string) => deps.some((d) => id === d || id.startsWith(`${d}/`)) || id.startsWith('node:')
```

Pass `external` to `build.rolldownOptions.external`. Keep `devDependencies` bundled only if they are used at runtime.

## package.json for a library

Single entry (es + umd):

```json
{
  "name": "my-lib",
  "type": "module",
  "files": ["dist"],
  "main": "./dist/my-lib.umd.cjs",
  "module": "./dist/my-lib.js",
  "types": "./dist/index.d.ts",
  "exports": {
    ".": {
      "types": "./dist/index.d.ts",
      "import": "./dist/my-lib.js",
      "require": "./dist/my-lib.umd.cjs"
    },
    "./style.css": "./dist/my-lib.css"
  },
  "sideEffects": ["**/*.css"]
}
```

Multiple entries: add one `exports` subpath per entry (`"./secondary": { "import": "./dist/secondary.js", "require": "./dist/secondary.cjs" }`).

## Types and CSS in libraries

- Vite does not emit `.d.ts`. Run `tsc -p tsconfig.build.json --emitDeclarationOnly` or use a declaration plugin (e.g. `vite-plugin-dts` or `unplugin-dts`).
- Imported CSS is extracted into one file next to the JS. Consumers import it explicitly (`import 'my-lib/style.css'`). Use `?inline` imports to inject CSS from JS instead.
- Assets are inlined as base64 in library mode regardless of `assetsInlineLimit` (to keep the output self-contained).

## SSR: project layout

```
index.html            # contains <!--ssr-outlet--> and <script type="module" src="/src/entry-client.ts">
server.js             # Node server (express, hono, fastify...)
src/main.ts           # universal app code
src/entry-client.ts   # hydrate/mount
src/entry-server.ts   # export function render(url) using the framework SSR API
```

## SSR dev server (middleware mode)

```js
import fs from 'node:fs'
import path from 'node:path'
import express from 'express'
import { createServer as createViteServer } from 'vite'

const app = express()
const vite = await createViteServer({ server: { middlewareMode: true }, appType: 'custom' })
app.use(vite.middlewares) // same reference after Vite restarts

app.use('*all', async (req, res, next) => {
  const url = req.originalUrl
  try {
    let template = fs.readFileSync(path.resolve(import.meta.dirname, 'index.html'), 'utf-8')
    template = await vite.transformIndexHtml(url, template)            // HMR client + plugin transforms
    const { render } = await vite.ssrLoadModule('/src/entry-server.ts') // or environments.ssr.runner.import
    const appHtml = await render(url)
    res.status(200).set({ 'Content-Type': 'text/html' }).end(template.replace('<!--ssr-outlet-->', () => appHtml))
  } catch (e) {
    vite.ssrFixStacktrace(e)
    next(e)
  }
})
app.listen(5173)
```

- `appType: 'custom'` disables Vite's own HTML and SPA fallback middleware.
- `server.middlewareMode: { server: httpServer }` lets Vite share the parent server for HMR WebSockets.
- Newer style: `const env = vite.environments.ssr; if (isRunnableDevEnvironment(env)) await env.runner.import(...)` (see `environment-api.md`).

## SSR production build

```json
{
  "scripts": {
    "build:client": "vite build --outDir dist/client --ssrManifest",
    "build:server": "vite build --outDir dist/server --ssr src/entry-server.ts"
  }
}
```

- `--ssr <entry>` (or `build.ssr: 'src/entry-server.ts'`) builds for the server: no minify, deps externalized, `import.meta.env.SSR === true`.
- `--ssrManifest` writes `dist/client/.vite/ssr-manifest.json` (module id → chunks/assets) for preload links.
- `build.manifest: true` writes `.vite/manifest.json` for backend integrations that render their own HTML.
- In production, `server.js` imports `./dist/server/entry-server.js`, reads `dist/client/index.html`, and serves `dist/client` statically (e.g. `sirv`, `express.static`) instead of using Vite middlewares.
- Environment-API style: define `environments.client` / `environments.ssr` build options and run `vite build --app` (or set `builder: {}`).
- `isSsrBuild` in `ConfigEnv` tells the config function which build is running.

## SSR externals and targets

| Option | Meaning |
|---|---|
| `ssr.external: string[] \| true` / `resolve.external` (env) | Keep these as runtime `import`/`require`. Deps in `node_modules` are externalized by default. Linked (monorepo) deps are not. |
| `ssr.noExternal: string \| RegExp \| (string\|RegExp)[] \| true` / `resolve.noExternal` (env) | Bundle these through Vite's pipeline (packages shipping CSS, untranspiled code, or Vite-specific imports). `true` bundles everything and errors on Node built-ins, which suits edge or webworker runtimes. |
| `ssr.target: 'node' \| 'webworker'` | `webworker` uses `browser` fields. To be removed in a future major. Prefer an environment with suitable `resolve.conditions`. |
| `ssr.resolve.conditions` / `externalConditions` | Conditions for bundled vs externalized imports. `externalConditions` defaults to `['node', 'module-sync']`. |
| `ssr.optimizeDeps` | Pre-bundle no-external CJS deps for SSR. |

## SSR in plugins and app code

- App code: `if (import.meta.env.SSR) { ... }` is statically replaced, so the branch is tree-shaken from the client.
- Plugins (legacy): `transform(code, id, options) { if (options?.ssr) ... }`. Preferred: `this.environment.config.consumer === 'server'`.
- `server.ssrTransform`, `ssrLoadModule`, `ssrFixStacktrace` and `ssrRewriteStacktrace` stay available on `ViteDevServer`.

## Sources
- https://vite.dev/guide/build#library-mode
- https://vite.dev/guide/ssr
- https://vite.dev/config/ssr-options
- https://vite.dev/guide/backend-integration
- https://vite.dev/guide/api-environment-frameworks

Verified against Vite 8.3.5 on 2026-12-02.
