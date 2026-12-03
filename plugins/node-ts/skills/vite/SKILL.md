---
name: vite
description: Configure, debug and extend Vite 8 (Rolldown bundler, Oxc transformer/minifier). Use when writing or fixing vite.config.ts / vite.config.js, running or tuning the Vite dev server (proxy, HMR, host, allowedHosts, server.fs), building apps or libraries with Vite (build.lib, build.rolldownOptions, codeSplitting, minify), migrating esbuild/rollupOptions settings to oxc/rolldownOptions, writing Vite plugins (hooks, enforce, apply, hook filters, virtual modules), handling .env files, import.meta.env, loadEnv, modes and envPrefix, SSR builds and middleware mode, and the Environment API (environments, configEnvironment, hotUpdate, createBuilder).
---

# Vite

Write correct Vite 8 configuration, plugins and build setups, using Rolldown and Oxc options instead of the removed or deprecated esbuild and Rollup ones.

Requires Vite >= 8.3.5. Coverage ends at 8.3.5. If the project is older, check the `since` markers. If it is newer, verify against the current docs at https://vite.dev.

Vite 8 baseline: Rolldown bundles both the dev dependency optimizer and the production build. Oxc transforms TS/JSX and minifies JS. Lightning CSS minifies CSS. esbuild is now an optional peer dependency. Node `^20.19.0 || >=22.12.0`.

## When to use

- Creating or editing `vite.config.ts` (or `.js`, `.mjs`, `.mts`, `.cjs`, `.cts`).
- Dev server problems: ports, proxy, CORS, `allowedHosts`, HMR behind Docker or a proxy, `server.fs` 403s, slow cold start.
- Production build tuning: `build.target`, chunking (`output.codeSplitting`), minifiers, sourcemaps, manifest, `base`.
- Library builds (`build.lib`), SSR builds, middleware mode, externalizing dependencies.
- Writing or reviewing a Vite plugin, or porting a Rollup or esbuild plugin.
- `.env` files, `import.meta.env`, `loadEnv`, `--mode`, keeping secrets out of the client bundle.
- Upgrading from Vite 5, 6 or 7 or from `rolldown-vite`. Replacing `esbuild`, `rollupOptions` and `manualChunks`.
- Multi-environment setups (client + SSR + edge) with the Environment API.

Not for: Vitest config (see the `vitest` skill), bundling a Node library with no browser target (see the `tsdown` skill), lint rules (see the `oxlint` skill), tsconfig details (see the `typescript` skill).

## Workflow

1. **Find the version.** Read `vite` in `package.json` or the lockfile. Below 8.0, many option names here do not exist. Below 8.3.5, check each `since` marker. Check for `@vitejs/plugin-*` packages and framework presets.
2. **Write or edit config.** Read [`references/config.md`](references/config.md) for `defineConfig`, conditional config and every top-level, `server`, `preview`, `build`, `resolve`, `optimizeDeps`, `css`, `json` and `define` option. Start from `assets/vite.config.ts` for an app.
3. **Bundler or transformer options** (chunking, minify, JSX, decorators, `define`, targets, migrating `esbuild` or `rollupOptions` settings): read [`references/rolldown-and-oxc.md`](references/rolldown-and-oxc.md).
4. **Env variables or modes:** read [`references/env-and-modes.md`](references/env-and-modes.md) before touching `.env*`, `envPrefix`, `loadEnv` or `import.meta.env`. Check that no secret ends up with a `VITE_` prefix.
5. **Library or SSR build:** read [`references/library-and-ssr.md`](references/library-and-ssr.md). Start from `assets/vite.lib.config.ts` for a library.
6. **Plugin work:** read [`references/plugins.md`](references/plugins.md). Use hook filters and `moduleType`. Use `this.environment`, not `options.ssr`, in new code.
7. **Multiple runtimes or framework-level work:** read [`references/environment-api.md`](references/environment-api.md).
8. **Slow dev server or build:** read [`references/performance.md`](references/performance.md).
9. **Error or odd behaviour:** check [`references/pitfalls.md`](references/pitfalls.md) first.
10. **Before finishing:** check every option you wrote against [`references/deprecations.md`](references/deprecations.md). Never emit deprecated or removed options (`esbuild`, `build.rollupOptions`, `manualChunks` object form, `optimizeDeps.esbuildOptions`, `server.hmr.port`, and others).
11. **Verify:** run `vite build` (or `vite build --mode <m>`) and `vite preview`, or start `vite` and load the page. For type errors in config, check the names against `node_modules/vite/dist/node/index.d.ts`.

