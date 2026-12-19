import { defineConfig, devices } from '@playwright/test';

/**
 * Real-backend Playwright config.
 * Expects backend running on :8000 against the TEST schema (never demo data)
 * and frontend built/served on :3000 with VITE_USE_MOCKS=false.
 */
export default defineConfig({
  testDir: './e2e',
  testMatch: /real\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45_000,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:3000',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
