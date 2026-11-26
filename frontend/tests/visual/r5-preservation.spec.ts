import { expect, test, type Locator, type Page } from '@playwright/test';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

const screenshots = process.env.PULSE_R5_SCREENSHOTS;
const expectLiteHelp = process.env.PULSE_R5_EXPECT_LITE_HELP === '1';
const colorScheme = process.env.PULSE_R5_DARK_CAPTURES === '1' ? 'dark' : 'light';
const stages = ['Stories', 'Ideations', 'Refinements', 'Specs', 'Tasks'];
const helpTopics = [
  'Guided Tours', 'Quickstart', 'Agents & MCP', 'Ideations', 'Refinements', 'Code Traceability',
  'Specs', 'Spec validation', 'Spec coverage', 'Task progress', 'Delivery status', 'Task requirements',
  'Questions and recommendations', 'Tasks (Kanban)', 'Bug tracking', 'Analytics', 'Guidelines',
  'Policy Governance', 'Semantic guideline metrics', 'Governance & rules', 'Knowledge Graph',
  'Board Settings', 'Requirement lint', 'Curated Spec Checklist',
];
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

async function openBoard(page: Page, theme: 'dark' | 'light' = colorScheme) {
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
  const document = page.locator('html');
  if (theme === 'dark') await expect(document).toHaveClass(/\bdark\b/);
  else await expect(document).not.toHaveClass(/\bdark\b/);
  return page.getByRole('group', { name: 'Board views' });
}

async function openMenu(page: Page) {
  const button = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
  await button.click();
  await expect(page.getByRole('button', { name: 'Help', exact: true })).toBeVisible();
}

async function verifyBoardSettingsKeyboard(page: Page, variant: string) {
  const board = page.getByRole('dialog', { name: 'Board', exact: true });
  const close = board.getByRole('button', { name: 'Close board settings' });
  const tabs = board.getByRole('tablist', { name: 'Board settings sections' });
  const config = tabs.getByRole('tab', { name: 'Board Config' });
  const defaults = tabs.getByRole('tab', { name: 'Global Default' });
  const defaultConfigPath = '/api/v1/default-board-config/active';
  const reads: string[] = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname === defaultConfigPath) reads.push(request.method());
  });

  await expect(close).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(config).toBeFocused();
  await page.keyboard.press('ArrowRight');
  await expect(defaults).toBeFocused();
  await expect(config).toHaveAttribute('aria-selected', 'true');
  await expect(config).toHaveAttribute('tabindex', '-1');
  await expect(board.getByRole('tabpanel', { name: 'Board Config' })).toBeVisible();
  expect(reads).toEqual([]);

  const activeDefault = page.waitForResponse(response => new URL(response.url()).pathname === defaultConfigPath);
  await page.keyboard.press('Enter');
  await expect(defaults).toHaveAttribute('aria-selected', 'true');
  const panel = board.getByRole('tabpanel', { name: 'Global Default' });
  await expect(panel.getByTestId('default-board-config-panel')).toBeVisible();
  expect((await activeDefault).status()).toBe(200);
  await expect(panel).toHaveAttribute('id', (await defaults.getAttribute('aria-controls'))!);
  await page.keyboard.press('Tab');
  await expect(panel).toBeFocused();
  const defaultConfig = panel.getByTestId('default-board-config-panel');
  const actionIds = ['board_config-export', 'board_config-import', 'dbc-discard-template', 'dbc-save-template'];
  for (const id of actionIds) await expect(defaultConfig.getByTestId(id)).toBeVisible();
  const viewport = page.viewportSize()!;
  for (const width of variant === 'mobile' ? [viewport.width, 320] : [viewport.width]) {
    if (width !== viewport.width) await page.setViewportSize({ ...viewport, width });
    await expect.poll(() => defaultConfig.evaluate((element, ids) => {
      const content = element.getBoundingClientRect();
      return ids.filter(id => {
        const action = element.querySelector(`[data-testid="${id}"]`)!.getBoundingClientRect();
        return action.left < content.left - 1 || action.right > content.right + 1;
      });
    }, actionIds), { message: `Global Default actions fit at ${width}px` }).toEqual([]);
  }
  if (variant === 'mobile') await page.setViewportSize(viewport);
  await capture(page, `${variant}-global-default-keyboard`);
  await page.keyboard.press('Shift+Tab');
  await expect(defaults).toBeFocused();

  await page.keyboard.press('Home');
  await expect(config).toBeFocused();
  await page.keyboard.press('Space');
  await expect(config).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('End');
  await expect(defaults).toBeFocused();
  await page.keyboard.press('ArrowLeft');
  await expect(config).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(board).toBeHidden();
  await expect(page.getByRole('button', { name: 'Board and application menu' })).toBeFocused();
}

