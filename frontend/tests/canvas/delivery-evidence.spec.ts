import { writeFileSync } from 'node:fs';
import { test, expect, type Page } from '@playwright/test';
import type { DeliveryEvidenceProjection } from '../../src/types/delivery-evidence';

const specPath = '/boards/board/specs/spec';
const evidencePath = specPath + '/delivery-evidence';
const covered = ['ac:ac', 'br:br', 'fr:fr'];
const justification = 'Browser association of the authenticated blocking observation.';

function nativeOrigin() {
  const backend = process.env.PULSE_NATIVE_DELIVERY_BACKEND;
  test.skip(!backend, 'Run through the native backend integration test');
  const api = new URL(backend!);
  expect(api.protocol).toBe('http:');
  expect(api.hostname).toBe('127.0.0.1');
  return api.origin;
}

// The Python fixture owns the SQLite data and serves the real handler responses.
async function forwardToNative(page: Page, origin: string) {
  const writes: string[] = [];
  let rollupReads = 0;
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api\/v1/, '');
    if (request.method() !== 'GET') writes.push(path);
    if (path === evidencePath && !url.search) rollupReads += 1;
    const response = await route.fetch({ url: origin + path + url.search });
    await route.fulfill({ response });
  });
  return { writes, rollupReads: () => rollupReads };
}

async function readRollup(page: Page, origin: string): Promise<DeliveryEvidenceProjection> {
  const response = await page.request.get(origin + evidencePath);
  expect(response.ok(), await response.text()).toBe(true);
  return response.json();
}

function expectPartialProof(rollup: DeliveryEvidenceProjection) {
  expect(rollup.allowed).toBe(false);
  expect(rollup.rows).toHaveLength(7);
  for (const row of rollup.rows) {
    const proved = covered.includes(row.obligation.binding.obligation_ref);
    expect(row.implementation_satisfied).toBe(proved);
    expect(row.test_satisfied).toBe(proved);
  }
}

async function openRollup(page: Page) {
  await page.goto('/tests/fixtures/delivery-evidence.html');
  await page.getByRole('button', { name: 'Details', exact: true }).click();
  await page.getByRole('button', { name: 'Show detailed evidence', exact: true }).click();
  await expect(page.getByText('Blocked', { exact: true })).toBeVisible();
  return page.getByTestId('delivery-detailed-coverage-table');
}

test('native partial proof stays blocked in the read-only Spec rollup', async ({ page }) => {
  const origin = nativeOrigin();
  const activity = await forwardToNative(page, origin);
  const table = await openRollup(page);
  const readiness = page.getByRole('region', { name: 'Delivery readiness', exact: true });
  for (const name of ['Implementation', 'Verification']) {
    const bar = readiness.getByRole('progressbar', { name });
    await expect(bar).toHaveAttribute('aria-valuenow', '42');
    await expect(bar).toHaveAttribute('aria-valuetext', '42%, 3 of 7 applicable obligations');
  }
  await expect(table.getByText('✓', { exact: true })).toHaveCount(6);
  await expect(table.getByText('◌', { exact: true })).toHaveCount(8);
  await expect(table.getByRole('row')).toHaveCount(8);
  await expect(page.getByRole('status').filter({ hasText: 'Edition 2' })).not.toHaveCount(0);
  await expect(page.getByTestId('delivery-gate-mode')).toHaveText('Gate: Blocking (Board)');
  await expect(page.getByRole('button', { name: 'Record association' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Refresh delivery rollup' }).click();
  await expect(page.getByText('Blocked', { exact: true })).toBeVisible();
  await expect(table.getByText('✓', { exact: true })).toHaveCount(6);
  await expect.poll(activity.rollupReads).toBe(2);
  expect(activity.writes).toEqual([]);
  await page.screenshot({ path: test.info().outputPath('native-delivery.png'), fullPage: true });
});

test('records authentic proof through the Card endpoint and reads it in the native interface', async ({ page }) => {
  const origin = nativeOrigin();
  const activity = await forwardToNative(page, origin);
  const before = await readRollup(page, origin);
  expectPartialProof(before);
  const original = before.tests?.find(record => record.card_id === 'test-card' && record.scenario_id === 'ts');
  expect(original?.current_verified_run).toBe(true);
  const testCard = before.per_card?.find(card => card.card_id === 'test-card');
  expect(testCard?.card_version).toBeGreaterThan(0);
  const proofIds = before.implementations.filter(record => record.card_id === 'implementation-card').map(record => record.id);
  expect(proofIds).toHaveLength(1);

  const path = '/boards/board/cards/test-card/specs/spec/delivery-evidence';
  const payload = {
    kind: 'test', expected_card_version: testCard!.card_version, expected_spec_edition: before.edition,
    idempotency_key: 'native-browser-test-association', scenario_id: 'ts',
    obligation_refs: ['fr:fr', 'br:br', 'ac:ac'], implementation_ids: proofIds, justification,
  };
  const response = await page.request.post(origin + path, { data: payload });
  expect(response.status(), await response.text()).toBe(200);
  const recorded = await response.json();
  expect(recorded).toMatchObject({ id: expect.any(String), replayed: false });
  writeFileSync(process.env.PULSE_NATIVE_BROWSER_RESULT!, JSON.stringify({ path, payload, response: recorded }));

  const after = await readRollup(page, origin);
  expectPartialProof(after);
  const updated = after.tests?.find(record => record.id === recorded.id);
  expect(updated).toMatchObject({ card_id: 'test-card', scenario_id: 'ts', result: 'passed', current_verified_run: true });
  expect(after.tests?.find(record => record.id === original!.id)).toEqual(original);

  await page.goto('/tests/fixtures/delivery-evidence.html?view=test-card');
  await page.getByRole('button', { name: 'Show details', exact: true }).click();
  const history = page.getByRole('region', { name: 'Delivery record history' });
  await history.getByRole('button', { name: 'Browse delivery records', exact: true }).click();
  await history.getByText(justification, { exact: true }).first().click();
  await history.getByRole('button', { name: 'Read delivery record ' + recorded.id, exact: true }).click();
  const detail = history.getByRole('article', { name: 'Delivery record detail' });
  await expect(detail.getByText(justification, { exact: true })).toBeVisible();
  await expect(detail.getByText('Scenario: ts. Recorded result: passed.', { exact: true })).toBeVisible();
  await page.screenshot({ path: test.info().outputPath('native-card-association.png'), fullPage: true });

  const table = await openRollup(page);
  await expect(table.getByText('✓', { exact: true })).toHaveCount(6);
  await expect(table.getByText('◌', { exact: true })).toHaveCount(8);
  expect(activity.writes).toEqual([]);
});
