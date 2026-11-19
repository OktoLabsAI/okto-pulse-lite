import { expect, test, type Page } from '@playwright/test';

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
