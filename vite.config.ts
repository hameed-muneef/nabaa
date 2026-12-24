import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

// The single source of the app version is package.json, injected at build time.
const appVersion = JSON.parse(readFileSync(resolve(process.cwd(), 'package.json'), 'utf8'))
  .version as string;

export default defineConfig({
  define: { __APP_VERSION__: JSON.stringify(appVersion) },
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg'],
      manifest: {
        id: '/',
        name: 'نبع',
        short_name: 'نبع',
        description: 'فرز أولي لمواقع حفر آبار المياه الجوفية في شمال اليمن، يعمل دون شبكة',
        lang: 'ar',
        dir: 'rtl',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        background_color: '#F6F4EF',
        theme_color: '#0F766E',
        icons: [{ src: '/favicon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,woff,woff2}'],
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        navigateFallbackDenylist: [/^\/api\//],
      },
      devOptions: { enabled: true, type: 'module' },
    }),
  ],
  build: {
    // The Android System WebView on the oldest phones this app targets (minSdk 24) can be old.
    // Vite's default target emits syntax that an old WebView cannot parse and shows a blank screen.
    target: ['chrome64', 'es2017'],
    chunkSizeWarningLimit: 700,
  },
  server: { host: '0.0.0.0', port: 3000 },
});
