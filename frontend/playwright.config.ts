import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { defineConfig } from '@playwright/test';

const port = 18112;
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: 'tests/e2e',
  outputDir: '../output/playwright/test-results',
  use: { baseURL, viewport: { width: 1440, height: 900 }, trace: 'retain-on-failure' },
  webServer: {
    command: `uv run pulse-lite serve --port ${port}`,
    cwd: '..',
    env: { PULSE_LITE_HOME: mkdtempSync(join(tmpdir(), 'pulse-lite-ui-')) },
    url: baseURL,
  },
});
