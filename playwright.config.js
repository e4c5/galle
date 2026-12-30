import { defineConfig, devices } from '@playwright/test';

const PORT = process.env.E2E_PORT || 8765;
// Set PLAYWRIGHT_CHROMIUM_PATH to use a Chromium that is already installed
// instead of the one `npx playwright install` downloads.
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH || undefined;

export default defineConfig({
  testDir: 'e2e',
  // The tests share one database, so they run one after another.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: 'off',
    ...devices['Desktop Chrome'],
    launchOptions: executablePath ? { executablePath } : {},
  },
  webServer: {
    command: `bash e2e/serve.sh ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/me/`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
