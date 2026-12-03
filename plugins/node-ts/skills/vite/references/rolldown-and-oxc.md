# Rolldown and Oxc in Vite 8

Scope: the bundler (`build.rolldownOptions`, `optimizeDeps.rolldownOptions`, `worker.rolldownOptions`), the `oxc` transform option, minification, and how esbuild and Rollup settings map to them. Vite 8.3.5 ships Rolldown `~1.2.14`.

Applies to: Vite 8.x up to 8.3.5

## Contents

- [What runs where](#what-runs-where)
- [`build.rolldownOptions` (common keys)](#buildrolldownoptions-common-keys)
- [Code splitting (`output.codeSplitting`)](#code-splitting-outputcodesplitting)
- [The `oxc` option (TS/JSX transform)](#the-oxc-option-tsjsx-transform)
- [Minification](#minification)
- [Targets](#targets)
- [esbuild to Oxc/Rolldown mapping](#esbuild-to-oxcrolldown-mapping)
- [Rollup to Rolldown differences](#rollup-to-rolldown-differences)
- [Helpers exported by `vite`](#helpers-exported-by-vite)
- [Sources](#sources)

## What runs where

| Task | Vite 8 tool | Vite 7 tool |
|---|---|---|
| TS/JSX transform (dev + build) | Oxc (`oxc` option) | esbuild (`esbuild` option) |
| Dep pre-bundling (dev) | Rolldown (`optimizeDeps.rolldownOptions`) | esbuild (`optimizeDeps.esbuildOptions`) |
| Production bundle | Rolldown (`build.rolldownOptions`) | Rollup (`build.rollupOptions`) |
| JS minify | Oxc minifier (`build.minify: 'oxc'`) | esbuild |
| CSS minify | Lightning CSS (`build.cssMinify: 'lightningcss'`) | esbuild |
| CJS handling | Rolldown built-in (`build.commonjsOptions` is a no-op) | `@rollup/plugin-commonjs` |

`esbuild` is an optional peer. Install it only for `build.minify: 'esbuild'`, `build.cssMinify: 'esbuild'`, `transformWithEsbuild`, or a plugin that needs it.
Detect Rolldown in a plugin: `this.meta.rolldownVersion` (defined only in Vite 8+).

## `build.rolldownOptions` (common keys)

```ts
build: {
  rolldownOptions: {
    input: { main: 'index.html', admin: 'admin/index.html' }, // or top-level `input` (since 8.2)
    external: ['fsevents', /^node:/],
    platform: 'browser',                 // 'node' | 'browser' | 'neutral'
    treeshake: { moduleSideEffects: ['./src/polyfills.ts'] },
    moduleTypes: { '.glsl': 'text' },    // js | jsx | ts | tsx | json | text | base64 | dataurl | binary | empty
    transform: { dropLabels: ['DEBUG'], inject: { $: 'jquery' } },
    checks: { circularDependency: true, pluginTimings: false },
    onLog(level, log, handler) { if (log.code === 'CIRCULAR_DEPENDENCY') return; handler(level, log) },
    output: {
      entryFileNames: 'js/[name]-[hash].js',
      chunkFileNames: 'js/[name]-[hash].js',
      assetFileNames: 'assets/[name]-[hash][extname]',
      codeSplitting: { /* see below */ },
      minify: { compress: { dropConsole: true } }, // overrides details of build.minify ('oxc')
      comments: { legal: true, annotation: true, jsdoc: false },
      banner: '/*! my banner */',
      intro: '', outro: '',
      keepNames: false,
      strictExecutionOrder: false,
      sourcemapIgnoreList: true,
    },
  },
}
```

- The top-level `tsconfig` option (since 8.3) replaces Rolldown's deprecated `resolve.tsconfigFilename`.
- `output.format` supports `es`, `cjs`, `iife`, `umd`. `system` and `amd` are not supported.
- `output.preserveModules` and `preserveModulesRoot` are available for unbundled output.
- Use `onLog`. `onwarn` is deprecated in Rolldown.

## Code splitting (`output.codeSplitting`)

Replaces `manualChunks` (the object form is removed, the function form is deprecated), `advancedChunks` (deprecated alias) and `inlineDynamicImports` (use `codeSplitting: false`).

```ts
output: {
  codeSplitting: {
    minSize: 20_000,                       // global fallbacks for groups
    groups: [
      { name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/, priority: 20 },
      { name: 'vendor', test: /node_modules/, priority: 10, minShareCount: 1 },
      { name: (id) => (id.includes('/src/locales/') ? 'locales' : null) },
    ],
  },
}
```

| Group field | Meaning |
|---|---|
| `name` | Chunk name (replaces `[name]`) or `(moduleId, ctx) => string \| null`. |
| `test` | String, RegExp or `(id) => boolean`. Which modules join the group. |
| `priority` | Higher wins when a module matches several groups. |
| `minSize` / `maxSize` | Bytes. `maxSize` splits large groups. |
| `minShareCount` | The module must be imported by at least N chunks. |
| `minModuleSize` / `maxModuleSize` | Per-module size filters. |
| `includeDependenciesRecursively` | Pull in a module's dependencies too. |
| `entriesAware` | Split by which entries use the module. |
| `debugName` | Label in the timing report (use it when `name` is a function). |

- `codeSplitting: false`: one file per entry, with dynamic imports inlined.
- `codeSplitting.experimentalInlineCommonChunks: { maxSize }`: experimental. Requires `format: 'es'` and `preserveEntrySignatures: false`.
- Frameworks often manage chunking. Follow their docs before overriding.

## The `oxc` option (TS/JSX transform)

`oxc: OxcOptions | false`. Applies to `.ts`, `.tsx`, `.jsx`, `.mts`, `.cts` by default.

```ts
oxc: {
  include: /\.(m?[jt]s|[jt]sx)$/,
  exclude: [],
  jsx: { runtime: 'automatic', importSource: 'preact' },  // or 'preserve'
  jsxInject: `import { h, Fragment } from 'preact'`,     // for runtime: 'classic'
  jsxRefreshInclude: /\.tsx$/, jsxRefreshExclude: /node_modules/,
  typescript: { onlyRemoveTypeImports: false, allowNamespaces: true, optimizeConstEnums: false },
  decorator: { legacy: true, emitDecoratorMetadata: false },  // legacy = TS experimentalDecorators
  assumptions: { setPublicClassFields: true },
  define: { __BUILD__: '"1"' },                             // string values only (code)
  plugins: { styledComponents: {} },
}
```

`OxcOptions` excludes `cwd`, `sourceType`, `lang`, `sourcemap`, `helpers`, `inject`, `tsconfig` and `inputMap`, which Vite controls.

| JsxOptions | Default |
|---|---|
| `runtime` | `'automatic'` (`'classic'` uses `pragma` / `pragmaFrag`) |
| `importSource` | `'react'` |
| `pragma` / `pragmaFrag` | `'React.createElement'` / `'React.Fragment'` |
| `development` | `false` (Vite sets it in dev) |
| `pure` | `true` |
| `refresh` | `false` (framework plugins enable it) |

Limitations:
- Oxc does **not** lower native (TC39 2023-11) decorators. Use `@rolldown/plugin-babel` with `@babel/plugin-proposal-decorators`, or `@rollup/plugin-swc` wrapped in `withFilter`.
- `esbuild.supported` has no Oxc equivalent.
- `esbuild.banner` / `footer`: use `output.banner` / `output.footer` or a `transform` plugin.
- Use `transformWithOxc(code, filename, options)` from `vite` in plugins. `transformWithEsbuild` is deprecated.

## Minification

JS (`build.minify`): `'oxc'` (default for client), `'terser'` (install `terser`, use `build.terserOptions`), `'esbuild'` (deprecated, install `esbuild`), `false`. SSR builds are not minified by default.

Fine-tune Oxc minify with `build.rolldownOptions.output.minify`:

```ts
output: {
  minify: {
    compress: { dropConsole: true, dropDebugger: true, dropLabels: ['DEV'], target: 'es2022' },
    mangle: { toplevel: true, keepNames: false, reserved: ['$super'] },
    codegen: { removeWhitespace: true },
  },
}
```

- `output.minify: 'dce-only'` removes dead code without mangling or compressing.
- esbuild property mangling (`mangleProps`, `reserveProps`, `mangleQuoted`, `mangleCache`) is not supported by Vite's migration path. Do not rely on it.

CSS (`build.cssMinify`): `'lightningcss'` is the default and may produce slightly larger output than esbuild did. `build.cssTarget` sets a separate CSS target.

## Targets

- `build.target` default: `'baseline-widely-available'` (Chrome 111, Edge 111, Firefox 114, Safari 16.4). Minimum is `es2015`. This is syntax lowering only. Use `@vitejs/plugin-legacy` for polyfills and legacy chunks. Transforming to ES5 is not supported in Vite 8.
- Passing two versions of the same browser (`['chrome100', 'chrome110']`) is an error.
- Oxc lowering follows `build.target` in builds. You rarely need `oxc.target`.

## esbuild to Oxc/Rolldown mapping

Vite converts these automatically and warns. Rewrite them by hand.

| Old (Vite <= 7) | Vite 8 |
|---|---|
| `esbuild` | `oxc` |
| `esbuild.jsx: 'automatic'` + `jsxImportSource` | `oxc.jsx: { runtime: 'automatic', importSource }` |
| `esbuild.jsx: 'transform'` + `jsxFactory`/`jsxFragment` | `oxc.jsx: { runtime: 'classic', pragma, pragmaFrag }` |
| `esbuild.jsxDev` / `jsxSideEffects` | `oxc.jsx.development` / `oxc.jsx.pure` |
| `esbuild.jsxInject`, `include`, `exclude`, `define` | same key under `oxc` |
| `esbuild.drop: ['console', 'debugger']` | `build.rolldownOptions.output.minify.compress.dropConsole` / `dropDebugger` |
| `esbuild.minifyIdentifiers` / `minifySyntax` / `minifyWhitespace` | `output.minify.mangle` / `compress` / `codegen.removeWhitespace` |
| `esbuild.legalComments` | `output.comments.legal` |
| `optimizeDeps.esbuildOptions` | `optimizeDeps.rolldownOptions` |
| `…esbuildOptions.define` | `…rolldownOptions.transform.define` |
| `…esbuildOptions.loader` | `…rolldownOptions.moduleTypes` |
| `…esbuildOptions.plugins` | `…rolldownOptions.plugins` (Rolldown/Vite plugins) |
| `…esbuildOptions.mainFields` / `conditions` / `resolveExtensions` | `…rolldownOptions.resolve.mainFields` / `conditionNames` / `extensions` |
| `…esbuildOptions.preserveSymlinks` | `…rolldownOptions.resolve.symlinks` (inverted) |
| `…esbuildOptions.keepNames` / `minify` / `treeShaking` / `platform` | `output.keepNames` / `output.minify` / `treeshake` / `platform` |

Check the conversion: log `config.oxc` and `config.optimizeDeps.rolldownOptions` in a `configResolved` hook.

## Rollup to Rolldown differences

| Topic | Vite 8 behaviour |
|---|---|
| Option name | `build.rollupOptions` / `worker.rollupOptions` are deprecated aliases of `rolldownOptions`. |
| `manualChunks` | Object form removed. Function form deprecated. Use `codeSplitting.groups`. |
| `build.rollupOptions.watch.chokidar` | Removed. Use `build.rolldownOptions.watch.watcher`. |
| `build.commonjsOptions` | No-op. |
| CJS `default` import | `module.exports` if the importer is `.mjs`/`.mts`, the nearest package.json has `"type": "module"`, or `__esModule` is not set. Otherwise `module.exports.default`. Same in dev and build. Temporary escape hatch: `legacy.inconsistentCjsInterop: true`. |
| `require()` of externals | Kept as `require`. Use `esmExternalRequirePlugin({ external: ['react', /^node:/] })` from `vite` to convert to `import`. |
| `import.meta.url` in UMD/IIFE | No longer polyfilled (becomes `undefined`). Use `define` + `output.intro`. |
| Parallel hooks | Run sequentially. |
| `bundle` object in `generateBundle` | No `bundle[x] = …` assignment (use `this.emitFile`). Not shared across hooks. `structuredClone({ ...bundle })`. |
| Unsupported hooks | `shouldTransformCachedModule` (no-op), `resolveImportMeta`, `renderDynamicImport`, `resolveFileUrl`. |
| Comments | Stripped before `renderChunk`. |
| Errors | `build()` rejects with `BundleError`. Read `err.errors[]`. |
| Globs | Extglobs are not supported in patterns. |

## Helpers exported by `vite`

`withFilter(plugin, { transform: { id, code } })` (adds hook filters to a third-party plugin), `esmExternalRequirePlugin`, `transformWithOxc`, `parse` / `parseSync` (replace `parseAst` / `parseAstAsync`), `minify` / `minifySync`, `rolldownVersion`, the `Rolldown` type namespace.

## Sources
- https://vite.dev/guide/migration
- https://vite.dev/config/build-options
- https://vite.dev/config/shared-options#oxc
- https://rolldown.rs/reference/
- https://rolldown.rs/in-depth/manual-code-splitting
- https://oxc.rs/docs/guide/usage/transformer

Verified against Vite 8.3.5 on 2026-12-02.
