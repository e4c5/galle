import { defineConfig, devices } from '@playwright/test';
import fs from 'node:fs';

const PORT = process.env.E2E_PORT || 8765;
// Use a pre-installed Chromium when one is provided (CI images, sandboxes).
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH
  || (fs.existsSync('/opt/pw-browsers/chromium') ? '/opt/pw-browsers/chromium' : undefined);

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
