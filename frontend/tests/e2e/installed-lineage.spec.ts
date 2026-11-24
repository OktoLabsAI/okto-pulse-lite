import { expect, test, type Locator, type Page, type Response } from '@playwright/test';

const enabled = process.env.PULSE_INSTALLED_LINEAGE_TEST === '1';
const exact = { exact: true } as const;
const originEdges = [
  ...['a', 'b', 'c', 'd'].map(suffix => `ideation:lineage-diamond-idea->direct_spec->spec:lineage-spec-${suffix}`),
  'spec:lineage-spec-a->has_card->task:lineage-task',
  'spec:lineage-spec-d->has_card->test:lineage-test',
  'task:lineage-task->originates_bug->bug:lineage-bug',
];
const precedenceEdges = [
  ...[['a', 'b'], ['a', 'c'], ['a', 'd'], ['b', 'd'], ['c', 'd']].map(([source, target]) => ({
    id: `spec-dependency:lineage-${source}-${target}`,
    source: `spec:lineage-spec-${source}`,
    target: `spec:lineage-spec-${target}`,
  })),
  { id: 'card-dependency:lineage-external-task', source: 'task:lineage-external', target: 'task:lineage-task' },
  { id: 'card-dependency:lineage-task-test', source: 'task:lineage-task', target: 'test:lineage-test' },
];
const precedenceIds = precedenceEdges.map(edge => edge.id);
const node = (dialog: Locator, id: string) => dialog.locator(`.react-flow__node[data-id="${id}"]`);
const flowTransform = (dialog: Locator) => dialog.locator('.react-flow__viewport')
  .evaluate(viewport => getComputedStyle(viewport).transform);

function graphRead(page: Page, mode: 'lineage' | 'dependency'): Promise<Response> {
  return page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname.endsWith('/lineage-graph') && (url.searchParams.get('view') ?? 'lineage') === mode;
  });
}

async function openSpec(page: Page, spec: string) {
  const activation = page.waitForResponse(response =>
    response.request().method() === 'POST'
    && new URL(response.url()).pathname.endsWith('/runtime/activate')
    && response.ok(),
  );
  const activationWarning = page.getByRole('alert').filter({
    hasText: 'You can still use this board. Refresh the board to try again.',
  });
  // Board selection activates its graph separately from the relational lineage view.
  const settled = Promise.race([activation, activationWarning.waitFor({ state: 'visible' })]);
  await page.goto('/?accept_terms=1');
  await settled;
  await page.getByRole('button', { name: 'Specs', ...exact }).click();
  return page.getByRole('heading', { name: spec, ...exact })
    .locator('xpath=ancestor::*[.//button[@title="Open lineage graph"]][1]')
    .getByRole('button', { name: 'Open lineage graph', ...exact });
}

async function assertEdges(dialog: Locator, expected: string[]) {
  const edges = dialog.locator('.react-flow__edge');
  await expect.poll(async () => (await edges.evaluateAll(elements => elements.map(edge => edge.getAttribute('data-id')))).sort())
    .toEqual([...expected].sort());
  await expect.poll(() => edges.locator('path[marker-end]').count()).toBe(expected.length);
}

async function expectDialogControlReachable(dialog: Locator, name: string) {
  const control = dialog.getByRole('button', { name, ...exact });
  await expect(control).toBeVisible();
  await expect.poll(() => control.evaluate(button => {
    const bounds = button.getBoundingClientRect();
    const frame = button.closest('[role="dialog"]')?.getBoundingClientRect();
    const hit = document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
    return {
      insideDialog: !!frame && bounds.left >= frame.left && bounds.right <= frame.right
        && bounds.top >= frame.top && bounds.bottom <= frame.bottom,
      receivesPointer: button.contains(hit),
    };
  }), { message: `${name} fits in the dialog and receives pointer input` }).toEqual({
    insideDialog: true, receivesPointer: true,
  });
}

async function expectNoOverlap(first: Locator, second: Locator, description: string) {
  await expect.poll(async () => {
    const [a, b] = await Promise.all([first.boundingBox(), second.boundingBox()]);
    return !!a && !!b && (a.x + a.width <= b.x || b.x + b.width <= a.x
      || a.y + a.height <= b.y || b.y + b.height <= a.y);
  }, { message: description }).toBe(true);
}

