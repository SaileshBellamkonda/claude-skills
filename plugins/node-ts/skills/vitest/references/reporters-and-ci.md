# Reporters and CI

Scope: built-in reporters and their options, output files, CI flags, sharding/merging, running only changed tests, GitHub Actions example.

Applies to: Vitest 5.0.5 (Vite >= 6.4, Node >= 22.12)

## Contents
- Built-in reporters
- Configuring reporters and output
- Reporter options
- CI behaviour and flags
- Changed / related tests
- Sharding and merging
- GitHub Actions example

## Built-in reporters

| Name | Output |
|---|---|
| `default` | interactive summary; `{ summary: false }` replaces the removed `basic` |
| `verbose` | flat list of every test (since 4.0) |
| `tree` | nested tree (old `verbose` look) |
| `dot` | one char per test |
| `minimal` / `agent` | only failures; `agent` is auto-selected when an AI coding agent is detected (`AI_AGENT` env), since 4.1 |
| `json` | Jest-compatible JSON; default file `.vitest/json/output.json` (5.0) |
| `junit` | JUnit XML; default file `.vitest/junit/output.xml` (5.0) |
| `tap`, `tap-flat` | TAP |
| `html` | interactive report at `.vitest/index.html` (needs `@vitest/ui`) |
| `blob` | binary results for `--merge-reports`; default `.vitest/blob/` |
| `github-actions` | annotations + job summary; auto-added when `GITHUB_ACTIONS=true` and reporters are not set |
| `hanging-process` | lists handles keeping the process alive |

## Configuring reporters and output

```ts
test: {
  reporters: process.env.CI
    ? ['default', ['junit', { outputFile: 'reports/junit.xml' }], 'github-actions']
    : ['default'],
  outputFile: { json: 'reports/results.json' },   // or a string for a single file reporter
}
```
CLI: `--reporter=junit --outputFile=reports/junit.xml`, repeatable `--reporter=default --reporter=json --outputFile.json=out.json`.
- Setting `reporters` replaces defaults — include `'default'` (and `'agent'` / `'github-actions'` if wanted) explicitly.
- Custom reporter: object implementing `Reporter` hooks (`onInit`, `onTestRunStart`, `onTestModuleQueued/Collected/Start/End`, `onTestCaseReady/Result`, `onHookStart/End`, `onTestRunEnd`, `onCoverage`) or a path to a module. Removed hooks (4.0): `onCollected`, `onSpecsCollected`, `onPathsCollected`, `onTaskUpdate`, `onFinished`.

## Reporter options

- `junit`: `outputFile`, `stdout` (print instead of file), `suiteName`, `classnameTemplate`, `titleTemplate`, `suiteNameTemplate` (placeholders `{filename} {filepath} {basename} {classname} {title} {suitename} {displayName}`), `ancestorSeparator` (default `' > '`), `includeConsoleOutput` (default true), `addFileAttribute` (CircleCI/GitLab), `hostname`, `stackTrace`.
- `json`: `outputFile`, `stdout`, `filterMeta` (experimental).
- `github-actions`: `displayAnnotations` (default true), `onWritePath`, `jobSummary: { enabled, title, outputPath, fileLinks: { repository, commitHash, workspacePath } }` (summary written to `$GITHUB_STEP_SUMMARY`, since 4.1).
- `html`: `outputDir` (default `.vitest`), `singleFile` (5.0; one self-contained file). `outputFile` for html was replaced by `outputDir` in 5.0.
- `blob`: `outputFile`.
- `default` / `verbose` / `minimal` / `agent`: `summary`.
- Add `.vitest/` to `.gitignore`.

## CI behaviour and flags

- `CI` env set => watch off, `allowOnly: false` (`.only` fails), new snapshots are not written, browser `headless: true`, UI not opened.
- Always use `vitest run` in CI scripts.
- Useful flags: `--reporter`, `--outputFile`, `--coverage`, `--shard`, `--project`, `--bail=1`, `--retry=1` (sparingly), `--maxWorkers=<n|%>`, `--passWithNoTests`, `--silent=passed-only`, `--no-color`, `--typecheck`, `--tags-filter`.
- Exit code: non-zero on failed tests, unhandled errors, failed coverage thresholds, or no tests found (unless `--passWithNoTests`).
- `vitest list --json` lists collected tests without running them.
- Container memory limits: cap workers (`--maxWorkers=2`) rather than letting Vitest use all CPUs.

## Changed / related tests

- `vitest --changed` runs tests affected by uncommitted changes; `--changed=origin/main` or `--changed=HEAD~1` since a ref (needs git; fetch history in CI: `fetch-depth: 0`).
- `vitest related src/a.ts src/b.ts --run` runs tests that import those files (lint-staged friendly).
- `forceRerunTriggers` (default: package.json and vitest/vite config) cause a full run.
- `--coverage.changed=<ref>` restricts the coverage report to changed files while running all tests (since 4.1).
- `experimental.recordDependencies` records the modules each test file actually loads for more precise `--changed` / `related`.

## Sharding and merging

```sh
vitest run --shard=${INDEX}/${TOTAL} --reporter=blob --coverage   # per job
vitest --merge-reports --reporter=junit --coverage                # after collecting all .vitest/blob files
```
- Shards split files, not tests. Balance improves with many small files.
- `--merge-reports` also merges non-sharded runs from different environments (since 5.0).

## GitHub Actions example

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix: { shard: [1, 2, 3] }
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/setup@v3            # pnpm 11+; installs pnpm and Node, caches the store
        with: { runtime: node@24, cache: true, install: false }
      - run: pnpm install --frozen-lockfile
      - run: pnpm vitest run --shard=${{ matrix.shard }}/3 --reporter=blob --coverage
      - uses: actions/upload-artifact@v7
        with: { name: blob-${{ matrix.shard }}, path: .vitest/blob, include-hidden-files: true }
  merge:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: pnpm/setup@v3            # pnpm 11+; installs pnpm and Node, caches the store
        with: { runtime: node@24, cache: true, install: false }
      - run: pnpm install --frozen-lockfile
      - uses: actions/download-artifact@v8
        with: { pattern: blob-*, path: .vitest/blob, merge-multiple: true }
      - run: pnpm vitest --merge-reports --reporter=default --reporter=github-actions --coverage
```

## Sources
- https://vitest.dev/guide/reporters
- https://vitest.dev/config/reporters
- https://vitest.dev/guide/cli
- https://vitest.dev/guide/improving-performance
- https://vitest.dev/guide/migration
- https://vitest.dev/blog/vitest-5

Verified against Vitest 5.0.5 on 2026-12-02.