async function verifyHelpTopics(page: Page, variant: string) {
  const help = page.getByRole('dialog', { name: 'Help Guide', exact: true });
  const selector = help.getByRole('combobox', { name: 'Help topic' });
  const navigation = help.getByRole('navigation');
  const visibleTopics = variant === 'mobile' ? selector.getByRole('option') : navigation.getByRole('button');
  expect((await visibleTopics.allTextContents()).map(topic => topic.trim())).toEqual(helpTopics);

  const renderedTopics: Record<string, string> = {};
  for (const topic of helpTopics) {
    if (variant === 'mobile') await selector.selectOption({ label: topic });
    else await navigation.getByRole('button', { name: topic, exact: true }).click();
    await expect(help.getByRole('heading', { level: 3, name: topic, exact: true }).first()).toBeVisible();
    if (topic === 'Guided Tours') {
      const tours = help.getByTestId('guided-tours-panel');
      await expect(tours.getByRole('button', { name: 'Restart all', exact: true })).toBeVisible();
      await expect(tours.getByRole('button', { name: 'Undo Skip all', exact: true })).toBeVisible();
      await expect(tours.getByRole('article').first()).toBeVisible();
      continue;
    }
    const content = help.locator('.prose');
    await expect(content.getByRole('heading').first()).toBeVisible();
    renderedTopics[topic] = (await content.innerText()).trim().replace(/\s+/g, ' ');
    if (topic === 'Quickstart') {
      if (expectLiteHelp) {
        await expect(content.getByRole('heading', { name: 'Welcome to Pulse Lite' })).toBeVisible();
        await expect(content).toContainText('based on Okto Pulse');
      }
      await capture(page, `${variant}-help`);
    }
    if (topic === 'Bug tracking' || topic === 'Governance & rules') {
      await capture(page, `${variant}-help-${topic === 'Bug tracking' ? 'bug' : 'governance'}`);
    }
  }
  if (screenshots) {
    await writeFile(path.join(screenshots, `${variant}-help-topics.json`), JSON.stringify(renderedTopics, null, 2) + '\n');
  }
  await page.keyboard.press('Escape');
  await expect(help).toBeHidden();
}