test.beforeEach(async ({ page }) => {
  test.skip(!enabled, 'Requires the disposable native SQLite lineage fixture');
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({ schemaVersion: 1,
      updatedAt: new Date().toISOString(), skippedAll: true, skippedAllAt: new Date().toISOString(), tours: {} }));
  });
});

for (const viewport of [{ width: 1440, height: 900 }, { width: 430, height: 932 }]) {
  test(`native lineage renders the complete precedence diamond at ${viewport.width}px`, async ({ page }, info) => {
    await page.setViewportSize(viewport);
    const open = await openSpec(page, 'Lineage Spec A');
    await expect(open).toBeVisible();
    const writes: string[] = [], errors: string[] = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (!path.startsWith('/api/v1/') || ['GET', 'HEAD', 'OPTIONS'].includes(request.method())) return;
      if (path === '/api/v1/workspace-revisions/query' && request.method() === 'POST') return;
      writes.push(`${request.method()} ${path}`);
    });
    const originResponse = graphRead(page, 'lineage');
    await open.click();
    const dialog = page.getByRole('dialog', { name: 'SDLC Lineage' });
    await expect(dialog).toBeVisible();
    const origin = await originResponse;
    expect(origin.ok()).toBe(true);
    expect((await origin.json()).edges.map((edge: { id: string }) => edge.id).sort()).toEqual([...originEdges].sort());
    await assertEdges(dialog, originEdges);
    await expect(dialog.getByRole('button', { name: 'Origin / derivation' })).toHaveAttribute('aria-pressed', 'true');
    await page.screenshot({ path: info.outputPath('origin.png'), animations: 'disabled' });

    await dialog.getByRole('button', { name: 'Source paths', ...exact }).click();
    const paths = dialog.getByRole('region', { name: 'Source lineage paths' });
    await expect(paths.getByText(/Source scope:/)).toBeVisible();
    await paths.getByText('Show lineage path', exact).first().click();
    await expect(paths.getByText(/Declared source:/).first()).toBeVisible();
    await dialog.getByRole('button', { name: 'Back to graph', ...exact }).click();

    const dependencyResponse = graphRead(page, 'dependency');
    const dependencies = dialog.getByRole('button', { name: 'Dependencies', ...exact });
    await dependencies.click();
    const dependency = await dependencyResponse;
    expect(dependency.ok()).toBe(true);
    expect(new URL(dependency.url()).searchParams.get('dependency_scope')).toBe('lineage');
    const payload = await dependency.json();
    expect(payload.edges).toHaveLength(precedenceEdges.length);
    for (const edge of precedenceEdges) {
      expect(payload.edges).toContainEqual(expect.objectContaining({ ...edge, relationship: 'precedes' }));
    }
    await expect(dependencies).toHaveAttribute('aria-pressed', 'true');
    await assertEdges(dialog, [...originEdges, ...precedenceIds]);

    const positions = await dialog.locator('.react-flow__node').evaluateAll(elements => Object.fromEntries(
      elements.map(element => [element.getAttribute('data-id'), element.getBoundingClientRect().x]),
    ));
    for (const edge of precedenceEdges) {
      expect(positions[edge.source], `${edge.source} precedes ${edge.target}`).toBeLessThan(positions[edge.target]);
    }
    expect(positions['spec:lineage-spec-b']).toBeCloseTo(positions['spec:lineage-spec-c'], 2);
    const relationships = dialog.getByRole('list', { name: 'Dependency relationships' });
    await expect(relationships.getByRole('listitem')).toHaveCount(precedenceEdges.length);
    await expect(relationships.getByText('Lineage Task precedes Lineage Test', exact)).toHaveCount(1);
    await expect(dialog.locator('.react-flow__minimap-node')).toHaveCount(9);
    await dialog.getByText('Status colors', exact).click();
    const statusLegend = dialog.getByLabel('Node status legend');
    await expect(statusLegend.getByText('validated', exact)).toBeVisible();
    await expect(statusLegend.getByText('done', exact)).toBeVisible();
    await dialog.getByText('Status colors', exact).click();

    const normal = await dialog.boundingBox();
    await dialog.getByTitle('Fullscreen', exact).click();
    await expect(dialog.getByTitle('Exit fullscreen', exact)).toBeVisible();
    const fullscreen = await dialog.boundingBox();
    expect(fullscreen?.width).toBe(viewport.width - 32);
    expect(fullscreen?.height).toBe(viewport.height);
    expect(fullscreen?.height ?? 0).toBeGreaterThan(normal?.height ?? 0);
    await page.screenshot({ path: info.outputPath('dependencies-fullscreen.png'), animations: 'disabled' });
    if (viewport.width >= 1000) {
      const transform = await flowTransform(dialog);
      await dialog.getByRole('button', { name: 'Zoom In', ...exact }).click();
      await expect.poll(() => flowTransform(dialog)).not.toBe(transform);
      const beforePan = await flowTransform(dialog);
      const pane = await dialog.locator('.react-flow__pane').boundingBox();
      expect(pane).not.toBeNull();
      if (!pane) throw new Error('Missing graph pane');
      await page.mouse.move(pane.x + pane.width * 0.55, pane.y + pane.height * 0.2);
      await page.mouse.down();
      await page.mouse.move(pane.x + pane.width * 0.55 + 100, pane.y + pane.height * 0.2 + 60, { steps: 5 });
      await page.mouse.up();
      await expect.poll(() => flowTransform(dialog)).not.toBe(beforePan);
      await dialog.getByRole('button', { name: 'Fit View', ...exact }).click();
    }
    await dialog.getByTitle('Exit fullscreen', exact).click();
    await dialog.getByRole('button', { name: 'Origin / derivation' }).click();
    await assertEdges(dialog, originEdges);
    await node(dialog, 'bug:lineage-bug').click();
    const bugRead = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/cards/lineage-bug');
    await dialog.getByRole('button', { name: 'Show details', ...exact }).click();
    expect((await bugRead).ok()).toBe(true);
    await expect(page.getByRole('heading', { name: 'Lineage Bug', ...exact })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Close card dialog', ...exact })).toBeVisible();
    expect(writes).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test('native lineage reports legacy cycles and can return to the origin graph', async ({ page }, info) => {
  const open = await openSpec(page, 'Lineage Spec Cycle');
  await open.focus();
  await expect(open).toBeFocused();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'SDLC Lineage' });
  await expect(dialog.getByTestId('lineage-stage-bar')).toBeVisible();
  await expect(dialog.getByTitle('Close', exact)).toBeFocused();
  const dependencyResponse = graphRead(page, 'dependency');
  await dialog.getByRole('button', { name: 'Dependencies', ...exact }).click();
  const dependency = await dependencyResponse;
  expect(dependency.status()).toBe(409);
  expect((await dependency.json()).detail.code).toBe('dependency_graph_cycle_detected');
  await expect(dialog.getByRole('alert')).toContainText('contains a cycle');
  await expect(dialog.getByRole('button', { name: 'Retry overlay', ...exact })).toBeVisible();
  await page.screenshot({ path: info.outputPath('cycle.png'), animations: 'disabled' });
  await dialog.getByRole('button', { name: 'Refresh lineage', ...exact }).click();
  await expect(dialog.getByRole('button', { name: 'Origin / derivation' })).toHaveAttribute('aria-pressed', 'true');
  await expect(node(dialog, 'task:lineage-cycle-left')).toBeVisible();
  await expect(dialog.getByRole('alert')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(open).toBeFocused();
});

test('narrow lineage keeps both graph modes and dialog controls reachable', async ({ page }, info) => {
  test.skip(process.env.PULSE_INSTALLED_LINEAGE_RESPONSIVE_TEST !== '1', 'Requires the Lite responsive header');
  await page.setViewportSize({ width: 430, height: 932 });
  const open = await openSpec(page, 'Lineage Spec A');
  await open.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'SDLC Lineage' });
  await expect(dialog.getByTitle('Close', exact)).toBeFocused();
  const overlayResponse = graphRead(page, 'dependency');
  await dialog.getByRole('button', { name: 'Dependencies', ...exact }).click();
  expect((await overlayResponse).ok()).toBe(true);
  await assertEdges(dialog, [...originEdges, ...precedenceIds]);

  const controls = ['Source paths', 'Origin / derivation', 'Dependencies', 'Refresh', 'Close'];
  const stages = dialog.getByTestId('lineage-stage-bar');
  const showDetails = dialog.getByRole('button', { name: 'Show details', ...exact });
  const selectedNode = showDetails.locator('..');
  const statusColors = dialog.getByText('Status colors', exact);
  const minimap = dialog.locator('.react-flow__minimap');
  for (const width of [320, 390, 430]) {
    await page.setViewportSize({ width, height: 844 });
    await page.screenshot({ path: info.outputPath(`contained-${width}.png`), animations: 'disabled' });
    for (const name of [...controls, 'Fullscreen']) await expectDialogControlReachable(dialog, name);
    await expectNoOverlap(stages, selectedNode, `The selected node leaves the stage legend clear at ${width}px`);
    await expectNoOverlap(statusColors, minimap, `Status colors leaves the minimap clear at ${width}px`);
    await dialog.getByRole('button', { name: 'Fullscreen', ...exact }).click();
    for (const name of [...controls, 'Exit fullscreen']) await expectDialogControlReachable(dialog, name);
    await expectNoOverlap(stages, selectedNode, `The fullscreen stage legend stays clear at ${width}px`);
    await expectNoOverlap(statusColors, minimap, `The fullscreen minimap stays clear at ${width}px`);
    await expectDialogControlReachable(dialog, 'Show details');
    if (width === 430) {
      await statusColors.click();
      await expect(dialog.getByLabel('Node status legend').getByText('validated', exact)).toBeVisible();
      await expectNoOverlap(statusColors.locator('..'), minimap, 'Expanded status colors leave the minimap clear');
      await statusColors.click();
    }
    await page.screenshot({ path: info.outputPath(`fullscreen-${width}.png`), animations: 'disabled' });
    await dialog.getByRole('button', { name: 'Exit fullscreen', ...exact }).click();
  }

  await dialog.getByRole('button', { name: 'Origin / derivation', ...exact }).click();
  await assertEdges(dialog, originEdges);
  await expectNoOverlap(stages, selectedNode, 'The origin stage legend stays clear');

  await page.setViewportSize({ width: 320, height: 440 });
  await dialog.getByRole('button', { name: 'Close', ...exact }).focus();
  await page.keyboard.press('Tab');
  await expect(showDetails).toBeFocused();
  await expectDialogControlReachable(dialog, 'Show details');
  await page.screenshot({ path: info.outputPath('short-viewport-focus.png'), animations: 'disabled' });
  await page.keyboard.press('Enter');
  const detail = page.getByRole('dialog', { name: 'Lineage Spec A', ...exact });
  await expect(detail).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(detail).toHaveCount(0);
  await expect(dialog).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(open).toBeFocused();
});

