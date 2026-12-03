# Node 24 CLI flags and environment variables

Scope: the flags you actually use day to day in Node 24 — dev loop, env files, config file, permissions, module/TS switches, diagnostics, NODE_OPTIONS. Test-runner flags: `testing-node-test.md`. Profiling flags: `diagnostics.md`.

Applies to: Node.js 24 LTS (>= 24.11.0; coverage ends at 24.23.0)

## Contents

- [Dev loop](#dev-loop)
- [Env files](#env-files)
- [Config file](#config-file)
- [Modules and TypeScript](#modules-and-typescript)
- [Permissions](#permissions)
- [Warnings and errors](#warnings-and-errors)
- [Network/TLS](#networktls)
- [Memory](#memory)
- [NODE_OPTIONS](#node_options)
- [Environment variables](#environment-variables)
- [Experimental flags in 24.x (avoid in production)](#experimental-flags-in-24x-avoid-in-production)
- [Sources](#sources)

## Dev loop

| Flag | Since / status | Notes |
|---|---|---|
| `--watch` | S 22.0 | restart on changes to entry and its import graph; needs a file |
| `--watch-path=dir` | S 22.0 | watch explicit paths instead (repeatable); docs list macOS/Windows as supported platforms |
| `--watch-preserve-output` | 19.3 | don't clear the screen |
| `--watch-kill-signal=SIGINT` | 24.4 (AD) | signal sent to the old process on restart (default SIGTERM) |
| `--run <script> [-- args]` | S 22.0 | runs a `package.json` script without npm; adds `node_modules/.bin` from all ancestors; sets `NODE_RUN_SCRIPT_NAME`, `NODE_RUN_PACKAGE_JSON_PATH`; **no pre/post scripts** |
| `--import=mod` | 18.18 (X) | preload ESM before entry (hooks, instrumentation) |
| `-r, --require=mod` | — | preload CJS (runs before `--import`) |
| `-e`, `-p`, `--input-type` | — | `--input-type=module-typescript` to eval TS |
| `--check` | — | syntax check only (JS) |

```bash
node --watch --env-file-if-exists=.env src/server.ts
node --run build -- --minify
```

## Env files

| Flag / API | Status | Notes |
|---|---|---|
| `--env-file=.env` | 20.6; not experimental since 24.10 | missing file = error; repeatable, later files win |
| `--env-file-if-exists=.env.local` | 22.9; not experimental since 24.10 | no error when missing |
| `process.loadEnvFile(path)` | 20.12 | at runtime |
| `util.parseEnv(text)` | 20.12 | parse only |

- Real environment variables take precedence over file values.
- Supports `#` comments (full-line and trailing), quoted and multi-line quoted values, an optional `export ` prefix. No `${VAR}` expansion: values are literal.
- A `NODE_OPTIONS` line in the env file is applied.
- Not covered by the permission model; never point at untrusted files.

## Config file

`--config-file[=path]` loads JSON options; with no path it reads `./node.config.json`. Renamed in 24.23: the cli.html history for 24.23.0 says both that the flag "is now stable" and that it was "Marked as release candidate", and the section has no Stability banner. On 23.10–24.22 use `--experimental-config-file=path` (or `--experimental-default-config-file`). Old names stay as aliases.

```json
{
  "$schema": "https://nodejs.org/dist/v24.23.0/docs/node-config-schema.json",
  "nodeOptions": { "import": ["./instrument.mjs"], "enable-source-maps": true },
  "test": { "test-isolation": "process" },
  "permission": { "allow-fs-read": ["./"], "allow-fs-write": ["./tmp"] }
}
```

- `nodeOptions` accepts only flags allowed in `NODE_OPTIONS`.
- A namespace (`test`, `watch`, `permission`) enables its flag.
- Precedence: CLI and `NODE_OPTIONS` > env-file `NODE_OPTIONS` > config file. Unknown or duplicate keys are errors.
- Use `--config-file=path`; the space-separated form is not supported.

## Modules and TypeScript

| Flag | Notes |
|---|---|
| `-C name`, `--conditions=name` | custom export conditions (S 22.9) |
| `--no-strip-types` | disable type stripping (renamed from `--no-experimental-strip-types` in 24.12) |
| `--experimental-transform-types` | enums/namespaces/param props (X) |
| `--no-require-module` | disable `require(esm)` (renamed in 24.15 from `--no-experimental-require-module`) |
| `--trace-require-module=all\|no-node-modules` | log require(esm) use |
| `--no-experimental-detect-module` | disable ESM syntax detection |
| `--preserve-symlinks` | resolve symlinked deps by link path |
| `--enable-source-maps` | map stack traces via source maps (also `process.setSourceMapsEnabled`) |
| `--no-async-context-frame` | old AsyncLocalStorage implementation (24.0) |

## Permissions

`--permission` (S since 22.13/23.5) plus `--allow-fs-read`, `--allow-fs-write`, `--allow-child-process`, `--allow-worker`, `--allow-addons`, `--allow-wasi`, `--allow-inspector` (24.12), `--allow-openssl-store`. `--permission-audit` (24.20) logs instead of denying. There is no network permission flag in 24.x. Details: `security.md`.

## Warnings and errors

| Flag | Notes |
|---|---|
| `--unhandled-rejections=throw` | default; also `strict`, `warn`, `warn-with-error-code`, `none` |
| `--disable-warning=DEP0040` / `=ExperimentalWarning` | suppress by code or type (S since 24.20) |
| `--no-deprecation`, `--throw-deprecation`, `--trace-deprecation`, `--pending-deprecation` | |
| `--trace-warnings`, `--trace-uncaught`, `--trace-exit`, `--trace-sigint` | stack traces for diagnostics |
| `--no-warnings` | silence all warnings (too broad; prefer `--disable-warning`) |
| `--stack-trace-limit=50` | V8 option, longer traces |

## Network/TLS

| Flag / env | Since |
|---|---|
| `--use-system-ca` / `NODE_USE_SYSTEM_CA=1` | 23.8 / 24.6 |
| `NODE_EXTRA_CA_CERTS=file.pem` | — |
| `--use-env-proxy` / `NODE_USE_ENV_PROXY=1` | 24.5 / 24.0 (AD) |
| `--dns-result-order=ipv4first\|verbatim` | default `verbatim` |
| `--max-http-header-size=bytes` | default 16 KiB |
| `--tls-min-v1.2`, `--tls-max-v1.3` | |

## Memory

| Flag | Notes |
|---|---|
| `--max-old-space-size=MiB` | V8 old-generation limit |
| `--max-old-space-size-percentage=50` | percent of system memory (24.x, present by 24.8); overrides the MiB form |
| `--max-semi-space-size=MiB` | young-gen size; raise for allocation-heavy workloads |
| `UV_THREADPOOL_SIZE=n` | libuv pool (fs, dns.lookup, crypto, zlib); default 4; set in the environment before start |

## NODE_OPTIONS

- Space-separated flags prepended to the command line; CLI wins for singletons.
- Only allowlisted flags (e.g. `--require`, `--import`, `--conditions`, `--inspect`, `--max-old-space-size`, `--enable-source-maps`, `--env-file`, `--test-*`, `--watch`, `--unhandled-rejections`). `-e`, `-p` and script names are rejected.
- Inherited by every child Node process — a debugger or `--require` in NODE_OPTIONS hits subprocesses too.
- `process.allowedNodeEnvironmentFlags` lists what is allowed.

## Environment variables

| Var | Purpose |
|---|---|
| `NODE_ENV` | convention only; Node itself ignores it |
| `NODE_COMPILE_CACHE=dir` | compile cache (S since 24.15); `NODE_DISABLE_COMPILE_CACHE=1` |
| `NODE_DEBUG=http,net,module` | core debug logs to stderr |
| `NODE_V8_COVERAGE=dir` | raw V8 coverage |
| `NODE_NO_WARNINGS=1` | same as `--no-warnings` |
| `FORCE_COLOR`, `NO_COLOR`, `NODE_DISABLE_COLORS` | color control (respected by `util.styleText`) |
| `NODE_TLS_REJECT_UNAUTHORIZED=0` | disables TLS verification — never in production |

## Experimental flags in 24.x (avoid in production)

`--experimental-test-coverage`, `--experimental-test-module-mocks`, `--experimental-test-tag-filter` (24.19), `--experimental-webstorage`, `--experimental-eventsource`, `--experimental-vm-modules`, `--experimental-import-text` (24.19), `--experimental-package-map` (24.20), `--experimental-stream-iter` (24.20), `--experimental-network-inspection`, `--experimental-sea-config`.

Removed earlier, do not generate: `--experimental-modules`, `--experimental-loader`/`--loader` (still accepted with a warning; use `--import` + `module.registerHooks`), `--experimental-fetch`, `--experimental-global-webcrypto`, `--experimental-specifier-resolution` (no effect), `--experimental-policy` / `--policy-integrity` (policy removed in 22/23), `--experimental-permission` (now `--permission`), `--experimental-default-type` (removed in 23).

## Sources
- https://nodejs.org/docs/latest-v24.x/api/cli.html
- https://nodejs.org/docs/latest-v24.x/api/environment_variables.html
- https://nodejs.org/docs/latest-v24.x/api/permissions.html

Verified against Node.js 24.23.0 on 2026-12-02.
