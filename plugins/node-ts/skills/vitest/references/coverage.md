# Coverage

Scope: V8 coverage with `@vitest/coverage-v8` — enabling, include/exclude, thresholds, reporters, ignore hints, CI usage.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Setup
- Include / exclude
- Thresholds
- Reporters and output
- Ignore hints
- Other options
- Workflow tips

## Setup

```sh
pnpm add -D @vitest/coverage-v8     # version must match vitest exactly
vitest run --coverage               # or coverage.enabled: true
```
```ts
test: {
  coverage: {
    provider: 'v8',                 // default; 'istanbul' needs @vitest/coverage-istanbul
    include: ['src/**/*.{ts,tsx}'],
    exclude: ['src/**/*.d.ts', 'src/**/index.ts'],
    reporter: ['text', 'html', 'lcov', 'json-summary'],
    thresholds: { lines: 80, functions: 80, branches: 75, statements: 80 },
  },
}
```
- V8 uses AST-aware remapping (only method since 4.0): accuracy is equivalent to Istanbul, faster, no instrumentation.
- `coverage` is a root-only option (applies to all projects).

## Include / exclude

- **Set `include` explicitly.** Without it, only files imported during the run are reported, so untested files are silently missing (`coverage.all` was removed in 4.0; `include` replaces it).
- `exclude` is applied after `include`. `coverageConfigDefaults.exclude` is `[]`; Vitest always appends (non-overridable) the test `include` globs, `setupFiles`, config files, virtual modules and `node_modules`. Add generated code, type-only files and barrels yourself:
```ts
exclude: ['src/generated/**', 'src/**/*.d.ts', 'src/**/index.ts']
```
- Since 5.0, patterns match **root-relative** paths without picomatch `contains`; a pattern without wildcards is treated as a directory (`'src/legacy'` == `'src/legacy/**'`).
- `excludeAfterRemap: true` when source maps point to files you excluded but they still appear.
- `allowExternal: true` to include files outside `root` (monorepo sibling packages).
- `coverage.extensions` was removed (4.0) — express extensions in `include` globs.

## Thresholds

```ts
thresholds: {
  lines: 85, functions: 85, branches: 80, statements: 85,
  perFile: false,                    // true or { lines: 60 } (object since 5.0) for per-file minimums
  autoUpdate: false,                 // true or (newThreshold, previous) => number (2-arg since 5.0)
  'src/core/**': { 100: true },      // stricter per-glob
  'src/utils/**': { lines: 95, perFile: true },
}
```
- Negative numbers mean "max uncovered items": `lines: -10`.
- `100: true` sets all four to 100.
- Since 5.0 glob entries do **not** inherit top-level `perFile`; set it on each glob.
- Run fails (non-zero exit) when thresholds are not met; message lists metric and file.
- `autoUpdate` rewrites the config file — use locally, not on CI.

## Reporters and output

| Reporter | Output |
|---|---|
| `text` | table in terminal (`skipFull: true` hides 100% files) |
| `text-summary` | totals only |
| `html` / `html-spa` | `coverage/index.html` (shown in `vitest --ui`) |
| `lcov` / `lcovonly` | `coverage/lcov.info` (Codecov, Coveralls, Sonar) + html |
| `json`, `json-summary` | machine-readable (badges, PR comments) |
| `cobertura` | GitLab / Azure DevOps |
| `clover`, `teamcity`, `none` | |

Default reporters: `['text', 'html', 'clover', 'json']`. Options per reporter: `reporter: [['text', { skipFull: true }], ['html', { subdir: 'html' }], ['lcov', { projectRoot: './' }]]`.
- `reportsDirectory` (default `./coverage`), `reportOnFailure: true` to still write reports when tests fail, `clean` / `cleanOnRerun` (default true), `watermarks: { lines: [50, 80] }`.
- `htmlDir` (since 4.1) for custom HTML reporters served by the UI.

## Ignore hints

TypeScript transpilation strips normal comments — add `@preserve` (note: may then survive into production bundles).
```ts
/* v8 ignore next -- @preserve */
/* v8 ignore if -- @preserve */
/* v8 ignore else -- @preserve */
/* v8 ignore start -- @preserve */
...
/* v8 ignore stop -- @preserve */
/* v8 ignore file -- @preserve */
```
- `ignore start` / `ignore stop` work with both v8 and istanbul providers (since 4.1).
- `ignoreClassMethods: ['toString']` skips named methods (works with v8 since 4.0).
- Prefer deleting dead code or testing it over ignoring.

## Other options

| Option | Purpose |
|---|---|
| `enabled` | default `false`; CLI `--coverage` |
| `changed` (since 4.1) | report coverage only for files changed since a ref (`--coverage.changed=origin/main`); tests still all run |
| `autoAttachSubprocess` (since 5.0, v8 only) | collect coverage from spawned `child_process` / `worker_threads` |
| `processingConcurrency` | default `min(20, CPUs)` |
| `skipFull` | hide 100% files |
| `instrumenter` (istanbul, experimental) | custom instrumenter factory |

## Workflow tips

- Local: `vitest --coverage --coverage.reporter=text` for quick view; `--coverage.include=src/foo/**` to focus.
- CI: `vitest run --coverage --coverage.reporter=lcov --coverage.reporter=json-summary`; upload `coverage/lcov.info`.
- With sharding: run each shard with `--coverage --reporter=blob`, then `vitest --merge-reports --coverage`.
- Coverage numbers are a floor, not a goal: assert behaviour, do not write assertion-free tests to hit lines.
- Coverage slows runs; keep it off in watch mode by default.

## Sources
- https://vitest.dev/guide/coverage
- https://vitest.dev/config/coverage
- https://vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5
- https://vitest.dev/blog/vitest-4-1

Verified against Vitest 5.0.5 on 2026-12-02.
