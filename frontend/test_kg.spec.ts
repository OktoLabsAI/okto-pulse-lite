import { randomUUID } from 'node:crypto';
import { expect, test, type APIResponse, type Page } from '@playwright/test';
import { disposableGraphBoard, openKnowledgeGraph } from './tests/fixtures/installed-kg-graph';
import type { KGEdge, KGNode } from './src/types/knowledge-graph';

async function openGraphHelp(page: Page) {
  const graph = await openKnowledgeGraph(page, disposableGraphBoard());
  await graph.getByRole('button', { name: 'Learn How It Works' }).click();
  const help = graph.getByTestId('kg-help-modal');
  await expect(help.getByRole('heading', { name: 'Knowledge Graph Help' })).toBeVisible();
  return help;
}

test('empty Board opens the English Knowledge Graph help', async ({ page }) => {
  const help = await openGraphHelp(page);
  const overview = help.getByTestId('kg-help-content-overview');
  for (const name of ['What is the Knowledge Graph?', 'Why bother?', 'Who is this for?']) {
    await expect(overview.getByRole('heading', { name, exact: true })).toBeVisible();
  }
  await help.getByRole('button', { name: 'Close help' }).click();
  await expect(help).toBeHidden();
  await expect(page.getByRole('button', { name: 'Learn How It Works' })).toBeVisible();
});

test('Knowledge Graph help section headers share the same left edge', async ({ page }, info) => {
  const help = await openGraphHelp(page);
  const sections = [
    ['overview', 'Overview'],
    ['node-types', 'Node Types'],
    ['connection-types', 'Connection Types'],
    ['consolidation-process', 'Consolidation Process'],
    ['how-to-explore', 'How to Explore'],
  ];
  const leftEdges: number[] = [];
  for (const [id, name] of sections) {
    await help.getByTestId(`kg-help-nav-${id}`).click();
    await expect(help.getByTestId(`kg-help-content-${id}`)).toBeVisible();
    const heading = help.getByRole('heading', { name, exact: true, level: 3 });
    await expect(heading).toBeVisible();
    leftEdges.push(await heading.evaluate(element => element.getBoundingClientRect().left));
  }
  expect(Math.max(...leftEdges) - Math.min(...leftEdges)).toBeLessThanOrEqual(1);
  await help.screenshot({ path: info.outputPath('graph-help.png'), animations: 'disabled' });
});

test('v0.4.3 historical-consolidation route assumptions are absent', async ({ page }) => {
  const board = disposableGraphBoard();
  const response = await page.request.get('/openapi.json');
  expect(response.status()).toBe(200);
  const schema = await response.json();
  const oldRoutes = Object.keys(schema.paths).filter(path => path.includes('/historical-consolidation/'));
  expect(oldRoutes).toEqual([]);
  await expect((await page.request.get(`/api/v1/kg/boards/${board}/historical-consolidation/progress`))
    .status()).toBe(404);

  const graph = await openKnowledgeGraph(page, board);
  await expect(graph.getByRole('status').getByRole('button', { name: 'Learn How It Works' })).toBeVisible();
  await expect(graph.getByRole('progressbar')).toHaveCount(0);
});

async function readJson(response: APIResponse, status: number) {
  expect(response.status(), response.url()).toBe(status);
  return response.json();
}

test('native consolidation projects a Card and its parent Spec into the Board graph', async ({ page }, info) => {
  test.setTimeout(260_000);
  disposableGraphBoard();

  const { id: board } = await readJson(await page.request.post('/api/v1/boards', {
    data: { name: `Projection fixture ${randomUUID()}` },
    timeout: 90_000,
  }), 201);
  const boardPath = `/api/v1/boards/${board}`;
  expect((await page.request.post(`${boardPath}/runtime/activate`, { timeout: 60_000 })).status()).toBe(200);
  const specTitle = 'Projection fixture Spec';
  const cardTitle = 'Projection fixture Card';
  const spec = await readJson(await page.request.post(`${boardPath}/specs`, {
    data: { title: specTitle, delivery_context: 'greenfield' },
  }), 201);
  const { card } = await readJson(await page.request.post(`${boardPath}/cards`, {
    data: { title: cardTitle, spec_id: spec.id, card_type: 'normal' },
  }), 201);

  const graphPath = `/api/v1/kg/boards/${board}/graph?graph_layer=all&limit=50`;
  await expect(async () => {
    const payload: { nodes: KGNode[]; edges: KGEdge[]; metadata: { edge_read_status: string } } =
      await readJson(await page.request.get(graphPath), 200);
    expect(payload.metadata.edge_read_status).toBe('ok');
    const specNode = payload.nodes.find(node => node.source_artifact_ref === `spec:${spec.id}`);
    const cardNode = payload.nodes.find(node => node.source_artifact_ref === `card:${card.id}`);
    expect(specNode).toMatchObject({ title: specTitle, node_type: 'Entity', graph_layer: 'working' });
    expect(cardNode).toMatchObject({ title: cardTitle, node_type: 'Entity', graph_layer: 'working' });
    expect(payload.edges).toContainEqual(expect.objectContaining({
      source: cardNode?.id, target: specNode?.id, edge_type: 'belongs_to',
    }));
  }).toPass({ timeout: 120_000, intervals: [1000, 2500, 5000] });

  // Exercise the production accessible renderer with the same native graph data.
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (contextId: string, ...options: unknown[]) {
      return /webgl/i.test(contextId) ? null : Reflect.apply(getContext, this, [contextId, ...options]);
    } as typeof getContext;
  });
  const graph = await openKnowledgeGraph(page, board);
  const all = graph.getByRole('group', { name: 'Graph type filter' }).getByRole('button', { name: 'All', exact: true });
  await all.click();
  await expect(all).toHaveAttribute('aria-pressed', 'true');
  const nodes = graph.getByTestId('kg-webgl-fallback');
  await expect(nodes.getByRole('button', { name: `${specTitle} Entity`, exact: true })).toBeVisible();
  await expect(nodes.getByRole('button', { name: `${cardTitle} Entity`, exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('projected-graph.png'), animations: 'disabled' });
});
