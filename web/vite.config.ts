import { defineConfig } from 'vite';
// The built screen goes into the Python package, which serves it (interfaces/screen/serve.py).
export default defineConfig({ base: './', esbuild: { jsx: 'automatic' }, build: { outDir: '../interfaces/screen/screen', emptyOutDir: true } });
