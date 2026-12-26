import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  build: { target: 'es2022', chunkSizeWarningLimit: 1500 },
  // Vite's dependency bundling breaks the .wasm lookup inside the MuJoCo package.
  optimizeDeps: { exclude: ['@mujoco/mujoco'] },
  // `replicore view` serves the built page and the run folder. For development, run it too and proxy to it.
  server: { proxy: { '/run': 'http://127.0.0.1:8765' } },
})
