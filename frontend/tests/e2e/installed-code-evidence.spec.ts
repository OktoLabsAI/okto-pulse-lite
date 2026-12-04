import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';

const fixturePath = process.env.PULSE_R5_CODE_EVIDENCE_FIXTURE;
const refinementTitle = process.env.PULSE_R5_CODE_EVIDENCE_REFINEMENT;
const structurePath = process.env.PULSE_R5_CODE_STRUCTURE_FIXTURE;

async function openBoard(page: Page) {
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
}

test('installed Refinement shows the native code observation and fingerprint', async ({ page }, info) => {
  test.skip(!fixturePath || !refinementTitle, 'Requires a disposable, populated runtime');
  const fixture = JSON.parse(readFileSync(fixturePath!, 'utf-8')) as {
    manifest_digest: string;
    revision: string;
    selector: string;
    workspace_id: string;
  };
  await openBoard(page);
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

test('installed Brownfield Spec and Refinement show the source tree and decision history', async ({ page }, info) => {
  test.skip(!structurePath || !refinementTitle, 'Requires a disposable, populated runtime');
  const fixture = JSON.parse(readFileSync(structurePath!, 'utf-8')) as {
    spec_title: string;
    entry_id: string;
    old_entry_id: string;
    evidence_id: string;
    previous_spec_decision_id: string;
  };
  await openBoard(page);
  await page.getByRole('button', { name: 'Refinements', exact: true }).click();
  await page.getByRole('heading', { name: refinementTitle, exact: true }).click();
  await page.getByRole('tab', { name: 'Research decisions', exact: true }).click();
  const current = page.getByTestId(`research-decision-entry-${fixture.entry_id}`);
  const previous = page.getByTestId(`research-decision-entry-${fixture.old_entry_id}`);
  await expect(current.getByText('Keep the central retry function', { exact: true })).toBeVisible();
  await expect(current.getByText(`evidence: ${fixture.evidence_id}`, { exact: true })).toBeVisible();
  await expect(current.getByText(`predecessor: ${fixture.old_entry_id}`, { exact: true })).toBeVisible();
  await expect(previous.getByText('Investigating', { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('research-decision-history.png') });

  await page.getByRole('button', { name: 'Close', exact: true }).last().click();
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByRole('heading', { name: fixture.spec_title, exact: true }).click();
  const spec = page.getByRole('dialog', { name: fixture.spec_title, exact: true });
  await spec.getByRole('tab', { name: /^Project Structure/ }).click();
  const tree = spec.getByTestId('project-structure-tab');
  await expect(tree.getByText(/Current project structure could not be verified/)).toBeHidden({ timeout: 15_000 });
  const file = tree.locator('[data-node-id="psn_fixture_retry"]');
  await expect(tree.locator('[data-node-id="psn_fixture_src"]')).toBeVisible();
  const expand = tree.getByRole('button', { name: 'Expand src', exact: true });
  await expect(async () => {
    if (await expand.isVisible()) await expand.click();
    await expect(file).toBeVisible({ timeout: 400 });
  }).toPass({ timeout: 5000 });
  await expect(file.getByText('retry.py', { exact: true })).toBeVisible();
  await expect(file.getByText(/Reference Scaffold/i)).toBeVisible();
  await file.getByText('References (2)', { exact: true }).click();
  await expect(file.getByText('Keep the shared retry function discoverable', { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('brownfield-project-structure.png') });

  await spec.getByRole('tab', { name: /^Requirements/ }).click();
  await spec.getByRole('tab', { name: /^Decisions/ }).click();
  await spec.getByRole('button', { name: /^Centralize the retry policy/ }).click();
  await expect(spec.getByText('Per-call configuration', { exact: true })).toBeVisible();
  const predecessor = spec.getByText(fixture.previous_spec_decision_id, { exact: true });
  await expect(predecessor).toBeVisible();
  await expect(spec.getByText('Loading decision verification...', { exact: true })).toBeHidden();
  await predecessor.scrollIntoViewIfNeeded();
  await page.screenshot({ path: info.outputPath('spec-decision-supersedence.png') });
});
