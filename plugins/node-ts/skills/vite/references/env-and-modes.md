# Env variables and modes

Scope: `import.meta.env`, `.env*` files, modes vs `NODE_ENV`, `loadEnv` in config, `envPrefix`/`envDir`, typing, HTML replacement, and keeping secrets out of client bundles (Vite 8.3.5).

Applies to: Vite 8.x up to 8.3.5

## Contents

- [Built-in constants](#built-in-constants)
- [`.env` files and priority](#env-files-and-priority)
- [Modes vs `NODE_ENV`](#modes-vs-node_env)
- [`envPrefix` and secret exposure](#envprefix-and-secret-exposure)
- [Using env in `vite.config.ts` (`loadEnv`)](#using-env-in-viteconfigts-loadenv)
- [TypeScript typing](#typescript-typing)
- [HTML replacement](#html-replacement)
- [Rules](#rules)
- [Sources](#sources)

## Built-in constants

| Key | Type | Value |
|---|---|---|
| `import.meta.env.MODE` | string | Current mode |
| `import.meta.env.BASE_URL` | string | `base` option |
| `import.meta.env.PROD` | boolean | `NODE_ENV === 'production'` |
| `import.meta.env.DEV` | boolean | `!PROD` |
| `import.meta.env.SSR` | boolean | Running in a server environment |

- All are statically replaced in builds, so `if (import.meta.env.DEV) {…}` is tree-shaken.
- Access them literally. `import.meta.env['BASE_URL']`, `const e = import.meta.env; e.X` and `import.meta.env[key]` are not replaced in builds.
- User variables are always **strings**. Convert them: `Number(import.meta.env.VITE_PORT)`, `import.meta.env.VITE_FLAG === 'true'`.

## `.env` files and priority

Loaded from `envDir` (default: `root`) with dotenv + dotenv-expand:

| File | Loaded | Commit? |
|---|---|---|
| `.env` | always | yes |
| `.env.local` | always | no, gitignore `*.local` |
| `.env.[mode]` | only in that mode | yes |
| `.env.[mode].local` | only in that mode | no |

- Priority: `.env.[mode].local` > `.env.[mode]` > `.env.local` > `.env`. Variables that already exist in the shell environment beat every file (`VITE_KEY=1 vite build`).
- Files are read at startup. Restart the dev server after editing them.
- Expansion: `KEY=123`, `NEW=test$KEY` → `test123`. Escape a literal `$` as `\$`.
- `envDir: false` disables `.env` loading entirely (replaces the deprecated `InlineConfig.envFile: false`).
- Bun loads `.env` itself, which can conflict with Vite's loading.

## Modes vs `NODE_ENV`

- Default mode: `development` for `vite` (serve), `production` for `vite build` and `vite preview`. Override with `--mode staging`, which loads `.env.staging`.
- `NODE_ENV` and mode are independent:

| Command | `NODE_ENV` | mode |
|---|---|---|
| `vite build` | production | production |
| `vite build --mode development` | production | development |
| `NODE_ENV=development vite build` | development | production |
| `NODE_ENV=development vite build --mode development` | development | development |

- `PROD`/`DEV` follow `NODE_ENV`. `MODE` follows the mode.
- Put `NODE_ENV=development` in `.env.testing` to make `vite build --mode testing` produce a development-flavoured build.

## `envPrefix` and secret exposure

- Only variables whose name starts with `envPrefix` (default `'VITE_'`) reach `import.meta.env` in client code. Others are `undefined` there.
- `envPrefix: ['VITE_', 'PUBLIC_']` accepts several prefixes. `''` is rejected because it would expose everything. Vite also warns on prefixes containing spaces.
- **Every exposed value is inlined into public JS.** Anyone can read it. Never give secrets (API keys, DB URLs, tokens, private keys) the `VITE_` prefix. Do not widen `envPrefix` to cover them. Do not copy them into `define`.
- Keep secrets in server-only code (SSR server, API routes, serverless functions) and read them with `process.env` there.
- The dev server denies `.env` and `.env.*` (plus keys, certs, `.npmrc`) via `server.fs.deny` by default. Do not remove those patterns.

## Using env in `vite.config.ts` (`loadEnv`)

`.env` files load after the config is evaluated, so `process.env.VITE_X` is not set while the config runs unless the shell set it.

```ts
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  // third arg: prefixes to keep; '' keeps every key (config-side only, never forward all of it to the client)
  const env = loadEnv(mode, process.cwd(), '')
  return {
    server: { port: Number(env.DEV_PORT) || 5173, proxy: { '/api': env.API_ORIGIN } },
    define: { __APP_VERSION__: JSON.stringify(env.APP_VERSION) }, // intentionally public
  }
})
```

`loadEnv(mode, envDir, prefixes = 'VITE_')` returns `Record<string, string>` merged from the files and matching `process.env` keys. `resolveEnvPrefix({ envPrefix })` returns the normalized prefix array.

## TypeScript typing

```ts
// src/vite-env.d.ts  (no top-level import/export, or augmentation breaks)
/// <reference types="vite/client" />

interface ViteTypeOptions {
  strictImportMetaEnv: unknown // optional: unknown keys become type errors
}

interface ImportMetaEnv {
  readonly VITE_API_URL: string
  readonly VITE_FEATURE_X?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
```

- Alternatively add `"types": ["vite/client"]` in tsconfig `compilerOptions`.
- `vite/client` also types asset imports (`*.svg`, `*?raw`, `*?url`, `*?worker`, CSS modules, `*.wasm?init`) and `import.meta.hot` / `import.meta.glob`.

## HTML replacement

`index.html` can use `%ENV_NAME%` for any `import.meta.env` key: `<title>%VITE_APP_TITLE%</title>`, `%MODE%`. Unknown keys are left as is. Use `transformIndexHtml` for logic.

## Rules

- Client config: `import.meta.env.VITE_*`. Config file: `loadEnv`. Server runtime: `process.env`.
- Never `define: { 'process.env': process.env }` or `define: { 'process.env': JSON.stringify(env) }`. This leaks the whole environment into the bundle.
- For a browser library that reads `process.env.NODE_ENV`, define exactly that key.
- Use `keepProcessEnv: true` on server environments that must read `process.env` at runtime.

## Sources
- https://vite.dev/guide/env-and-mode
- https://vite.dev/config/shared-options#envprefix
- https://vite.dev/config/shared-options#envdir
- https://vite.dev/config/#using-environment-variables-in-config

Verified against Vite 8.3.5 on 2026-12-02.
