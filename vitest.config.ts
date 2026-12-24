import { defineConfig } from 'vitest/config';

// Unit tests live beside the code in src/**. Browser journeys live in tests/e2e under Playwright.
export default defineConfig({
  test: {
    include: ['src/**/*.test.{ts,tsx}'],
    environment: 'node',
  },
});
