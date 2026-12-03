// vite.config.ts: application (SPA) template for Vite >= 8.3.5 (Rolldown + Oxc).
// Copy to the project root, delete what you don't need, add your framework plugin.
import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
// import react from '@vitejs/plugin-react'   // or: import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  // .env files are NOT in process.env while the config runs. loadEnv reads them.
  // The '' prefix loads every key. Use them here only. Never forward the whole object to the client.
  const env = loadEnv(mode, process.cwd(), '')

  return {
    // Public base path. Use '/sub/' for sub-path deploys, './' for relocatable builds.
    base: env.APP_BASE ?? '/',

    plugins: [
      // react(),
    ],

    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
      // Built-in tsconfig "paths" support (replaces the vite-tsconfig-paths plugin).
      tsconfigPaths: true,
    },

    // Compile-time constants. Values are code, so JSON.stringify strings.
    // Declare them in a .d.ts file:  declare const __APP_VERSION__: string
    define: {
      __APP_VERSION__: JSON.stringify(process.env.npm_package_version ?? '0.0.0'),
    },

    // Oxc replaces the deprecated `esbuild` option. Usually framework plugins set JSX for you.
    // oxc: { jsx: { runtime: 'automatic', importSource: 'react' } },

    // Only VITE_* variables reach import.meta.env in client code (they are public!).
    envPrefix: 'VITE_',

    server: {
      port: 5173,
      strictPort: false,
      host: false, // true = listen on all addresses (LAN, containers)
      // Extra hostnames allowed to reach the dev server (DNS-rebinding protection). Avoid `true`.
      allowedHosts: env.DEV_ALLOWED_HOST ? [env.DEV_ALLOWED_HOST] : [],
      proxy: {
        '/api': {
          target: env.API_ORIGIN || 'http://localhost:3000',
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ''),
        },
      },
      // Behind a reverse proxy or container port mapping: server.ws.clientPort (8.1+).
      // ws: { clientPort: 443 },
      warmup: {
        clientFiles: ['./src/main.ts'],
      },
    },

    preview: {
      port: 4173,
    },

    build: {
      // Default 'baseline-widely-available' (Chrome/Edge 111, Firefox 114, Safari 16.4).
      target: 'baseline-widely-available',
      outDir: 'dist',
      sourcemap: mode === 'production' ? 'hidden' : true, // 'hidden' = maps for error tracking, no URL comment
      // minify: 'oxc' (default), cssMinify: 'lightningcss' (default)
      chunkSizeWarningLimit: 500,
      rolldownOptions: {
        output: {
          // Replaces manualChunks (object form removed, function form deprecated).
          codeSplitting: {
            groups: [
              { name: 'vendor', test: /[\\/]node_modules[\\/]/, priority: 10 },
            ],
          },
          // Drop console.* in production builds (Oxc minifier options).
          minify: mode === 'production' ? { compress: { dropConsole: true } } : undefined,
        },
      },
    },

    // Pre-bundle deps that are discovered late (avoids reload loops in dev).
    optimizeDeps: {
      include: [],
    },

    css: {
      devSourcemap: true,
      // preprocessorOptions: { scss: { additionalData: `@use "@/styles/vars" as *;` } },
    },
  }
})
