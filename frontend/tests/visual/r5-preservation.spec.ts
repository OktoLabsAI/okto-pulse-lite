import { expect, test, type Locator, type Page } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';

const screenshots = process.env.PULSE_R5_SCREENSHOTS;
const expectLiteHelp = process.env.PULSE_R5_EXPECT_LITE_HELP === '1';
const stages = ['Stories', 'Ideations', 'Refinements', 'Specs', 'Tasks'];
const viewports = {
  desktop: { width: 1440, height: 1000 },
  mobile: { width: 390, height: 844 },
};

async function capture(page: Page, name: string, mask: Locator[] = []) {
  if (screenshots) {
    await mkdir(screenshots, { recursive: true });
    await page.evaluate(() => window.scrollTo(0, window.scrollY));
    await page.screenshot({ path: path.join(screenshots, name + '.png'), animations: 'disabled', mask });
  }
}

async function settleEmptyBoard(page: Page) {
  await expect(page.getByRole('group', { name: 'Board views' })).toBeVisible();
  await expect(page.getByText('No topics yet', { exact: true })).toBeVisible();
  const notice = page.getByRole('button', { name: 'Dismiss notification', exact: true }).first();
  if (await notice.isVisible()) await notice.click({ timeout: 3_000 });
}

async function openBoard(page: Page) {
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', '2026-11-18T00:00:00.000Z');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-18T00:00:00.000Z', skippedAll: true,
      skippedAllAt: '2026-11-18T00:00:00.000Z', tours: {},
    }));
  });
  await page.goto('/');
  const dismiss = page.getByRole('button', { name: 'Not now', exact: true });
  if (await dismiss.isVisible()) await dismiss.click();
  await settleEmptyBoard(page);
  return page.getByRole('group', { name: 'Board views' });
}

async function openMenu(page: Page) {
  const button = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
  await button.click();
  await expect(page.getByRole('button', { name: 'Help', exact: true })).toBeVisible();
}

