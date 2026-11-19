import { expect, test } from '@playwright/test';

test.beforeEach(async ({ page }) => {
  test.skip(process.env.PULSE_INSTALLED_DELIVERY_GATES !== '1', 'Requires the disposable installed gates fixture');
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
});

test('installed discovery panels identify the active gate blockers', async ({ page }, info) => {
  await page.getByRole('button', { name: 'My Board', exact: true }).click();
  for (const [tab, title, screenshot] of [
    ['Ideations', 'Gate ideation fixture', 'ideation-resource-gate.png'],
    ['Refinements', 'Gate refinement fixture', 'refinement-resource-gate.png'],
  ]) {
    await page.getByRole('button', { name: tab, exact: true }).click();
    await page.getByRole('heading', { name: title, exact: true, level: 3 }).click();
    await page.getByRole('tab', { name: 'Resources', exact: true }).click();
    await page.getByTestId('resource-gate-disclosure-toggle').click();
    const gate = page.getByTestId('resource-gate-summary');
    for (const resource of ['architecture', 'mockup']) {
      const row = gate.getByTestId(`resource-gate-row-${resource}`);
      await expect(row.getByText('Missing', { exact: true })).toBeVisible();
    }
    await gate.screenshot({ path: info.outputPath(screenshot) });
    await page.getByRole('button', { name: 'Close', exact: true }).click();
  }

  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByRole('heading', { name: 'Gate review fixture', exact: true, level: 3 }).click();
  const spec = page.getByRole('dialog', { name: 'Gate review fixture', exact: true });
  const start = spec.getByRole('button', { name: 'In Progress', exact: true });
  await expect(start).toBeDisabled();
  await expect(start).toHaveAccessibleDescription(/Spec Validation Gate is enabled on this board/);
  await expect(spec.getByText(/0 dependencies unfinished/)).toHaveCount(0);
  await spec.screenshot({ path: info.outputPath('spec-validation-gate.png') });
});

test('installed board settings and Bug Delivery reflect the persisted policy', async ({ page }, info) => {
  for (const [name, mode] of [['My Board', 'blocking'], ['Gate Comparison', 'advisory']] as const) {
    await page.getByRole('button', { name, exact: true }).click();
    await page.getByRole('banner').getByRole('button').filter({ has: page.locator('svg.lucide-menu') }).click();
    await page.getByRole('button', { name: 'Board', exact: true }).click();
    const modes = page.getByTestId('delivery-evidence-gate-mode');
    await expect(modes.getByTestId(`delivery-evidence-gate-mode-${mode}`))
      .toHaveAttribute('aria-pressed', 'true');
    await page.getByRole('button', { name: 'Close board settings', exact: true }).click();

    await page.getByRole('button', { name: 'Tasks', exact: true }).click();
    await page.getByText('Regression gate fixture', { exact: true }).first().click();
    await page.getByRole('tab', { name: 'Delivery', exact: true }).click();
    const progress = page.getByRole('region', { name: 'Recorded progress' });
    await expect(progress.getByRole('progressbar', { name: 'Implementation' }))
      .toHaveAttribute('aria-valuetext', '0%, 0 of 1 criteria completed');
    await expect(progress.getByRole('progressbar', { name: 'Validation' }))
      .toHaveAttribute('aria-valuetext', '100%, 1 of 1 scenarios passed');
    await expect(progress.getByText('Blocking items 1'))
      .toHaveCount(mode === 'blocking' ? 1 : 0);
    await progress.screenshot({ path: info.outputPath(`bug-delivery-${mode}.png`) });
    await page.getByRole('button', { name: 'Close card dialog', exact: true }).click();
  }
});
