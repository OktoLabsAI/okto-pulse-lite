import { writeFileSync } from 'node:fs';
import { test, expect } from '@playwright/test';
import type { DeliveryEvidenceProjection } from '../../src/types/delivery-evidence';

const specPath = '/api/v1/boards/board/specs/spec';
const evidencePath = specPath + '/delivery-evidence';
const readinessPath = specPath + '/delivery-readiness-projection';
const justification = 'Installed SPA associates the authenticated blocking observation.';

test.beforeEach(async ({ page }) => {
  test.skip(process.env.PULSE_INSTALLED_DELIVERY_TEST !== "1", "Run only through the disposable installed-runtime harness");
  // Suppress optional tours only; no API interception or permission fabrication.
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({ schemaVersion: 1,
      updatedAt: new Date().toISOString(), skippedAll: true, skippedAllAt: new Date().toISOString(), tours: {} }));
  });
});

test('installed SPA shows accepted native proof without granting missing IR coverage', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/?accept_terms=1');
  await page.getByText('Architecture', { exact: true }).first().click();
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByText('Spec', { exact: true }).last().click();
  const modal = page.getByRole('dialog', { name: 'Spec', exact: true });
  await expect(modal).toBeVisible();
  await modal.getByRole('tab', { name: 'Coverage', exact: true }).click();
  await modal.getByRole('button', { name: 'Show details', exact: true }).click();
  await modal.getByRole('tab', { name: 'Implementation', exact: true }).click();
  const readReadiness = async () => {
    const response = await page.request.get(readinessPath);
    expect(response.status(), await response.text()).toBe(200);
    return response.json();
  };
  await expect.poll(async () => (await readReadiness()).projection.freshness).toBe('current');
  const before = await readReadiness();
  const beforeSummary = before.summaries.find((summary: { card_id: string | null }) => summary.card_id === null);
  const partialProof = { percent: 42, satisfied: 3, applicable: 7 };
  expect(beforeSummary).toMatchObject({ implementation: partialProof, verification: partialProof,
    context: { delivery_gate: { status: 'blocked' } } });
  const readRollup = async (): Promise<DeliveryEvidenceProjection> => {
    const response = await page.request.get(evidencePath);
    expect(response.status(), await response.text()).toBe(200);
    return response.json();
  };
  const priorRollup = await readRollup();
  const originalProof = priorRollup.tests?.find(item => item.card_id === 'test-card' && item.scenario_id === 'ts');
  expect(originalProof?.current_verified_run).toBe(true);
  const metrics = modal.getByRole('region', { name: 'Delivery readiness', exact: true });
  await expect(metrics.getByRole('progressbar', { name: 'Implementation' })).toHaveAttribute('aria-valuenow', '42');
  await expect(metrics.getByRole('progressbar', { name: 'Verification' })).toHaveAttribute('aria-valuenow', '42');
  for (const label of ['Implementation', 'Verification']) {
    await expect(metrics.getByRole('progressbar', { name: label })).toHaveAttribute('aria-valuetext', '42%, 3 of 7 applicable obligations');
  }
  // U09: inspect the browser accessibility tree consumed by assistive
  // technology, not only the presence of ARIA attributes in the DOM.
  const accessibility = await page.context().newCDPSession(page);
  await accessibility.send('Accessibility.enable');
  const tree = await accessibility.send('Accessibility.getFullAXTree');
  const bars = tree.nodes.filter(node => !node.ignored && node.role?.value === 'progressbar');
  await test.info().attach('installed-readiness-accessibility', {
    body: JSON.stringify(bars, null, 2), contentType: 'application/json',
  });
  for (const label of ['Implementation', 'Verification']) {
    const bar = bars.find(node => node.name?.value === label && node.value?.value === 42);
    expect(bar, `${label} must expose its current value to assistive technology`).toBeDefined();
    const properties = Object.fromEntries(bar!.properties!.map(property => [property.name, property.value.value]));
    expect(properties).toMatchObject({ valuemin: 0, valuemax: 100,
      valuetext: '42%, 3 of 7 applicable obligations' });
  }
  await accessibility.detach();
  await metrics.screenshot({ path: test.info().outputPath('installed-readiness-metrics.png') });
  await modal.getByRole('button', { name: 'Show detailed evidence' }).click();
  await expect(modal.getByText('Blocked', { exact: true })).toBeVisible();
  const table = modal.getByTestId('delivery-detailed-coverage-table');
  await expect(table.getByText('✓', { exact: true })).toHaveCount(6);
  await expect(table.getByText('◌', { exact: true })).toHaveCount(8);
  await modal.getByRole('button', { name: 'Close spec' }).click();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await page.getByText('Observe blocking', { exact: true }).first().click();
  await page.getByRole('tab', { name: 'Delivery', exact: true }).click();
  const taskDelivery = page.getByRole('region', { name: 'Task delivery', exact: true });
  await taskDelivery.getByRole('button', { name: 'Show details', exact: true }).click();
  await taskDelivery.getByRole('button', { name: 'View test results', exact: true }).click();
  await expect(page.getByRole('tab', { name: 'Tests 1', exact: true })).toHaveAttribute('aria-selected', 'true');
  const card = priorRollup.per_card?.find(item => item.card_id === 'test-card');
  expect(card?.card_version).toBeGreaterThan(0);
  const proofIds = priorRollup.implementations.filter(item => item.card_id === 'implementation-card')
    .map(item => item.id);
  expect(proofIds).toHaveLength(1);
  const associationPath = '/api/v1/boards/board/cards/test-card/specs/spec/delivery-evidence';
  const payload = {
    kind: 'test', expected_card_version: card!.card_version, expected_spec_edition: priorRollup.edition,
    idempotency_key: 'installed-browser-test-association', scenario_id: 'ts',
    obligation_refs: ['fr:fr', 'br:br', 'ac:ac'], implementation_ids: proofIds, justification,
  };
  const response = await page.request.post(associationPath, { data: payload });
  expect(response.status(), await response.text()).toBe(200);
  const recorded = await response.json();
  expect(recorded).toMatchObject({ id: expect.any(String), replayed: false });
  const replay = await page.request.post(associationPath, { data: payload });
  expect(replay.status(), await replay.text()).toBe(200);
  expect(await replay.json()).toMatchObject({ id: recorded.id, replayed: true });

  await page.getByRole('button', { name: 'Close card dialog', exact: true }).click();
  await page.reload();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await page.getByText('Observe blocking', { exact: true }).first().click();
  await page.getByRole('tab', { name: 'Delivery', exact: true }).click();
  await page.getByRole('button', { name: 'Show details', exact: true }).click();
  const history = page.getByRole('region', { name: 'Delivery record history' });
  await history.getByRole('button', { name: 'Browse delivery records', exact: true }).click();
  await history.getByText(justification, { exact: true }).first().click();
  await history.getByRole('button', { name: 'Read delivery record ' + recorded.id, exact: true }).click();
  const detail = history.getByRole('article', { name: 'Delivery record detail' });
  await expect(detail.getByText(justification, { exact: true })).toBeVisible();
  await expect(detail.getByText('Scenario: ts. Recorded result: passed.', { exact: true })).toBeVisible();

  const rollup = await readRollup();
  expect(rollup.allowed).toBe(false);
  expect(rollup.tests?.find(item => item.id === originalProof!.id)).toEqual(originalProof);
  expect(rollup.tests?.find(item => item.id === recorded.id)).toMatchObject({
    card_id: 'test-card', scenario_id: 'ts', result: 'passed', current_verified_run: true,
  });
  expect(rollup.rows.filter(row => !row.test_satisfied)).toHaveLength(4);
  await expect.poll(async () => {
    const { projection } = await readReadiness();
    return projection.freshness === 'current' ? projection.source_revision : -1;
  }, { timeout: 15000 }).toBeGreaterThan(before.projection.source_revision);
  const after = await readReadiness();
  const afterSummary = after.summaries.find((summary: { card_id: string | null }) => summary.card_id === null);
  expect(after.projection.generation_id).not.toBe(before.projection.generation_id);
  expect(afterSummary).toMatchObject({ implementation: beforeSummary.implementation,
    verification: beforeSummary.verification, context: { delivery_gate: { status: 'blocked' } } });

  expect(errors).toEqual([]);
  await detail.screenshot({ path: test.info().outputPath('installed-delivery.png') });
  writeFileSync(test.info().outputPath('installed-delivery-observation.json'), JSON.stringify({
    before: before.projection, after: after.projection, expectedMetrics: partialProof,
    gate: afterSummary.context.delivery_gate.status, missingVerification: rollup.rows.filter(row => !row.test_satisfied).length,
    recordedId: recorded.id, replayed: true,
  }));
});