for (const [variant, viewport] of Object.entries(viewports)) {
  test.describe(variant, () => {
    test.use({ viewport, colorScheme: 'light' });

    test('stage order and navigation', async ({ page }) => {
      const navigation = await openBoard(page);
      const labels = await navigation.getByRole('button').allTextContents();
      expect(labels.map((label) => label.trim())).toEqual(stages);
      for (const stage of stages) {
        const button = navigation.getByRole('button', { name: stage, exact: true });
        if (variant === 'mobile') await button.press('Enter');
        else await button.click();
        await expect(button).toHaveAttribute('aria-pressed', 'true');
        const loading = stage === 'Tasks' ? 'cards' : stage.toLowerCase();
        await expect(page.getByText(`Loading ${loading}...`, { exact: true })).toHaveCount(0);
        await capture(page, `${variant}-${stage.toLowerCase()}`);
      }
    });

    test('keyboard theme toggle persists across reload', async ({ page }) => {
      await openBoard(page);
      await openMenu(page);
      await page.getByRole('button', { name: 'Dark Mode', exact: true }).press('Enter');
      await expect(page.locator('html')).toHaveClass(/\bdark\b/);
      await page.reload();
      await settleEmptyBoard(page);
      await expect(page.locator('html')).toHaveClass(/\bdark\b/);
      await capture(page, `${variant}-dark-board`);
      await openMenu(page);
      await capture(page, `${variant}-dark-header-menu`);
      await page.getByRole('button', { name: 'Light Mode', exact: true }).press('Enter');
      await expect(page.locator('html')).not.toHaveClass(/\bdark\b/);
    });

    test('Agents preserves key setup and board access', async ({ page }) => {
      await openBoard(page);
      await openMenu(page);
      const presets = page.getByRole('button', { name: 'Presets', exact: true });
      if (expectLiteHelp) await expect(presets).toHaveCount(0);
      else await expect(presets).toBeVisible();
      await page.getByRole('button', { name: 'Agents', exact: true }).press('Enter');
      const agents = page.locator('[data-tour-id="agents.modal.entry"]');
      await expect(agents.getByRole('heading', { name: 'Agents' })).toBeVisible();
      const create = agents.getByRole('button', { name: 'New Agent' });
      await expect(create).toBeEnabled();
      await create.press('Enter');
      await expect(agents.getByRole('button', { name: 'Create Agent' })).toBeEnabled();
      await expect(agents.getByPlaceholder('Ex: Claude Assistant')).toBeVisible();
      if (expectLiteHelp) await expect(agents.getByText('Permission Preset', { exact: true })).toHaveCount(0);
      else await expect(agents.getByText('Permission Preset', { exact: true })).toBeVisible();
      await capture(page, `${variant}-agents-key-setup`);
      await agents.getByRole('button', { name: 'Cancel' }).press('Enter');
      await agents.getByRole('button', { name: 'Board Access' }).press('Enter');
      await expect(agents.getByText('Board ID:', { exact: true })).toBeVisible();
      await expect(agents.getByRole('button', { name: 'Grant Access' })).toBeVisible();
      await expect(agents.getByText('Loading...', { exact: true })).toHaveCount(0);
      await capture(page, `${variant}-agents-board-access`, [agents.locator('code').first()]);
    });

    for (const [entry, panel] of [
      ['Board', 'board-settings'],
      ['Guidelines', 'guidelines'],
      ['Design System', 'design-system'],
      ['Knowledge Graph', 'knowledge-graph'],
      ['Analytics', 'analytics'],
      ['Help', 'help'],
      ['About', 'about'],
    ]) {
      test(`header opens ${entry}`, async ({ page }) => {
        await openBoard(page);
        await openMenu(page);
        if (entry === 'Board') await capture(page, `${variant}-header-menu`);
        const item = page.getByRole('button', { name: entry, exact: true });
        if (variant === 'mobile') await item.press('Enter');
        else await item.click();
        if (entry === 'Board') {
          await expect(page.getByTestId('board-settings-modal')).toBeVisible();
          await expect(page.getByRole('tab', { name: 'Board Config' })).toBeVisible();
          await capture(page, `${variant}-${panel}`);
          const policy = page.getByTestId('reviewer-separation-mode');
          await policy.scrollIntoViewIfNeeded();
          await expect(policy).toBeInViewport();
          await capture(page, `${variant}-reviewer-policy`);
          return;
        } else if (entry === 'About') {
          await expect(page.getByText('Elastic License 2.0', { exact: false }).first()).toBeVisible();
          if (expectLiteHelp) {
            await expect(page.getByRole('heading', { name: 'Pulse Lite', exact: true })).toBeVisible();
            await expect(page.getByText(/Local edition · v\d+\.\d+\.\d+/)).toBeVisible();
          }
        } else if (entry === 'Help') {
          await expect(page.getByRole('button', { name: 'Close help', exact: true })).toBeVisible();
          if (variant === 'mobile') {
            await page.getByRole('combobox', { name: 'Help topic' }).selectOption({ label: 'Quickstart' });
          } else {
            await page.getByRole('button', { name: 'Quickstart', exact: true }).click();
          }
          if (expectLiteHelp) await expect(page.getByRole('heading', { name: 'Welcome to Pulse Lite' })).toBeVisible();
        } else if (entry === 'Analytics') {
          await expect(page.getByText('Conversion Funnel', { exact: true })).toBeVisible();
        } else if (entry === 'Knowledge Graph' && expectLiteHelp) {
          await expect(page.getByRole('heading', { name: /Knowledge Graph/i }).first()).toBeVisible();
          await expect(page.getByTestId('kg-empty-yet')).toBeVisible();
        } else {
          await expect(page.getByRole('heading', { name: new RegExp(entry, 'i') }).first()).toBeVisible();
        }
        await capture(page, `${variant}-${panel}`);
      });
    }
  });
}
