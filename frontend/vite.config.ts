import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';

// Development only: where /api requests and the calendar feed (/feed) are forwarded to.
const apiTarget = process.env['JKU_HUB_API'] ?? 'http://127.0.0.1:8321';
// The backend's CSRF check compares Origin with Host, so the Host header must stay as it is.
const proxy = {
  '/api': { target: apiTarget, changeOrigin: false },
  '/feed/': { target: apiTarget, changeOrigin: false },
};

// The build replaces everything in this folder.
const buildDir = process.env['JKU_HUB_BUILD_DIR'] || 'build';

export default defineConfig({
  plugins: [
    tailwindcss(),
    sveltekit({
      compilerOptions: {
        runes: ({ filename }) =>
          filename.split(/[/\\]/).includes('node_modules') ? undefined : true,
      },
      // Pure SPA: FastAPI serves the build and falls back to index.html for unknown paths.
      adapter: adapter({ pages: buildDir, assets: buildDir, fallback: 'index.html', strict: true }),
      // Registered by the app itself (src/lib/state/pwa.svelte.ts), only where browsers allow it.
      serviceWorker: { register: false },
      // Emitted as a <meta> tag: nothing may be loaded from, or sent to, another origin.
      csp: {
        mode: 'hash',
        directives: {
          'default-src': ['self'],
          'script-src': ['self'],
          // SvelteKit's route announcer sets an inline style attribute.
          'style-src': ['self', 'unsafe-inline'],
          'img-src': ['self', 'data:'],
          'connect-src': ['self'],
          'object-src': ['none'],
          'base-uri': ['none'],
          'form-action': ['self'],
        },
      },
    }),
  ],
  server: { host: '127.0.0.1', proxy },
  preview: { host: '127.0.0.1', proxy },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
    expect: { requireAssertions: true },
  },
});
