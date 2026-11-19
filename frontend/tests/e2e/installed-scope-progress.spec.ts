import { expect, test } from '@playwright/test';

test('installed delivery shows the progress recorded through MCP', async ({ page }, info) => {
  test.skip(process.env.PULSE_INSTALLED_SCOPE_PROGRESS !== '1', 'Requires the disposable installed progress fixture');
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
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
