# tsdown CLI

Commands and flags of the `tsdown` binary at 0.23.4.

Applies to: tsdown 0.23.4 (baseline 0.23.0)

## Contents
- Usage
- Flags
- Nested and dotted flags
- Scripts
- Programmatic API

## Usage

```bash
tsdown [...files] [options]      # build; positional files become `entry`
tsdown --help | --version
```

- Requires Node `^22.18.0 || ^24.11.0 || >=26.0.0` (Bun/Deno also work).
- CLI flags override the config file. Defaults shown in `--help` are not injected into the config (a flag only applies when passed).
- `tsdown create` and `tsdown migrate` are deprecated: use `npx create-tsdown` and `npx tsdown-migrate`.

## Flags

| Flag | Maps to | Notes |
|---|---|---|
| `-c, --config <file>` | config path | |
| `--no-config` | `config: false` | |
| `--config-loader <l>` | `auto \| native \| tsx \| unrun` | CLI/API only |
| `-f, --format <fmt>` | `format` | `esm`, `cjs`, `iife`, `umd`; repeat or comma-separate: `-f esm,cjs` |
| `-d, --out-dir <dir>` | `outDir` | |
| `--clean` / `--no-clean` | `clean` | |
| `--platform <p>` | `platform` | `node`, `neutral`, `browser` |
| `--target <t>` | `target` | `--target node20`, `--target es2022,chrome120` |
| `--dts` | `dts: true` | |
| `--sourcemap` | `sourcemap: true` | |
| `--minify` | `minify: true` | |
| `--treeshake` / `--no-treeshake` | `treeshake` | |
| `--shims` | `shims: true` | |
| `--unbundle` | `unbundle: true` | |
| `--root <dir>` | `root` | |
| `--tsconfig <path>` | `tsconfig` | |
| `--deps.never-bundle <mod>` | `deps.neverBundle` | Repeatable |
| `--exports` | `exports: true` | |
| `--publint` | `publint: true` | |
| `--attw` | `attw: true` | |
| `--unused` | `unused: true` | |
| `--report` / `--no-report` | `report` | |
| `--copy <dir>` | `copy` | |
| `--env.<NAME> <value>` | `env.NAME` | `--env.API_URL https://x` |
| `--env-file <file>` | `envFile` | Repeatable (since 0.23.4) |
| `--env-prefix <p>` | `envPrefix` | default `TSDOWN_` |
| `--on-success <cmd>` | `onSuccess` | |
| `-w, --watch [path]` | `watch` | |
| `--ignore-watch <path>` | `ignoreWatch` | |
| `--no-write` | `write: false` | Not with watch |
| `--fail-on-warn` | `failOnWarn: true` | Help text shows default true; real default is false |
| `-l, --logLevel <lvl>` | `logLevel` | `info`, `warn`, `error`, `silent` |
| `--debug [feat]` | debug logs | `--debug` = `tsdown:*`; `--debug rolldown` = namespace `tsdown:rolldown` (prints the resolved Rolldown config); comma lists allowed |
| `-W, --workspace [dir]` | `workspace` | Experimental |
| `-F, --filter <pattern>` | `filter` | Package name, relative dir, or `/regex/` |
| `--concurrency <n>` | max parallel Rolldown builds | Ignored in watch mode |
| `--from-vite [vitest]` | `fromVite` | Experimental |
| `--exe` | `exe: true` | Experimental |
| `--devtools` | `devtools: true` | Experimental |

## Nested and dotted flags

Unknown flags are accepted and mapped to config keys; dotted segments are camel-cased (since 0.23.0): `--deps.always-bundle foo` -> `deps.alwaysBundle`, `--exports.dev-exports` -> `exports.devExports`. Keys under `env`, `define`, `alias`, `entry`, `loader` stay verbatim.

## Scripts

```json
{
  "scripts": {
    "build": "tsdown",
    "dev": "tsdown --watch",
    "prepublishOnly": "tsdown --publint --attw"
  }
}
```

One-off without a config:

```bash
npx tsdown src/index.ts src/cli.ts --format esm,cjs --dts --no-config
tsdown -W -F @acme/core           # one package in a workspace
tsdown --watch --on-success "node dist/index.mjs"
```

## Programmatic API

```ts
import { build } from 'tsdown'

const { bundles, watch } = await build({ entry: 'src/index.ts', dts: true, config: false })
for (const b of bundles) console.log(b.config.format, b.chunks.map(c => c.fileName))
```

- `build()` returns `{ bundles, watch: { restart, close } }` (since 0.23.0); `watch.*` only works in watch mode.
- Other exports: `defineConfig`, `mergeConfig`, `version`, `globalLogger`, types (`UserConfig`, `ResolvedConfig`, `TsdownPlugin`, `TsdownHooks`, ...).

## Sources
- https://tsdown.dev/reference/cli
- https://tsdown.dev/options/config-file
- https://github.com/rolldown/tsdown/releases/tag/v0.23.0

Verified against tsdown 0.23.4 on 2026-12-02.
