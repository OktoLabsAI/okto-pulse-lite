import { writeFile } from 'node:fs/promises';
import { expect, test, type Locator, type Page } from '@playwright/test';

const specTitle = 'Delivery progress fixture';
const oldSpecTitle = 'Empty delivery scope fixture';
const bugTitle = 'Fix empty search regression';
const tagged = process.env.PULSE_ANALYTICS_BASELINE === '1';

async function boardPath(page: Page) {
  const response = await page.request.get('/api/v1/boards');
  expect(response.ok()).toBe(true);
  const boards: { id: string; name: string }[] = await response.json();
  const board = boards.find(({ name }) => name === 'My Board');
  expect(board).toBeDefined();
  return `/analytics/boards/${board!.id}`;
}

test.beforeEach(async ({ page }) => {
  test.skip(process.env.PULSE_INSTALLED_ANALYTICS !== '1', 'Requires the disposable analytics fixtures');
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
});

test('analytics menu, filters and entity links preserve the native drilldowns', async ({ page }, info) => {
  test.setTimeout(90_000);
  const board = await boardPath(page);
  await page.goto('/?accept_terms=1');
  await page.getByRole('banner').getByRole('button').filter({ has: page.locator('svg.lucide-menu') }).click();
  await page.getByRole('button', { name: 'Analytics', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Conversion Funnel' })).toBeVisible();
  const specsKpi = page.locator('[data-tour-id="metrics.overview.summary"]')
    .getByText('Specs', { exact: true }).locator('../..');
  await expect(specsKpi.getByText('3', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '7d', exact: true }).click();
  await expect(specsKpi.getByText('2', { exact: true })).toBeVisible();
  const period = new URL(page.url()).search;
  expect(period).toMatch(/^\?from=\d{4}-\d{2}-\d{2}&to=\d{4}-\d{2}-\d{2}$/);
  await page.screenshot({ path: info.outputPath('overview.png') });

  await page.getByRole('button', { name: /My Board/ }).filter({ has: page.getByRole('heading', { name: 'My Board', exact: true }) }).click();
  await expect(page).toHaveURL(url => url.pathname === board && url.search === period);
  const drilldown = page.locator('#analytics-entity-drilldown');
  const search = drilldown.getByPlaceholder('Search by title...');
  await expect(drilldown.getByRole('cell', { name: specTitle, exact: true })).toBeVisible();
  await expect(drilldown.getByRole('cell', { name: oldSpecTitle, exact: true })).toHaveCount(0);
  await search.fill('Empty delivery');
  await expect(drilldown.getByRole('cell', { name: oldSpecTitle, exact: true })).toBeVisible();
  await expect(drilldown.getByRole('cell', { name: specTitle, exact: true })).toHaveCount(0);
  await search.fill('Delivery progress');
  await drilldown.getByRole('cell', { name: specTitle, exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === `${board}/entities/spec/progress-fixture-spec` && url.search === period);
  await expect(page.getByRole('heading', { name: specTitle, exact: true })).toBeVisible();
  const criterionCount = tagged ? 2 : 3;
  await expect(page.getByRole('heading', { name: `AC Coverage (2/${criterionCount})` })).toBeVisible();
  await expect(page.getByText('Persist the record', { exact: true })).toBeVisible();
  if (!tagged) await expect(page.getByText('Expose the saved record in search', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: specTitle, exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('spec-detail.png') });

  await page.goBack();
  await expect(page).toHaveURL(url => url.pathname === board && url.search === period);
  await drilldown.getByRole('button', { name: 'Tasks', exact: true }).click();
  await drilldown.getByRole('cell', { name: bugTitle, exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === `${board}/entities/card/progress-fixture-bug`);
  await expect(page.getByRole('heading', { name: bugTitle, exact: true })).toBeVisible();
  await expect(page.getByText('In Progress', { exact: true })).toBeVisible();
  await expect(page.getByText('bug', { exact: true })).toBeVisible();

  await page.goBack();
  await drilldown.getByRole('button', { name: 'Ideations', exact: true }).click();
  await drilldown.getByRole('cell', { name: 'Search history proposal', exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === `${board}/entities/ideation/analytics-idea`);
  await expect(page.getByRole('heading', { name: 'Search history proposal', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Derivation Summary', exact: true })).toBeVisible();

  await page.goto(`${board}/entities/refinement/analytics-refinement${period}`);
  await expect(page.getByRole('heading', { name: 'Search history scope', exact: true })).toBeVisible();
  await expect(page.getByText('Find the latest saved record', { exact: true })).toBeVisible();
});

test('board analytics exposes coverage obligations and delivery status', async ({ page }, info) => {
  test.setTimeout(90_000);
  const board = await boardPath(page);
  await page.goto(`${board}?accept_terms=1`);
  const readiness = page.getByRole('region', { name: 'Spec & Policy Readiness' });
  const validation = readiness.getByRole('row').filter({ hasText: specTitle });
  await expect(validation.getByRole('cell', { name: 'missing', exact: true })).toBeVisible();
  await readiness.screenshot({ path: info.outputPath('readiness.png') });

  const coverage = page.getByRole('region', { name: 'Canonical Coverage & Traceability' });
  await coverage.getByRole('button', { name: 'Open full view' }).click();
  const fullCoverage = page.getByTestId('canonical-coverage-full-view');
  const summary = fullCoverage.getByRole('table', { name: 'Canonical coverage by obligation type' });
  const count = tagged ? '3' : '4';
  await expect(summary.getByRole('row', { name: /Acceptance Criteria/ }).getByRole('cell'))
    .toHaveText(['Available', count, count, '0', '0', '100%']);
  await expect(summary.getByRole('row', { name: /Test Scenario/ }).getByRole('cell'))
    .toHaveText(['Available', '3', '3', '0', '0', '100%']);
  await expect(summary.getByRole('row', { name: /Functional Requirement/ }).getByText('N/A')).toBeVisible();
  await fullCoverage.getByRole('textbox', { name: 'Search coverage' }).fill('Delivery progress');
  await expect(fullCoverage.getByTestId('coverage-spec-row')).toHaveCount(1);
  const result = fullCoverage.getByTestId('coverage-spec-row');
  await result.getByRole('button', { name: /Delivery progress fixture/ }).click();
  await expect(result.getByText('criterion-done', { exact: true })).toBeVisible();
  await expect(result.getByText('scenario-shared', { exact: true })).toBeVisible();
  await result.screenshot({ path: info.outputPath('coverage.png') });
  await result.getByRole('button', { name: 'Open Spec', exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === `${board}/canonical-coverage/specs/progress-fixture-spec`);
  await page.reload();
  await expect(fullCoverage.getByTestId('coverage-spec-row')).toHaveCount(1);
  await expect(fullCoverage.getByRole('textbox', { name: 'Search coverage' })).toHaveValue('progress-fixture-spec');
  await fullCoverage.getByRole('button', { name: 'Back to Board Analytics' }).click();

  const delivery = page.getByRole('region', { name: 'Delivery Intelligence' });
  if (!tagged) {
    await delivery.getByText('Recorded scope progress', { exact: true }).click();
    const rollup = delivery.getByRole('region', { name: 'Board progress' });
    await expect(rollup.getByRole('progressbar', { name: 'Implementation' }))
      .toHaveAttribute('aria-valuetext', '50%, 2 of 4 criteria completed');
    await expect(rollup.getByRole('progressbar', { name: 'Validation' }))
      .toHaveAttribute('aria-valuetext', '33%, 1 of 3 scenarios passed');
    await rollup.getByRole('button', { name: 'Search regression fixture', exact: true }).click();
    await rollup.getByText('Criteria and scenarios', { exact: true }).click();
    await expect(rollup.getByText('The latest scenario result failed.', { exact: true })).toBeVisible();
    await rollup.screenshot({ path: info.outputPath('recorded-progress.png') });
  }
  await delivery.getByRole('button', { name: 'Open full view' }).click();
  const intelligence = page.getByTestId('delivery-intelligence-full-view');
  await expect(intelligence.getByRole('heading', { name: 'Contribution by role' })).toBeVisible();
  await expect(intelligence.getByRole('cell', { name: 'Implementation agent', exact: true })).toBeVisible();
  await intelligence.getByRole('combobox', { name: 'Contribution role' }).selectOption({ label: 'Implementation agent' });
  await expect(page).toHaveURL(url => url.searchParams.get('role') === 'implementation_agent');
  await page.reload();
  await expect(intelligence.getByRole('combobox', { name: 'Contribution role' })).toHaveValue('implementation_agent');
  await expect(intelligence.getByRole('cell', { name: 'Implementation agent', exact: true })).toBeVisible();
});

for (const theme of ['light', 'dark'] as const) {
  test('analytics date and export controls fit in ' + theme, async ({ page }, info) => {
    test.setTimeout(120_000);
    await page.emulateMedia({ colorScheme: theme });
    const query = '?from=2026-11-01&to=2026-11-30';
    await page.goto('/analytics' + query);
    await expect(page.getByText('Conversion Funnel', { exact: true })).toBeVisible();
    const dates = page.locator('input[type="date"]');
    const start = dates.nth(0);
    const end = dates.nth(1);
    const exportButton = page.getByRole('button', { name: 'Export CSV', exact: true });
    const controls = {
      '7d': page.getByRole('button', { name: '7d', exact: true }),
      '30d': page.getByRole('button', { name: '30d', exact: true }),
      '90d': page.getByRole('button', { name: '90d', exact: true }),
      Custom: page.getByRole('button', { name: 'Custom', exact: true }),
      start,
      end,
      export: exportButton,
    };
    const geometry: Record<string, unknown> = {};

    async function verifyLayout(view: string, width: number, visibleControls: Record<string, Locator>) {
      await page.setViewportSize({ width, height: 844 });
      const positions = await Promise.all(Object.entries(visibleControls).map(async ([name, locator]) => {
        const box = await locator.boundingBox();
        expect(box, name + ' has a visible box').not.toBeNull();
        return { name, ...box! };
      }));
      geometry[view + '-' + width] = positions;
      const overflowing = positions.filter(box =>
        box.x < -0.5 || box.x + box.width > width + 0.5 || box.width <= 0 || box.height <= 0,
      );
      expect.soft(overflowing, view + ' controls fit at ' + width + ' px').toEqual([]);
      await page.screenshot({ path: info.outputPath(view + '-' + width + '.png'), animations: 'disabled' });
    }

    for (const width of [320, 390, 768, 1440]) await verifyLayout('overview', width, controls);
    const board = await boardPath(page);
    await page.goto(board + query);
    const clusters = page.getByRole('button', { name: 'Bug clusters', exact: true });
    await expect(clusters).toBeEnabled();
    await verifyLayout('board', 390, { ...controls, clusters });
    await writeFile(info.outputPath('date-controls.json'), JSON.stringify(geometry, null, 2) + '\n');
    if (info.errors.length > 0) return;

    await page.goto('/analytics' + query);
    await page.setViewportSize({ width: 320, height: 844 });
    await expect(start).toHaveAccessibleName('Start date');
    await expect(end).toHaveAccessibleName('End date');
    await controls.Custom.focus();
    await page.keyboard.press('Tab');
    await expect(start).toBeFocused();
    for (const field of [end, exportButton]) {
      for (let step = 0; step < 8 && !await field.evaluate(node => node === document.activeElement); step++) {
        await page.keyboard.press('Tab');
      }
      await expect(field).toBeFocused();
    }
    await controls['7d'].press('Enter');
    await expect(page).toHaveURL(url => url.searchParams.get('from') !== '2026-11-01');
    await start.fill('2026-11-08');
    await end.fill('2026-11-22');
    const hasEditedDates = (url: URL) =>
      url.searchParams.get('from') === '2026-11-08' && url.searchParams.get('to') === '2026-11-22';
    await expect(page).toHaveURL(hasEditedDates);
    const response = page.waitForResponse(result => {
      const url = new URL(result.url());
      return url.pathname === '/api/v1/analytics/overview/export' && hasEditedDates(url);
    });
    const download = page.waitForEvent('download');
    await exportButton.press('Enter');
    expect((await response).ok()).toBe(true);
    expect((await download).suggestedFilename()).toMatch(/\.csv$/);
  });
}
