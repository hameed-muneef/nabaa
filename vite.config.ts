import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

// The single source of the app version is package.json, injected at build time.
const appVersion = JSON.parse(readFileSync(resolve(process.cwd(), 'package.json'), 'utf8'))
  .version as string;

/**
 * الحزمة الافتراضية وحدها تُحفظ مسبقًا: واحدة لا كل ما في المجلد، فإضافة منطقة
 * ثالثة لا تُثقل أول تشغيل. وحفظها يستحق كلفته: في APK تُضغط الحزمة إلى نحو
 * 0.6 ميغابايت، وثمنها أن التطبيق يعمل بلا شبكة من أول تشغيل لا بعد أول فتح.
 */
const packagesDir = resolve(process.cwd(), 'public/packages');
const packageFiles = existsSync(packagesDir)
  ? readdirSync(packagesDir).filter((name) => name.endsWith('.nabaa.json'))
  : [];
const DEFAULT_PACKAGE_FILE =
  process.env.VITE_DEFAULT_PACKAGE_FILE ?? 'sanaa-basin-01.nabaa.json';
if (packageFiles.length > 0 && !packageFiles.includes(DEFAULT_PACKAGE_FILE)) {
  throw new Error(
    `الحزمة الافتراضية المحفوظة مسبقًا غير موجودة: ${DEFAULT_PACKAGE_FILE}. ` +
      `المتاح: ${packageFiles.join(', ')}. اضبط VITE_DEFAULT_PACKAGE_FILE.`,
  );
}
export default defineConfig({
  // نسبي: نفس البناء يعمل على جذر النطاق وداخل مجلد فرعي (GitHub Pages أو أي مضيف ثابت).
  base: './',
  define: { __APP_VERSION__: JSON.stringify(appVersion) },
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg', 'icon-192.png', 'icon-512.png'],
      manifest: {
        id: './',
        name: 'نبع',
        short_name: 'نبع',
        description: 'فرز أولي لمواقع حفر آبار المياه الجوفية في شمال اليمن، يعمل دون شبكة',
        lang: 'ar',
        dir: 'rtl',
        start_url: './',
        scope: './',
        display: 'standalone',
        background_color: '#F6F4EF',
        theme_color: '#0F766E',
        // PNG 192 و512: شرط التثبيت على أندرويد، وأيقونة الشاشة الرئيسية على iOS.
        icons: [
          { src: './icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: './icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: './icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          { src: './favicon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' },
        ],
      },
      workbox: {
        // ما يجب أن يعمل بلا شبكة: هيكل التطبيق، وحزمة المنطقة، وطبقاتها المتجهة والصورية.
        // صور القمر الصناعي والخرائط الأساسية ليست هنا: تأتي من الشبكة وتُحفظ بالتراكم أدناه.
        globPatterns: ['**/*.{js,css,html,svg,woff,woff2}', 'layers/*', 'templates/*'],
        // حزمة واحدة فقط: الافتراضية. غيرها يُجلب عند فتحه ويُحفظ بالتراكم أدناه.
        additionalManifestEntries: packageFiles.includes(DEFAULT_PACKAGE_FILE)
          ? [{ url: `packages/${DEFAULT_PACKAGE_FILE}`, revision: null }]
          : [],
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        navigateFallbackDenylist: [/\/api\//],
        runtimeCaching: [
          {
            // حزمة منطقة فُتحت مرة: تبقى على الجهاز، فلا تُنزّل مرتين. أول فتح
            // ينزّلها بتقدّم ظاهر، وبعدها تعمل بلا شبكة.
            urlPattern: /\/packages\/[^/]+\.nabaa\.json$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'nabaa-packages',
              expiration: { maxEntries: 8, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
          {
            // ملف الملوحة الوطني: ليس في التثبيت المسبق (941 كيلوبايت لا تُدفع لمن
            // لا يسأل)، ويُحفظ بعد أول قراءة فيعمل بلا شبكة بعدها.
            urlPattern: /\/data\/national-water-quality\.nwq\.json$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'nabaa-water-quality',
              expiration: { maxEntries: 1, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
          {
            // آبار المراجعة: الشبكة أولًا، وآخر ما وصل يُخدَم عند انقطاعها.
            urlPattern: /\/api\/v1\//,
            handler: 'NetworkFirst',
            options: {
              cacheName: 'nabaa-api',
              networkTimeoutSeconds: 4,
              expiration: { maxEntries: 40, maxAgeSeconds: 60 * 60 * 24 * 7 },
            },
          },
          {
            // بلاطات الخريطة الأساسية: تُحفظ كل بلاطة رآها، فلا تعود فارغة بلا شبكة.
            // ما لم يُرَ لا يُحفظ: هذا حدّ حقيقي لا يُخفى.
            urlPattern: /^https:\/\/(server\.arcgisonline\.com|[a-c]\.tile\.opentopomap\.org|tile\.openstreetmap\.org)\//,
            handler: 'CacheFirst',
            options: {
              cacheName: 'nabaa-tiles',
              expiration: { maxEntries: 600, maxAgeSeconds: 60 * 60 * 24 * 30 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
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
