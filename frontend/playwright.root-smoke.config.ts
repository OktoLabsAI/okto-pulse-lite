import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: /(?:^|[\\/])(?:explore2?|test_kg)\.spec\.ts$/,
  workers: 1,
  timeout: 75_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: process.env.E2E_BASE_URL,
    viewport: { width: 1440, height: 960 },
    screenshot: 'only-on-failure',
  },
});
