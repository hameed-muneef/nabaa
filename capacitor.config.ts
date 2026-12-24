import type { CapacitorConfig } from '@capacitor/cli';

/**
 * The Android wrapper around the same Vite build.
 *
 * This is its own app and must never borrow Qayyed's app.qayyid or app.qayyid.web.
 * scripts/rename.mjs rewrites the appId with the rest of the name if it ever changes.
 */
const config: CapacitorConfig = {
  appId: 'com.nabaa.app',
  appName: 'نبع',
  webDir: 'dist',
  android: {
    allowMixedContent: false,
    backgroundColor: '#0F1A17',
  },
};

export default config;