## Reference index

| File | Read when |
|---|---|
| [`references/config.md`](references/config.md) | Writing any config option: shape, conditional config, resolve, server, preview, build, optimizeDeps, css, json, define, worker, html |
| [`references/rolldown-and-oxc.md`](references/rolldown-and-oxc.md) | `build.rolldownOptions`, `output.codeSplitting`, the `oxc` option, minify, targets, esbuild/Rollup to Rolldown/Oxc mapping |
| [`references/plugins.md`](references/plugins.md) | Writing or reviewing a plugin: hooks, order, `enforce`, `apply`, filters, virtual modules, HMR events, official plugins |
| [`references/environment-api.md`](references/environment-api.md) | `environments`, `consumer`, `configEnvironment`, `hotUpdate`, `applyToEnvironment`, `createBuilder`, `vite build --app`, module runner |
| [`references/library-and-ssr.md`](references/library-and-ssr.md) | `build.lib`, package.json exports, SSR dev (middleware mode), `--ssr` builds, ssrManifest, `ssr.noExternal` / `resolve.noExternal` |
| [`references/env-and-modes.md`](references/env-and-modes.md) | `.env*` files, modes vs `NODE_ENV`, `import.meta.env`, `loadEnv`, `envPrefix`, typing env, secret exposure |
| [`references/performance.md`](references/performance.md) | Slow cold start, slow HMR, slow builds, big bundles, profiling |
| [`references/pitfalls.md`](references/pitfalls.md) | A confusing error or behaviour: cause and fix |
| [`references/deprecations.md`](references/deprecations.md) | Before emitting config or plugin code: deprecated or removed options and their replacements |
| [`references/decision-guides.md`](references/decision-guides.md) | Choosing between options: env value or file, minifier, chunking, browser target, decorators, aliases, dev-server host, backend, static assets, library formats, SSR loading, build and externals, plugin ordering, hook filters, HMR hook, `optimizeDeps` |

## Assets

| File | What it is | How to use |
|---|---|---|
| `assets/vite.config.ts` | Commented SPA config: env-aware function form, alias, proxy, `allowedHosts`, build target, `codeSplitting` vendor group, `oxc` define | Copy to the project root as `vite.config.ts`. Delete what you do not need. Add the framework plugin. |
| `assets/vite.lib.config.ts` | Commented library-mode config: multiple entries, ES + CJS output, externalized deps from package.json, CSS file name | Copy as `vite.config.ts`. Set the entries. Align the `package.json` `exports` with the output names (see the comment block). Generate `.d.ts` separately (`tsc --emitDeclarationOnly` or a plugin). |

## Worked examples

**1. "Proxy `/api` to localhost:3000 and make the dev server reachable from my phone."**
Expected: Add `server: { host: true, proxy: { '/api': { target: 'http://localhost:3000', changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, '') } } }`. If you reach it through a custom hostname, add that name to `server.allowedHosts`. Never use `allowedHosts: true` without warning about DNS rebinding.

**2. "After upgrading to Vite 8, my config with `esbuild: { drop: ['console'] }` and `build.rollupOptions.output.manualChunks: { vendor: ['react'] }` no longer works."**
Expected: Replace the drop with `build.rolldownOptions.output.minify: { compress: { dropConsole: true } }`. Replace the chunking with `build.rolldownOptions.output.codeSplitting: { groups: [{ name: 'vendor', test: /node_modules[\\/]react/ }] }`. Rename `rollupOptions` to `rolldownOptions`. Explain that the object form of `manualChunks` was removed. See `rolldown-and-oxc.md`.

**3. "Read `API_URL` from `.env` inside vite.config.ts and expose it to the client as `__API_URL__`."**
Expected: Use the function form: `defineConfig(({ mode }) => { const env = loadEnv(mode, process.cwd(), ''); return { define: { __API_URL__: JSON.stringify(env.API_URL) } } })`. Declare `declare const __API_URL__: string` in a `.d.ts` file. Warn that the value is inlined into the public bundle. Suggest the `VITE_API_URL` prefix if exposing it is intended.
