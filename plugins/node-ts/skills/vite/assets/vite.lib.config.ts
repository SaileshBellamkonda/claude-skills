// vite.config.ts: library-mode template for Vite >= 8.3.5.
// For browser-oriented component or utility libraries. For Node-only packages, prefer tsdown.
//
// Matching package.json (ES + CJS, two entries, "type": "module"):
//   "type": "module",
//   "files": ["dist"],
//   "sideEffects": ["**/*.css"],
//   "exports": {
//     ".":            { "types": "./dist/index.d.ts",  "import": "./dist/index.js",  "require": "./dist/index.cjs" },
//     "./utils":      { "types": "./dist/utils.d.ts",  "import": "./dist/utils.js",  "require": "./dist/utils.cjs" },
//     "./style.css":  "./dist/style.css"
//   }
// Vite does not emit .d.ts. Run `tsc -p tsconfig.build.json --emitDeclarationOnly --outDir dist`
// after `vite build`, or add a declaration plugin.
import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import pkg from './package.json' with { type: 'json' }

// Externalize runtime deps and peers (Vite does not do this automatically in lib mode).
const deps = [
  ...Object.keys(pkg.dependencies ?? {}),
  ...Object.keys(pkg.peerDependencies ?? {}),
]
const isExternal = (id: string): boolean =>
  id.startsWith('node:') || deps.some((d) => id === d || id.startsWith(`${d}/`))

export default defineConfig({
  // Libraries usually have no public/ assets to copy.
  publicDir: false,

  build: {
    lib: {
      entry: {
        index: resolve(import.meta.dirname, 'src/index.ts'),
        utils: resolve(import.meta.dirname, 'src/utils.ts'),
      },
      // Multiple entries: umd/iife are not allowed. Defaults would be ['es', 'cjs'].
      formats: ['es', 'cjs'],
      // [entryName].js for ES, [entryName].cjs for CJS (with "type": "module").
      fileName: (format, entryName) => `${entryName}.${format === 'es' ? 'js' : 'cjs'}`,
      // Extracted CSS file name (-> dist/style.css).
      cssFileName: 'style',
      // name: 'MyLib',   // required only for 'umd' / 'iife' formats
    },
    // Modern consumers bundle again. Keep the output readable and let them minify.
    minify: false,
    sourcemap: true,
    target: 'es2022',
    emptyOutDir: true,
    copyPublicDir: false,
    rolldownOptions: {
      external: isExternal,
      output: {
        // For umd/iife only: globals for externals, e.g. { vue: 'Vue' }
        // globals: {},
        exports: 'named',
      },
    },
  },

  // Browser libs referencing process.env.NODE_ENV: replace it (lib mode does not).
  define: {
    'process.env.NODE_ENV': JSON.stringify(process.env.NODE_ENV ?? 'production'),
  },
})
