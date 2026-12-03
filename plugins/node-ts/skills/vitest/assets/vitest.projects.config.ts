// vitest.config.ts — root config with `unit` and `integration` projects (Vitest >= 5.0.5).
// Save as vitest.config.ts. Run one project with `vitest run --project unit` (or `-p unit`).
// Inline projects inherit everything in the root `test` block (default in v5);
// set `extends: false` on a project to opt out.
import { defineConfig, configDefaults } from 'vitest/config'

const isCI = !!process.env.CI

export default defineConfig({
  test: {
    // Shared by all inline projects:
    environment: 'node',
    env: { TZ: 'UTC' },
    restoreMocks: true,
    unstubGlobals: true,
    unstubEnvs: true,
    exclude: [...configDefaults.exclude, '**/dist/**'],

    // Root-only options (coverage, reporters, shard, watch, ...) live here, not in projects.
    reporters: isCI
      ? ['default', ['junit', { outputFile: 'reports/junit.xml' }]]
      : ['default'],
    coverage: {
      provider: 'v8',
      include: ['src/**/*.ts'], // ADJUST
      exclude: ['src/**/*.d.ts', 'src/**/index.ts'],
      reporter: ['text', 'html', 'lcov'],
      thresholds: { lines: 80, functions: 80, branches: 75, statements: 80 },
    },

    projects: [
      {
        test: {
          name: 'unit',
          include: ['src/**/*.test.ts'], // ADJUST: co-located unit tests
          exclude: [...configDefaults.exclude, 'src/**/*.integration.test.ts'],
          testTimeout: 5_000,
          // Pure unit tests: try `pool: 'threads'` and `isolate: false` for speed,
          // only if no test depends on module-level state.
          sequence: { groupOrder: 0 }, // runs first
        },
      },
      {
        test: {
          name: 'integration',
          include: ['tests/integration/**/*.test.ts', 'src/**/*.integration.test.ts'], // ADJUST
          testTimeout: 30_000,
          hookTimeout: 60_000,
          // Starts shared resources once (DB, containers); share values via project.provide()/inject().
          globalSetup: ['./tests/integration/global-setup.ts'], // ADJUST or remove
          setupFiles: ['./tests/integration/setup.ts'], // ADJUST or remove
          pool: 'forks',
          maxWorkers: 1, // one shared database: run files one at a time
          retry: isCI ? { count: 1, condition: /ECONNRESET|ETIMEDOUT/ } : 0,
          sequence: { groupOrder: 1 }, // runs after the unit group finishes
        },
      },
    ],
  },
})