test('installed Spec opens six structured sections by keyboard', async ({ page }) => {
  const title = 'Keyboard disclosure fixture';
  const integration = { id: 'ir-keyboard', title: 'Publish order events', description: 'Publish once per order' };
  const observability = { id: 'or-keyboard', title: 'Count order events', description: 'Track published events' };
  const rule = { id: 'br-keyboard', title: 'Return existing orders', rule: 'Use the native order ledger', when: 'Reading', then: 'Return the order' };
  const contract = { id: 'api-keyboard', contract_type: 'http', method: 'GET', path: '/orders', description: 'Read an order' };
  const decision = { id: 'dec-keyboard', title: 'Use the original ledger', rationale: 'Retain the recorded order history' };
  const scenario = { id: 'ts-keyboard', title: 'Read a saved order', given: 'A saved order', when: 'Reading by ID', then: 'The order is available' };
  const created = await page.request.post('/api/v1/boards/board/specs', { data: {
    title, delivery_context: 'greenfield',
    integration_requirements: [{ ...integration, integration_type: 'event' }],
    observability_requirements: [{ ...observability, signal_type: 'metric' }],
    business_rules: [rule], api_contracts: [contract], decisions: [decision],
    test_scenarios: [{ ...scenario, scenario_type: 'manual' }],
  } });
  expect(created.status(), await created.text()).toBe(201);
  const { id, version } = await created.json();

  await page.goto('/?accept_terms=1');
  await page.getByText('Architecture', { exact: true }).first().click();
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByRole('button', { name: title, exact: true }).click();
  const modal = page.getByRole('dialog', { name: title, exact: true });
  const tabs = [
    { name: /^Integration\b/, title: integration.title, detail: integration.description },
    { name: /^Observability\b/, title: observability.title, detail: observability.description },
    { name: /^Business\b/, title: rule.title, detail: rule.rule },
    { name: /^Contracts\b/, title: contract.path, detail: 'Path' },
    { name: /^Decisions\b/, title: decision.title, detail: decision.rationale, remove: 'Revoke (soft-delete)' },
    { name: /^Tests \d+$/, title: scenario.title, detail: scenario.then, scenario: true },
  ];

  for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    await modal.getByRole('tab', { name: 'Requirements & Decisions', exact: true }).click();
    for (const entry of tabs) {
      const { name, title: rowTitle, detail } = entry;
      if (entry.scenario) await modal.getByRole('tab', { name: 'Tests & Verifications', exact: true }).click();
      const tab = modal.getByRole('tab', { name });
      await tab.click();
      const panel = modal.getByRole('tabpanel', { name });
      const disclosure = panel.getByRole('button', { name: new RegExp(rowTitle) }).and(panel.locator('[data-readiness-expand]'));
      await expect(disclosure).toHaveJSProperty('tagName', 'BUTTON');
      await expect(disclosure).toHaveAttribute('aria-expanded', 'false');
      await tab.focus();
      for (let i = 0; i < 10; i++) {
        await page.keyboard.press('Tab');
        if (await disclosure.evaluate(button => button === document.activeElement)) break;
      }
      await expect(disclosure).toBeFocused();
      await expect(disclosure).toHaveCSS('outline-style', 'solid');
      await page.keyboard.press('Enter');
      await expect(disclosure).toHaveAttribute('aria-expanded', 'true');
      await expect(panel.getByText(detail, { exact: true })).toBeVisible();
      await expect(disclosure).toBeFocused();
      await page.keyboard.press('Space');
      await expect(disclosure).toHaveAttribute('aria-expanded', 'false');
      await expect(panel.getByText(detail, { exact: true })).toHaveCount(0);
      await page.keyboard.press('Tab');
      if (entry.scenario) {
        await expect(panel.getByRole('button', { name: `Delete test scenario ${rowTitle}` })).toBeFocused();
      } else {
        await expect(panel.getByTitle('Edit', { exact: true })).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(panel.getByTitle(entry.remove || 'Remove', { exact: true })).toBeFocused();
      }
    }
  }

  const readback = await page.request.get(`/api/v1/specs/${id}`);
  expect(readback.status(), await readback.text()).toBe(200);
  expect(await readback.json()).toMatchObject({ version,
    integration_requirements: [integration], observability_requirements: [observability],
    business_rules: [rule], api_contracts: [contract], decisions: [decision], test_scenarios: [scenario],
  });
});
