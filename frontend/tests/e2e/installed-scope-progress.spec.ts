import { expect, test } from '@playwright/test';

test.beforeEach(async ({ page }) => {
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

test('installed delivery shows the progress recorded through MCP', async ({ page }, info) => {
  test.skip(process.env.PULSE_INSTALLED_SCOPE_PROGRESS !== '1', 'Requires the disposable installed progress fixture');
  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', exact: true }).click();
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByRole('heading', { name: 'Delivery progress fixture', exact: true }).click();
  const spec = page.getByRole('dialog', { name: 'Delivery progress fixture', exact: true });
  await spec.getByRole('tab', { name: 'Coverage', exact: true }).click();
  await spec.getByRole('button', { name: 'Show details', exact: true }).click();
  await spec.getByRole('tab', { name: 'Implementation', exact: true }).click();
  const scope = spec.getByRole('region', { name: 'Recorded progress' });
  await expect(scope.getByRole('progressbar', { name: 'Implementation' }))
    .toHaveAttribute('aria-valuetext', '33%, 1 of 3 criteria completed');
  await expect(scope.getByRole('progressbar', { name: 'Validation' }))
    .toHaveAttribute('aria-valuetext', '50%, 1 of 2 scenarios passed');
  await expect(scope.getByText(/Spec revision 2/)).toBeVisible();
  await scope.getByText('Criteria and scenarios', { exact: true }).click();
  await expect(scope.getByText('The criterion has no active Card owner.', { exact: true })).toBeVisible();
  await expect(scope.getByText('The current scenario has no recorded result.', { exact: true })).toBeVisible();
  await expect(scope.getByText('Expose the saved record in search', { exact: true })).toBeVisible();
  await scope.screenshot({ path: info.outputPath('installed-spec-progress.png') });

  await spec.getByRole('button', { name: 'Close spec' }).click();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await page.getByText('Save the record', { exact: true }).first().click();
  await page.getByRole('tab', { name: 'Delivery', exact: true }).click();
  const task = page.getByRole('region', { name: 'Recorded progress' });
  await expect(task.getByRole('progressbar', { name: 'Implementation' }))
    .toHaveAttribute('aria-valuetext', '50%, 1 of 2 criteria completed');
  await expect(task.getByRole('progressbar', { name: 'Validation' }))
    .toHaveAttribute('aria-valuetext', '50%, 1 of 2 scenarios passed');
  await task.screenshot({ path: info.outputPath('installed-task-progress.png') });
  await page.getByRole('button', { name: 'Close card dialog', exact: true }).click();

  await page.getByText('Verify the saved record', { exact: true }).first().click();
  await page.getByRole('tab', { name: 'Delivery', exact: true }).click();
  const testProgress = page.getByRole('region', { name: 'Recorded progress' });
  await expect(testProgress.getByText('Unknown · 0 of 0 criteria completed', { exact: true })).toBeVisible();
  await expect(testProgress.getByRole('progressbar', { name: 'Implementation' })).toHaveCount(0);
  await expect(testProgress.getByRole('progressbar', { name: 'Validation' }))
    .toHaveAttribute('aria-valuetext', '50%, 1 of 2 scenarios passed');
  await expect(testProgress.getByText(/Card revision 2/)).toBeVisible();
  await testProgress.screenshot({ path: info.outputPath('installed-test-progress.png') });
});

test('installed Board and Bug show the weighted rollup and its underlying results', async ({ page }, info) => {
  test.skip(process.env.PULSE_INSTALLED_BOARD_PROGRESS !== '1', 'Requires the disposable Board progress fixture');
  const response = await page.request.get('/api/v1/boards');
  expect(response.ok()).toBeTruthy();
  const boards = await response.json() as { id: string; name: string }[];
  const board = boards.find(item => item.name === 'My Board');
  expect(board).toBeDefined();
  const boardPath = `/api/v1/boards/${board!.id}/scope-progress`;
  let reads = 0;
  page.on('request', request => {
    if (new URL(request.url()).pathname === boardPath) reads += 1;
  });
  await page.goto(`/analytics/boards/${board!.id}?accept_terms=1`);
  const intelligence = page.getByRole('region', { name: 'Delivery Intelligence' });
  await expect(intelligence.getByRole('button', { name: 'Open full view' })).toBeVisible();
  expect(reads).toBe(0);
  await intelligence.getByText('Recorded scope progress', { exact: true }).click();
  const rollup = intelligence.getByRole('region', { name: 'Board progress' });
  await expect(rollup.getByRole('progressbar', { name: 'Implementation' }))
    .toHaveAttribute('aria-valuetext', '50%, 2 of 4 criteria completed');
  await expect(rollup.getByRole('progressbar', { name: 'Validation' }))
    .toHaveAttribute('aria-valuetext', '33%, 1 of 3 scenarios passed');
  await expect(rollup.getByText(/Board revision \d+ · 3 Specs in scope/)).toBeVisible();
  await expect(rollup.getByText(/Blocking items \d+/)).toBeVisible();
  const repair = rollup.getByRole('button', { name: 'Search regression fixture', exact: true });
  await repair.click();
  const spec = rollup.getByRole('region', { name: 'Recorded progress', exact: true });
  await spec.getByText('Criteria and scenarios', { exact: true }).click();
  await expect(spec.getByText('Keep empty search stable', { exact: true })).toBeVisible();
  await expect(spec.getByText('The latest scenario result failed.', { exact: true })).toBeVisible();
  await rollup.screenshot({ path: info.outputPath('installed-board-progress.png') });

  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', exact: true }).click();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await page.getByText('Fix empty search regression', { exact: true }).first().click();
  await page.getByRole('tab', { name: 'Delivery', exact: true }).click();
  const bug = page.getByRole('region', { name: 'Recorded progress' });
  await expect(bug.getByRole('progressbar', { name: 'Implementation' }))
    .toHaveAttribute('aria-valuetext', '100%, 1 of 1 criteria completed');
  await expect(bug.getByRole('progressbar', { name: 'Validation' }))
    .toHaveAttribute('aria-valuetext', '0%, 0 of 1 scenarios passed');
  await expect(bug.getByText(/Spec revision 1 · Card revision 2/)).toBeVisible();
  await bug.getByText('Criteria and scenarios', { exact: true }).click();
  await expect(bug.getByText('Scenario · Failed · Blocks completion', { exact: true })).toBeVisible();
  await bug.screenshot({ path: info.outputPath('installed-bug-progress.png') });
});
