# Filtering, recursive runs and scripts

Scope: `--filter` selectors, `-r` commands, `pnpm run`/`exec`/`dlx`/`create`/`with`, script behaviour and workspace task orchestration.

Applies to: pnpm 12.0.0 to 12.15.0

## Contents

- [Filter selectors](#filter-selectors)
- [Recursive commands](#recursive-commands)
- [pnpm run](#pnpm-run)
- [pnpm exec](#pnpm-exec)
- [pnpm dlx / pnx / create](#pnpm-dlx--pnx--create)
- [Pre/post scripts and dependency checks](#prepost-scripts-and-dependency-checks)
- [Task orchestration (12.x)](#task-orchestration-12x)
- [Sources](#sources)

## Filter selectors

`--filter <selector>` (short `-F`) works on any command (`install`, `add`, `run`, `exec`, `list`, `publish`, `deploy`...). Place it before the command: `pnpm -F web build`. Quote selectors in shells.

| Selector | Selects |
|---|---|
| `@acme/web` | exact package name |
| `"@acme/*"`, `"*-utils"` | name glob |
| `web` | unscoped shorthand; only if unambiguous |
| `"web..."` | web + all its dependencies (workspace) |
| `"web^..."` | only web's dependencies |
| `"...web"` | web + all dependents |
| `"...^web"` | only dependents |
| `"./packages/**"` | projects under a directory (relative to cwd) |
| `"{packages/api}"` | project in that directory; combine: `"...{packages/api}..."` |
| `"@acme/*{apps/**}"` | name glob within a directory |
| `"[origin/main]"` | changed since ref (git) |
| `"...[origin/main]"` | changed + their dependents |
| `"{packages/**}[origin/main]"` | changed within a directory |
| `"!@acme/legacy"`, `"!./examples/**"` | exclude (zsh: `\!`) |
| `.` | project in the current directory |

- Multiple `--filter` flags union; order matters for exclusions (`--filter "!./packages/**" --filter @acme/core` re-adds core).
- `--filter-prod <sel>`: like `--filter` but ignores `devDependencies` when following `...`.
- `--test-pattern "test/**"` with `[ref]`: changes only to tests do not pull in dependents.
- `--changed-files-ignore-pattern "**/*.md"`: ignore files when computing `[ref]` changes.
- `--fail-if-no-match`: error when nothing matched.
- `legacyDirFiltering: true`: `{dir}` matches the whole subtree (old behaviour).
- `-w` / `--workspace-root`: run on the root project. `pnpm add -D -w eslint`.
- Each command prints the resolved scope: `Scope: 5 of 41 workspace projects`.

## Recursive commands

`pnpm -r <cmd>` (= `--recursive`, `pnpm m`) runs in every project except the root (unless `includeWorkspaceRoot` / `--include-workspace-root`).

| Flag | Effect |
|---|---|
| `--sort` (default) / `--no-sort` | Topological order (dependencies first). |
| `--reverse` | Reverse topological order. |
| `--parallel` | Ignore topology and concurrency; for long-running `dev`/`watch` scripts. |
| `--workspace-concurrency <n>` | Max parallel projects (`Infinity` = no limit). Setting: `workspaceConcurrency`. |
| `--stream` | Stream output prefixed with project name. |
| `--aggregate-output` | Buffer each project's output and print it when done (readable CI logs). |
| `--reporter-hide-prefix` | Drop the project prefix in streamed output. |
| `--no-bail` | Continue after failures; exit non-zero at end. |
| `--resume-from <pkg>` | Resume a failed run from a project. |
| `--report-summary` | Write a JSON summary of per-project results. |
| `--if-present` | Skip projects without the script (`run`). |

## pnpm run

```bash
pnpm run build              # or: pnpm build (if no pnpm command of that name)
pnpm build --watch          # args after the script name go to the script verbatim
pnpm run test -- --watch    # "--" is passed through too
pnpm run "/^lint:.*/"       # regex: run every matching script
pnpm -r --if-present run build
pnpm -F "...[origin/main]" -r test
pnpm run                    # list scripts
```

- `pnpm test`, `pnpm start`, `pnpm stop` forward their args to the script.
- Scripts whose names start with `.` are hidden from the listing.
- `$ <command>` is printed to stderr before each script.
- `node_modules/.bin` of the project (and workspace root) is on `PATH`.
- `scriptShell` sets the shell for scripts (and lifecycle scripts); `shellEmulator: true` uses a built-in POSIX shell (portable `rm -rf`, `FOO=bar cmd`, `&&` on Windows).
- `pnpm run` sets `FORCE_COLOR=1` for scripts when pnpm's own output is coloured (since 12.11).

## pnpm exec

Run a command with the project's `node_modules/.bin` on `PATH` (no script needed).

```bash
pnpm exec tsc --noEmit
pnpm -r exec rm -rf dist          # every project, topological
pnpm -F @acme/api exec -- node scripts/migrate.js
pnpm exec -c 'tsc && vitest run'  # --shell-mode: run through a shell
```


## pnpm dlx / pnx / create

```bash
pnpm dlx create-vite@latest my-app      # temp install, run its bin
pnx create-vite@latest my-app           # pnx = pnpm dlx alias
pnpm dlx --package=typescript@6 tsc --version   # bin name differs from package
pnpm dlx --allow-build=esbuild some-cli # approve builds for the temp install
pnx shx@catalog: rm -rf dist            # version from the workspace catalog
pnpm create vite my-app                 # = pnpm dlx create-vite my-app
```

- Exact versions are resolved and cached; specify a version for reproducibility.
- In a TTY, dlx prompts to approve dependency builds (since 12.5); in CI pass `--allow-build`.
- `minimumReleaseAge` / `trustPolicy` apply to dlx too.

`pnpm with <version> <args>` runs a specific pnpm version once, ignoring `packageManager`/`devEngines` pins: `pnpm with 12.15.0 install`.

## Pre/post scripts and dependency checks

- `enablePrePostScripts` (default `true`): `prebuild`/`postbuild` run around `build`.
- `verifyDepsBeforeRun` (default `install`): before `run`/`exec`, if `node_modules` is stale pnpm installs. Values: `install`, `warn`, `prompt`, `error`, `false`. Use `error` in CI to catch a missing install step, `false` in containers that install separately.
- Project lifecycle scripts (`preinstall`, `install`, `postinstall`, `prepare`) run on `pnpm install`; root `pnpm:devPreinstall` runs before resolution.
- `requiredScripts: [build, test]`: `pnpm -r run <name>` fails if a listed script is missing in a project.

## Task orchestration (12.x)

- (since 12.1) `pnpm -r run` / `-r exec` schedule per task: a project starts when its own dependencies finish, not when a whole topological chunk finishes.
- (since 12.1) Per-task concurrency limit in `pnpm-workspace.yaml`:

```yaml
tasks:
  test:
    concurrency: 2
```

- (since 12.5) `concurrencyGroups` + `tasks.<name>.concurrencyGroup` limit tasks across all pnpm processes on the machine; `pnpm tasks status` shows running/waiting tasks (since 12.6).
- (since 12.4) `pnpm pipeline [name]` runs a named entry of `pipelines`: frozen install, affected-project selection, task graph without bailing; results can be cached remotely (since 12.12).

Only use these when the project pins pnpm at or above the listed version; otherwise keep plain `pnpm -r run`.

## Sources
- https://pnpm.io/filtering
- https://pnpm.io/cli/run
- https://pnpm.io/cli/recursive
- https://pnpm.io/cli/exec
- https://pnpm.io/cli/dlx
- https://pnpm.io/settings/build
- https://github.com/pnpm/pnpm/blob/main/pnpm/CHANGELOG.md

Verified against pnpm 12.15.0 on 2026-12-02.
