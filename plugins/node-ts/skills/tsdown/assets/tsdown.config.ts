// tsdown.config.ts — template for an ESM-first TypeScript library (optionally with a CLI).
// Valid for tsdown 0.23.4. Delete what you do not need.
import { defineConfig } from 'tsdown'

export default defineConfig({
  // Entry points. Object keys become output names (dist/index.mjs, dist/cli.mjs).
  // A CLI entry must start with `#!/usr/bin/env node`; tsdown keeps it and chmods the file 0755.
  entry: {
    index: 'src/index.ts',
    // cli: 'src/cli.ts',
  },

  // 'esm' is the default. Add 'cjs' only if CommonJS consumers need it:
  // format: ['esm', 'cjs'],
  format: 'esm',

  // 'node' (default) | 'neutral' | 'browser'. On node, fixedExtension defaults to true
  // so outputs are .mjs/.cjs with .d.mts/.d.cts.
  platform: 'node',

  // Omit to derive from package.json "engines.node" (recommended). Example override:
  // target: 'node20.19',

  outDir: 'dist',
  clean: true,      // default; empties outDir before building
  sourcemap: false, // true | 'inline' | 'hidden'

  // Declarations. Generator is inferred: oxc with isolatedDeclarations,
  // tsgo when TypeScript 7 is installed, tsc otherwise.
  dts: true,
  // dts: { generator: 'oxc', sourcemap: true },

  // Dependency policy. dependencies/peerDependencies/optionalDependencies stay external by default.
  deps: {
    // neverBundle: [/^@acme\//],
    // alwaysBundle: ['tiny-internal-helper'],
    // Fail if anything else from node_modules gets inlined (list transitive deps too):
    // onlyBundle: ['tiny-internal-helper'],
  },

  // Rewrite package.json "exports" (and "bin" if a shebang entry exists). Commit the result.
  exports: {
    // bin: { mytool: './src/cli.ts' },
    // exclude: ['cli'],
  },

  // Post-build package validation (install publint and @arethetypeswrong/core as devDependencies).
  publint: true,
  attw: {
    profile: 'esm-only', // use 'node16' for dual ESM+CJS output
    level: 'error',
    enabled: 'ci-only',
  },

  // Uncomment if ESM code uses __dirname/__filename:
  // shims: true,

  // Copy static files into outDir (string, glob, or { from, to, flatten, rename }):
  // copy: ['src/templates'],

  // banner: { js: '/* (c) Example */' },

  // Plugins: Rolldown, most Rollup plugins, unplugin `.rolldown()` variants.
  // plugins: [],

  // Escape hatches (merged over tsdown's computed Rolldown options):
  // inputOptions: {},
  // outputOptions: (options, format) => options,

  // hooks: {
  //   'build:done': async ({ chunks }) => { /* post-process */ },
  // },
})
