# Vite decision guides

How to choose between the options the skill covers, with a default for each choice.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [How to use these guides](#how-to-use-these-guides)
- [Where an environment value belongs](#where-an-environment-value-belongs)
- [Env file, mode or NODE_ENV](#env-file-mode-or-node_env)
- [Minifier](#minifier)
- [Chunking](#chunking)
- [Browser target](#browser-target)
- [TypeScript, JSX and decorators](#typescript-jsx-and-decorators)
- [Path aliases](#path-aliases)
- [Dev server reachability](#dev-server-reachability)
- [Reaching a backend](#reaching-a-backend)
- [Static assets](#static-assets)
- [Library output](#library-output)
- [SSR dev loading](#ssr-dev-loading)
- [SSR build](#ssr-build)
- [SSR externals](#ssr-externals)
- [Plugin ordering and scope](#plugin-ordering-and-scope)
- [Hook filters](#hook-filters)
- [HMR hook](#hmr-hook)
- [Dependency pre-bundling](#dependency-pre-bundling)
- [Sources](#sources)

## How to use these guides

Each table is **Options**, **Choose when**, **Avoid when**, **Link**. The first row is the default; pick another only
when its "Choose when" holds. A framework preset or the framework's own documented setup wins over these defaults.

## Where an environment value belongs

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `import.meta.env.VITE_*` | The value is public and read in client code; read each key literally and convert the string | The value is a secret: every `VITE_` value is bundled into the source | [envPrefix](env-and-modes.md#envprefix-and-secret-exposure) |
| `loadEnv(mode, process.cwd(), '')` in the function form of the config | The config itself needs the value (port, proxy target, plugin option): `.env*` files load after the config is evaluated | The whole result is forwarded to the client | [loadEnv](env-and-modes.md#using-env-in-viteconfigts-loadenv) |
| `define` | A computed constant (version, build id) is replaced statically | The value is all of `process.env`: it leaks the whole environment into the bundle | [define](config.md#define) |
| `process.env` in server code | A server (SSR server, API route, serverless function) reads a secret at run time | Client code: Vite does not provide `process.env` there | [rules](env-and-modes.md#rules) |

## Env file, mode or NODE_ENV

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `.env` | Defaults shared by every mode that are safe to commit | Secrets or per-developer values | [env files](env-and-modes.md#env-files-and-priority) |
| `.env.[mode]` with `--mode <name>` | A build such as `staging` needs its own values: `vite build --mode staging` loads `.env.staging` | The build must flip `import.meta.env.DEV` or `PROD`: those follow `NODE_ENV`, not the mode | [modes](env-and-modes.md#modes-vs-node_env) |
| `.env.local` or `.env.[mode].local` | Values for one machine, kept out of git (add `*.local` to `.gitignore`) | Values the team or CI needs: git does not carry them | [env files](env-and-modes.md#env-files-and-priority) |
| A variable set in the shell (`VITE_KEY=1 vite build`) | CI overrides one value: variables set before Vite starts beat every file | Permanent defaults | [env files](env-and-modes.md#env-files-and-priority) |
| `NODE_ENV` set in the shell | A development-flavoured build: `NODE_ENV=development vite build` | Choosing env files: `NODE_ENV` does not select `.env.[mode]` | [modes](env-and-modes.md#modes-vs-node_env) |

## Minifier

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `build.minify: 'oxc'` (default for client builds) | The default case; nothing to install | A project depends on `terserOptions` | [minification](rolldown-and-oxc.md#minification) |
| `build.rolldownOptions.output.minify` object | Tuning Oxc: `compress.dropConsole`, `compress.dropDebugger`, `mangle` | You only switch minification on or off: `build.minify` is enough | [minification](rolldown-and-oxc.md#minification) |
| `build.minify: 'terser'` | Existing `terserOptions` must keep working; install `terser` | Nothing needs Terser: it adds a package for the same job | [config build](config.md#build) |
| `build.minify: 'esbuild'` | Never in new code: deprecated, and esbuild is an optional install | Always | [deprecations](deprecations.md#config-options) |
| `build.minify: false` | Reading unminified output; SSR builds already default to it | The output ships to browsers | [config build](config.md#build) |

## Chunking

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Automatic splitting (leave `output.codeSplitting` unset) | No measured loading or cache problem | A rarely changing library should keep its own long-lived chunk: automatic splitting ignores cache invalidation | [code splitting](rolldown-and-oxc.md#code-splitting-outputcodesplitting) |
| `build.rolldownOptions.output.codeSplitting.groups` | A stable vendor chunk or named chunks: `test` picks the modules, `name` names the chunk | A framework preset already manages chunks: follow its documentation | [code splitting](rolldown-and-oxc.md#code-splitting-outputcodesplitting) |
| Dynamic `import()` | A route or feature can load on demand | The code is needed for the first render | [bundle size](performance.md#bundle-size) |
| `output.codeSplitting: false` | One file per entry with dynamic imports inlined (replaces `inlineDynamicImports: true`) | Many routes: all code loads up front | [Rolldown output options](deprecations.md#rolldown-output-options-via-buildrolldownoptions) |
| `output.manualChunks` | Never in new code: the object form is removed and the function form is deprecated | Always | [Rolldown output options](deprecations.md#rolldown-output-options-via-buildrolldownoptions) |

## Browser target

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default `build.target` (`'baseline-widely-available'`: Chrome and Edge 111, Firefox 114, Safari 16.4) | The app runs on current browsers | A browser older than those must run the output | [targets](rolldown-and-oxc.md#targets) |
| Lower explicit `build.target` (minimum `es2015`) | An older browser needs lowered syntax | Missing APIs are the problem: the target lowers syntax and adds no polyfills | [targets](rolldown-and-oxc.md#targets) |
| `@vitejs/plugin-legacy` | Browsers without native ESM must run the app: it adds legacy chunks and polyfills | The target needs ES5 output: Vite 8 does not support it | [official plugins](plugins.md#official-plugins) |
| `build.target: 'esnext'` | Every runtime you ship to is known to support the syntax | Browsers of unknown age | [targets](rolldown-and-oxc.md#targets) |

## TypeScript, JSX and decorators

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| The `oxc` option (default) | TS and JSX transform; set `oxc.decorator.legacy: true` for tsconfig `experimentalDecorators` | The code uses native (TC39) decorators: Oxc does not lower them yet | [oxc option](rolldown-and-oxc.md#the-oxc-option-tsjsx-transform) |
| `@rolldown/plugin-babel` with the Babel decorators plugin | Native decorators must be lowered | Only legacy TS decorators are used: `oxc.decorator.legacy` is enough | [pitfalls](pitfalls.md#build-and-output) |
| `@rollup/plugin-swc` wrapped in `withFilter` | The project already runs an SWC pipeline | `@rolldown/plugin-babel` already runs in the project | [pitfalls](pitfalls.md#build-and-output) |
| `oxc: false` | Another plugin owns the TS and JSX transform | You only want different JSX or TS settings: configure `oxc` instead | [oxc option](rolldown-and-oxc.md#the-oxc-option-tsjsx-transform) |

## Path aliases

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `resolve.tsconfigPaths: true` | The aliases already live in tsconfig `paths` | The import sits in a `.less` file, or in a file the tsconfig `include` misses: `paths` does not apply there | [resolve](config.md#resolve) |
| `resolve.alias` | Aliases only Vite needs, or a RegExp `find` with a `$1` replacement | The replacement is a relative path: it is used as is, so give an absolute one | [resolve](config.md#resolve) |
| A plugin with `resolveId` and `enforce: 'pre'` | Resolution needs logic, for example per importer (replaces `alias[].customResolver`) | A static mapping fits `alias` | [deprecations](deprecations.md#config-options) |

## Dev server reachability

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default `server.host` (`localhost`) | Only this machine opens the page | A phone, container or VM must reach the server | [server](config.md#server) |
| `server.host: true` | A LAN device, container or VM must reach the server | The network is untrusted: it listens on all addresses, public ones included | [pitfalls](pitfalls.md#dev-server) |
| `server.allowedHosts: ['.example.com']` | A custom hostname (tunnel, reverse proxy) reaches the server: the entry covers the domain and its subdomains | You need every host: see the next row | [pitfalls](pitfalls.md#dev-server) |
| `server.allowedHosts: true` | The hostnames cannot be listed ahead of time and the machine sits on an isolated network | A machine whose browser visits other sites: any website can reach the server through DNS rebinding | [server](config.md#server) |

## Reaching a backend

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `server.proxy` | The frontend calls an API on another origin: the browser sees one origin, so CORS is not involved | The backend renders the HTML: use the manifest row | [server](config.md#server) |
| `server.cors` with an explicit `origin` | Another origin must call the dev server itself | `server.cors: true`: any website can request your source code | [pitfalls](pitfalls.md#dev-server) |
| `build.manifest: true` with `server.origin` | A backend (Rails, Laravel) serves the HTML and Vite supplies the assets: the manifest is `.vite/manifest.json` and `server.origin` sets the origin of generated asset URLs in dev | Vite serves the HTML itself (a plain SPA) | [SSR production build](library-and-ssr.md#ssr-production-build) |

## Static assets

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Import from source (`import url from './logo.png'`) | The file is used by code: it gets a hashed name and a resolved URL | The file is never referenced from source, or must keep its exact name | [shared options](config.md#shared-top-level-options) |
| `public/` directory | The file is never referenced from source (`robots.txt`), or must keep its exact name | The file is referenced from source: import it instead, and never write `/public/` in a URL | [pitfalls](pitfalls.md#dev-server) |
| `new URL('./logo.png', import.meta.url)` | The path is a static string next to the code | The URL string is dynamic, or the code runs under Vite SSR: the pattern does not work there | [shared options](config.md#shared-top-level-options) |
| `?raw`, `?url` or `?inline` suffix | `?raw` reads the content as a string; `?url` imports a type that Vite does not list as an asset; `?inline` forces inlining | A plain import already gives the URL | [shared options](config.md#shared-top-level-options) |

## Library output

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `build.lib.formats: ['es', 'cjs']` | A browser-oriented library is consumed through bundlers or Node; this is the default for several entries | A `<script>` tag consumer needs a global | [library mode](library-and-ssr.md#library-mode) |
| `['es', 'umd']` (default for one entry) | One entry must also load from a script tag | There are several entries: the defaults become `es` and `cjs` | [library mode](library-and-ssr.md#library-mode) |
| Another tool: tsdown when that skill is installed, or Rolldown directly | The library is not browser-oriented, or needs advanced build flows | A browser-oriented library: library mode covers it | [library mode](library-and-ssr.md#library-mode) |

## SSR dev loading

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `runner.import()` on `server.environments.ssr`, guarded by `isRunnableDevEnvironment` | New code: it is the documented modern replacement for `ssrLoadModule`, and the default `ssr` environment is runnable | The runtime cannot run Vite directly (Cloudflare Workers, for example): see the fetchable row | [module runner](environment-api.md#dev-server-environments-module-runner) |
| `server.ssrLoadModule` | An existing setup follows the SSR guide; it still works | New code: its removal is planned for a future major (`future.removeSsrLoadModule` warns) | [middleware mode](library-and-ssr.md#ssr-dev-server-middleware-mode) |
| `createFetchableDevEnvironment` with `dispatchFetch` | A custom environment for a runtime reached only through the Fetch API, such as Cloudflare Workers; the docs recommend it over a runnable environment where possible | The server entry must run inside the dev server's Node process | [module runner](environment-api.md#dev-server-environments-module-runner) |

## SSR build

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Two builds: `vite build --outDir dist/client` and `vite build --outDir dist/server --ssr <entry>` | One client bundle and one server bundle | More than two environments, or build order matters | [SSR production build](library-and-ssr.md#ssr-production-build) |
| `vite build --app` (or `builder: {}`) | Several environments (client, ssr, edge) build with one command | A client-only SPA | [build and createBuilder](environment-api.md#build-vite-build---app-createbuilder-buildapp) |
| `builder.buildApp` | You control the build order or build environments in parallel | The default order is enough | [build and createBuilder](environment-api.md#build-vite-build---app-createbuilder-buildapp) |

## SSR externals

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Default externalization | Dependencies are normal Node packages | A package ships untranspiled code or Vite-only imports such as CSS | [externals and targets](library-and-ssr.md#ssr-externals-and-targets) |
| `ssr.noExternal: ['pkg']` | A package must pass through Vite's pipeline | A plain Node package: bundling it adds work | [externals and targets](library-and-ssr.md#ssr-externals-and-targets) |
| `ssr.noExternal: true` | A single-file bundle for a runtime without Node built-ins: importing a built-in then throws | The target is Node and uses built-ins | [externals and targets](library-and-ssr.md#ssr-externals-and-targets) |
| `ssr.external: ['pkg']` | A linked monorepo package must load as a normal import: linked packages are not externalized by default | The linked package needs HMR | [pitfalls](pitfalls.md#dependencies-and-cjs) |

## Plugin ordering and scope

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| No `enforce` | No ordering need: the plugin runs after Vite core plugins and before Vite build plugins | It must see raw source or final output | [ordering](plugins.md#ordering-enforce-order-apply) |
| `enforce: 'pre'` or `'post'` | The whole plugin runs before Vite core plugins (`pre`) or after Vite build plugins (`post`) | Only one hook needs reordering: use that hook's `order` | [ordering](plugins.md#ordering-enforce-order-apply) |
| Per-hook `order: 'pre'` or `'post'` | One hook must run before or after the same hook of other plugins | The whole plugin needs the position | [ordering](plugins.md#ordering-enforce-order-apply) |
| `apply: 'serve'` or `'build'` (or a function) | The plugin makes sense in dev only or build only | The question is which environment: use `applyToEnvironment` | [ordering](plugins.md#ordering-enforce-order-apply) |
| `applyToEnvironment(env)` | The plugin runs in some environments only, for example the client | The plugin has no environment concerns | [environment-aware plugins](environment-api.md#environment-aware-plugins) |

## Hook filters

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Object-form hook with `filter` | New plugin: Rolldown skips the JS call for modules that do not match | The plugin must run on Vite older than 6.3: the handler runs for every file there, so repeat the check inside it | [hook filters](plugins.md#hook-filters) |
| `withFilter(plugin, { transform: { id } })` | A plugin you do not own has no filters | You own the plugin: add the filter in its hooks | [helpers](rolldown-and-oxc.md#helpers-exported-by-vite) |
| A check inside the handler | The test needs data a filter cannot express | A filter on `id`, `code` or `moduleType` can do it: every module crosses into JS otherwise | [performance plugins](performance.md#plugins) |

## HMR hook

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| `hotUpdate` | Update logic differs per environment (client versus SSR), or the plugin handles create and delete events: it runs once per environment with that environment's modules | The update logic never differs by environment and an existing `handleHotUpdate` works | [environment-aware plugins](environment-api.md#environment-aware-plugins) |
| `handleHotUpdate` | An existing plugin that does not tell environments apart: Vite does not yet recommend moving away | A new plugin: one call receives modules mixed from client and SSR | [future flags](environment-api.md#migrating-server-apis-future-flags) |

## Dependency pre-bundling

| Options | Choose when | Avoid when | Link |
|---|---|---|---|
| Automatic discovery | Dependencies are bare imports in source | A plugin transform adds imports that the source scan cannot see: the server re-bundles right after start | [optimizeDeps](config.md#optimizedeps) |
| `optimizeDeps.include` | A dependency is CommonJS or large (many internal modules), a linked package is not exported as ESM, or a plugin adds the import | The dependency is small and already ESM | [pitfalls](pitfalls.md#dependencies-and-cjs) |
| `optimizeDeps.exclude` | The dependency is small and already valid ESM: the browser loads it directly | The dependency is CommonJS | [optimizeDeps](config.md#optimizedeps) |

## Sources

- https://vite.dev/config/
- https://vite.dev/config/shared-options
- https://vite.dev/config/server-options
- https://vite.dev/config/build-options
- https://vite.dev/config/ssr-options
- https://vite.dev/guide/env-and-mode
- https://vite.dev/guide/build
- https://vite.dev/guide/assets
- https://vite.dev/guide/ssr
- https://vite.dev/guide/backend-integration
- https://vite.dev/guide/dep-pre-bundling
- https://vite.dev/guide/migration
- https://vite.dev/guide/api-plugin
- https://vite.dev/guide/api-environment
- https://vite.dev/guide/api-environment-plugins
- https://vite.dev/guide/api-environment-frameworks
- https://vite.dev/changes/
- https://vite.dev/changes/hotupdate-hook
- https://vite.dev/changes/ssr-using-modulerunner
- https://rolldown.rs/apis/plugin-api/hook-filters
- https://rolldown.rs/in-depth/manual-code-splitting
- https://rolldown.rs/reference/OutputOptions.codeSplitting
- https://rolldown.rs/reference/Function.withFilter
- https://oxc.rs/docs/guide/usage/transformer/typescript

Verified against Vite 8.3.5 on 2026-12-03.
