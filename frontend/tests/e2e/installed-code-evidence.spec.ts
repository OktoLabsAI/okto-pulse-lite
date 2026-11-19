import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

const fixturePath = process.env.PULSE_R5_CODE_EVIDENCE_FIXTURE;
const refinementTitle = process.env.PULSE_R5_CODE_EVIDENCE_REFINEMENT;

test('installed Refinement shows the native code observation and fingerprint', async ({ page }, info) => {
  test.skip(!fixturePath || !refinementTitle, 'Requires a disposable, populated runtime');
  const fixture = JSON.parse(readFileSync(fixturePath!, 'utf-8')) as {
    manifest_digest: string;
    revision: string;
    selector: string;
    workspace_id: string;
  };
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
  await page.getByRole('button', { name: 'Refinements', exact: true }).click();
  await page.getByRole('heading', { name: refinementTitle, exact: true }).click();
  await page.getByRole('tab', { name: /^Code Evidence/ }).click();
  await expect(page.getByText('The existing module contains the default retry scaffold.')).toBeVisible();
  await page.getByText('Technical evidence details', { exact: true }).click();
  await expect(page.getByText(fixture.selector, { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Manifest entries', { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('refinement-code-evidence.png') });

  await page.getByRole('button', { name: 'View receipt', exact: true }).click();
  const receipt = page.getByRole('dialog', { name: 'Investigation receipt', exact: true });
  await expect(receipt.getByText(fixture.manifest_digest, { exact: true })).toBeVisible();
  await expect(receipt.getByText(fixture.revision, { exact: true })).toBeVisible();
  await expect(receipt.getByText(fixture.workspace_id, { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('investigation-receipt.png') });
});
