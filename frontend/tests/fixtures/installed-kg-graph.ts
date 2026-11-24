import { expect, test, type Page, type Route } from '@playwright/test';
import type { KGEdge, KGNode } from '../../src/types/knowledge-graph';

export function disposableGraphBoard() {
  const board = process.env.E2E_KG_BOARD_ID;
  const origin = process.env.E2E_BASE_URL;
  test.skip(!board || !origin, 'Requires an explicit disposable Board and loopback runtime');
  expect(new URL(origin!).hostname).toBe('127.0.0.1');
  return board!;
}

export async function openFixtureBoard(page: Page, board: string) {
  const response = await page.request.get(`/api/v1/boards/${board}`);
  expect(response.ok()).toBe(true);
  const selected = await response.json();
  expect(selected.id).toBe(board);
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  await page.goto('/?accept_terms=1');
  await expect(page.getByRole('group', { name: 'Board views' })).toBeVisible();
  await page.getByRole('button', { name: selected.name, exact: true }).click();
  await expect(page.getByRole('banner').getByText(`/ ${selected.name}`, { exact: true })).toBeVisible();
}

export async function openKnowledgeGraph(page: Page, board: string) {
  await openFixtureBoard(page, board);
  const header = page.getByRole('banner');
  await header.getByRole('button').filter({ has: page.locator('svg.lucide-menu') }).click();
  await header.getByRole('button', { name: 'Knowledge Graph', exact: true }).click();
  const title = page.getByRole('heading', { name: 'Knowledge Graph', exact: true });
  const modal = page.locator('div.fixed.inset-0').filter({ has: title });
  await expect(modal).toBeVisible();
  return modal;
}

export async function routeGraph(page: Page, board: string, handler: (route: Route, query: URLSearchParams) => Promise<void>) {
  await page.route(`**/api/v1/kg/boards/${board}/graph?*`, route =>
    handler(route, new URL(route.request().url()).searchParams));
}

export const fixtureNodes: KGNode[] = [
  { id: 'bug', title: 'Retained Bug', node_type: 'Bug', relevance_score: 0.9, source_confidence: 0.8 },
  { id: 'constraint', title: 'Retained constraint', node_type: 'Constraint', relevance_score: 0.75, source_confidence: 0.7 },
  { id: 'decision', title: 'Retained decision', node_type: 'Decision', relevance_score: 0.4, source_confidence: 0.8 },
];

export const fixtureEdges: KGEdge[] = [
  { id: 'inferred', source: 'bug', target: 'constraint', edge_type: 'violates', confidence: 0.8,
    assertion_basis: 'origin_proxy', causal_conclusion: 'not_established' },
  { id: 'support', source: 'constraint', target: 'decision', edge_type: 'supports', confidence: 0.9 },
];

export function graphBody(nodes: KGNode[], edges: KGEdge[] = [], next_cursor: string | null = null) {
  return { nodes, edges, next_cursor, metadata: { edge_read_status: 'ok' } };
}