test('lineage from an entity detail stays interactive across drill-down and Back', async ({ page }, info) => {
  test.skip(process.env.PULSE_INSTALLED_LINEAGE_NESTED_TEST !== '1', 'Requires the Lite dialog layering fix');
  const open = await openSpec(page, 'Lineage Spec A');
  await open.click();
  const graph = page.getByRole('dialog', { name: 'SDLC Lineage' });
  await node(graph, 'spec:lineage-spec-a').click();
  await graph.getByRole('button', { name: 'Show details', ...exact }).click();

  const spec = page.getByRole('dialog', { name: 'Lineage Spec A' });
  const specGraph = spec.getByRole('button', { name: 'Open lineage graph', ...exact });
  await expect(specGraph).toBeVisible();
  await specGraph.click();
  await expect(graph.getByTitle('Close', exact)).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(graph).toHaveCount(0);
  await expect(specGraph).toBeFocused();

  await specGraph.click();
  const task = node(graph, 'task:lineage-task');
  await task.click();
  await page.screenshot({ path: info.outputPath('nested-lineage.png'), animations: 'disabled' });
  const taskRead = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/cards/lineage-task');
  await graph.getByRole('button', { name: 'Show details', ...exact }).click();
  expect((await taskRead).ok()).toBe(true);
  await expect(page.getByRole('heading', { name: 'Lineage Task', ...exact })).toBeVisible();
  await expect(graph).toHaveCount(0);

  await page.getByTestId('modal-stack-back').click();
  await expect(graph).toBeVisible();
  await expect(graph.getByRole('button', { name: 'Show details', ...exact })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(graph).toHaveCount(0);
  await expect(specGraph).toBeVisible();
});
