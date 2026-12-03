// vitest.config.ts — single-project Node/TypeScript template (Vitest >= 5.0.5).
// Copy to the repository root and adjust the globs marked ADJUST.
// Requires: vitest, vite (>= 6.4, peer), @vitest/coverage-v8 (same version as vitest).
import { defineConfig, configDefaults } from 'vitest/config'

const isCI = !!process.env.CI

export default defineConfig({
  test: {
    // --- discovery ---------------------------------------------------------
    dir: 'src', // ADJUST: only scan source, never dist/ or generated code
    include: ['**/*.test.ts'], // ADJUST
    exclude: [...configDefaults.exclude, '**/fixtures/**'],

    // --- runtime -----------------------------------------------------------
    environment: 'node', // per file: // @vitest-environment happy-dom
    globals: false, // import { describe, it, expect, vi } from 'vitest'
    setupFiles: [], // e.g. ['./test/setup.ts'] (runs before every test file)
    env: { TZ: 'UTC' }, // deterministic dates
    testTimeout: 5_000,
    hookTimeout: 10_000,

    // --- mock hygiene (clearMocks already defaults to true in v5) -----------
    restoreMocks: true, // undo vi.spyOn after each test
    unstubGlobals: true, // undo vi.stubGlobal
    unstubEnvs: true, // undo vi.stubEnv

    // --- safety ------------------------------------------------------------
    expect: { requireAssertions: true }, // a test without expect() fails
    // allowOnly defaults to !CI, so a committed .only fails on CI.

    // --- workers (pool 'forks' is the default) ------------------------------
    maxWorkers: isCI ? 2 : '50%', // ADJUST for your CI machine size

    // --- reporters ---------------------------------------------------------
    // Setting reporters replaces the defaults, so list 'default' explicitly.
    reporters: isCI
      ? ['default', ['junit', { outputFile: 'reports/junit.xml' }]]
      : ['default'],

    // --- coverage (root-only; run with `vitest run --coverage`) -------------
    coverage: {
      provider: 'v8',
      include: ['src/**/*.ts'], // ADJUST: without include, untested files are not reported
      exclude: ['src/**/*.d.ts', 'src/**/index.ts', 'src/**/generated/**'],
      reporter: ['text', 'html', 'lcov', 'json-summary'],
      reportsDirectory: './coverage',
      thresholds: {
        lines: 80,
        functions: 80,
        branches: 75,
        statements: 80,
      },
    },
  },
})