for (const [variant, viewport] of Object.entries(viewports)) {
  test.describe(variant, () => {
    test.use({ viewport, colorScheme });

    test('stage order and navigation', async ({ page }) => {
      const navigation = await openBoard(page);
      const labels = await navigation.getByRole('button').allTextContents();
      expect(labels.map((label) => label.trim())).toEqual(stages);
      if (variant === 'mobile') {
        await page.getByTitle('Hide sidebar', { exact: true }).click();
        await expect(page.getByTitle('Show sidebar', { exact: true })).toBeVisible();
      }
      for (const stage of stages) {
        const button = navigation.getByRole('button', { name: stage, exact: true });
        if (variant === 'mobile') {
          await button.scrollIntoViewIfNeeded();
          await button.press('Enter');
        } else await button.click();
        await expect(button).toHaveAttribute('aria-pressed', 'true');
        const loading = stage === 'Tasks' ? 'Loading cards…' : `Loading ${stage.toLowerCase()}...`;
        await expect(page.getByText(loading, { exact: true })).toHaveCount(0);
        await expect(button).toBeInViewport({ ratio: 0.9 });
        await capture(page, `${variant}-${stage.toLowerCase()}`);
      }
    });

    test('keyboard theme toggle persists across reload', async ({ page }) => {
      await page.emulateMedia({ colorScheme: 'light' });
      await openBoard(page, 'light');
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
      await expect(agents.getByText('Local Agent', { exact: true })).toBeVisible();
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
      await expect(agents.getByText('Local Agent', { exact: true })).toBeVisible();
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
        if (entry === 'Knowledge Graph') test.setTimeout(45_000);
        await openBoard(page);
        await openMenu(page);
        if (entry === 'Board') await capture(page, `${variant}-header-menu`);
        const item = page.getByRole('button', { name: entry, exact: true });
        const graphResponse = entry === 'Knowledge Graph'
          ? page.waitForResponse(response => response.request().method() === 'GET'
            && /^\/api\/v1\/kg\/boards\/[^/]+\/graph$/.test(new URL(response.url()).pathname), { timeout: 25_000 })
          : null;
        if (variant === 'mobile') await item.press('Enter');
        else await item.click();
        if (entry === 'Board') {
          await expect(page.getByTestId('board-settings-modal')).toBeVisible();
          await expect(page.getByRole('tab', { name: 'Board Config' })).toBeVisible();
          await capture(page, `${variant}-${panel}`);
          if (screenshots) {
            await page.getByRole('tablist', { name: 'Board settings sections' }).screenshot({
              path: path.join(screenshots, `${variant}-board-tabs.png`), animations: 'disabled',
            });
          }
          const policy = page.getByTestId('reviewer-separation-mode');
          await policy.scrollIntoViewIfNeeded();
          await expect(policy).toBeInViewport();
          await capture(page, `${variant}-reviewer-policy`);
          if (expectLiteHelp) {
            await page.getByRole('button', { name: 'Close board settings' }).focus();
            await verifyBoardSettingsKeyboard(page, variant);
          }
          return;
        } else if (entry === 'About') {
          const product = page.getByRole('heading', { name: 'Okto Pulse', exact: true });
          await expect(product).toBeVisible();
          if (expectLiteHelp) {
            await expect(page.getByText('Pulse Lite · Local edition · v0.4.3')).toBeVisible();
          } else {
            await expect(page.getByText('Community Edition — v0.4.3')).toBeVisible();
          }
          await expect(page.getByText('Powered by Okto Grafx')).toBeVisible();
          await expect(page.getByRole('heading', { name: 'License — Elastic License 2.0', exact: true })).toBeVisible();
          await expect(page.getByRole('heading', { name: 'Trademark Policy', exact: true })).toBeVisible();
          await expect(page.getByRole('heading', { name: 'Contributions — CLA', exact: true })).toBeVisible();
          await expect(page.getByRole('link', { name: 'github.com/OktoLabsAI/okto-pulse', exact: true }))
            .toHaveAttribute('href', 'https://github.com/OktoLabsAI/okto-pulse');
          await capture(page, `${variant}-${panel}`);
          if (expectLiteHelp && variant === 'mobile') {
            await page.setViewportSize({ width: 390, height: 320 });
            const about = page.getByRole('dialog', { name: 'About Okto Pulse' });
            const bounds = await about.boundingBox();
            expect(bounds).not.toBeNull();
            expect(bounds!.y).toBeGreaterThanOrEqual(0);
            expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(320);
            const close = about.getByRole('button', { name: 'Close About' });
            const content = about.getByRole('region', { name: 'About and licensing information' });
            await expect(close).toBeInViewport();
            await expect(close).toBeFocused();
            await page.keyboard.press('Tab');
            await expect(content).toBeFocused();
            await page.keyboard.press('End');
            await expect(about.getByRole('link', { name: 'github.com/OktoLabsAI/okto-pulse' })).toBeInViewport();
            await expect(close).toBeInViewport();
            await capture(page, 'short-mobile-about-license-end');
            await page.keyboard.press('Home');
            await expect(product).toBeInViewport();
            await capture(page, 'short-mobile-about-license-start');
          }
          await page.keyboard.press('Escape');
          await expect(product).toBeHidden();
          if (expectLiteHelp) {
            await expect(page.getByRole('button', { name: 'Board and application menu' })).toBeFocused();
          }
          return;
        } else if (entry === 'Help') {
          await verifyHelpTopics(page, variant);
          return;
        } else if (entry === 'Analytics') {
          await expect(page.getByText('Conversion Funnel', { exact: true })).toBeVisible();
        } else if (entry === 'Guidelines') {
          await expect(page.getByRole('heading', { name: /Guidelines/i }).first()).toBeVisible();
          await expect(page.getByText('No global guidelines yet', { exact: true })).toBeVisible();
        } else if (entry === 'Design System') {
          await expect(page.getByRole('heading', { name: 'Design System', exact: true })).toBeVisible();
          await expect(page.getByText('No global Design Systems yet.', { exact: true })).toBeVisible();
          if (expectLiteHelp && variant === 'mobile') {
            const panel = page.getByTestId('design-system-panel');
            const search = panel.getByPlaceholder('Search', { exact: true });
            for (const width of [320, viewport.width]) {
              await page.setViewportSize({ ...viewport, width });
              await expect.poll(() => search.evaluate(element => {
                const { left, right, width } = element.getBoundingClientRect();
                return width > 0 && left >= 0 && right <= window.innerWidth;
              }), { message: `Design System search fits at ${width}px` }).toBe(true);
            }
            await panel.getByRole('button', { name: 'New design system', exact: true }).focus();
            await page.keyboard.press('Tab');
            await expect(search).toBeFocused();
            await page.keyboard.type('Unmatched design system');
            await expect(panel.getByText('No matching Design Systems', { exact: true })).toBeVisible();
            await search.fill('');
            await expect(panel.getByText('No global Design Systems yet.', { exact: true })).toBeVisible();
          }
        } else if (graphResponse) {
          const response = await graphResponse;
          expect(response.status()).toBe(200);
          expect(await response.json()).toMatchObject({ nodes: [], edges: [], next_cursor: null });
          await expect(page.getByRole('heading', { name: /Knowledge Graph/i }).first()).toBeVisible();
          await expect(page.getByTestId('kg-empty-yet')).toBeVisible();
          if (screenshots) {
            await mkdir(screenshots, { recursive: true });
            const timing = response.request().timing();
            await writeFile(path.join(screenshots, `${variant}-knowledge-graph-read.json`), JSON.stringify({
              status: response.status(), elapsed_ms: Math.round(timing.responseEnd), nodes: 0, edges: 0,
            }) + '\n');
          }
        } else {
          await expect(page.getByRole('heading', { name: new RegExp(entry, 'i') }).first()).toBeVisible();
        }
        await capture(page, `${variant}-${panel}`);
      });
    }
  });
}
