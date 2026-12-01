async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const boards = await (await page.request.get(origin + '/api/v1/boards')).json();
  const board = boards.find(item => item.name === 'Stage creation fixture');
  if (!board) throw new Error('Disposable discovery Board missing');
  const base = '/api/v1/kg/boards/' + board.id;
  const search = '/api/v1/kg/global/search';
  const nodeTitle = 'Retained Bug';
  const node = { id: 'bug', title: nodeTitle, node_type: 'Bug', content: 'Fixture report for the retained node.',
    source_confidence: 0.9, relevance_score: 1, graph_layer: 'canonical' };
  const sourceTitle = 'Fixture bug report';
  const readKeys = new Map([[base + '/graph','graph'], [search,'search'], [base + '/nodes/bug','node'],
    [base + '/nodes/bug/source','source']]);
  let resolved = false;
  let witnessed = new Set();
  await page.route(url => url.origin === origin && readKeys.has(url.pathname), async route => {
    if (route.request().method() !== 'GET') throw new Error('Graph fixtures accept only reads');
    const url = new URL(route.request().url());
    const key = readKeys.get(url.pathname);
    if (key === 'search' && url.searchParams.get('q') !== nodeTitle) throw new Error('Unexpected discovery query');
    const reference = 'card:fixture-bug';
    const responses = {
      graph: { nodes: [node], edges: [], metadata: { edge_read_status: 'ok' }, next_cursor: null },
      search: { results: [{ board_id: board.id, id: node.id, title: node.title, summary: node.content,
        node_type: node.node_type, graph_layer: 'canonical', similarity: 0.98 }], total: 1, graph_layer: 'canonical' },
      node: resolved ? { ...node, source_artifact_ref: reference } : node,
      source: resolved ? { status: 'resolved', source_artifact_ref: reference,
        target: { board_id: board.id, entity_type: 'card', entity_kind: 'bug', entity_id: 'fixture-bug', title: sourceTitle, source_version: 7 } }
        : { status: 'missing_source', source_artifact_ref: null, target: null },
    };
    witnessed.add(key);
    await route.fulfill({ json: responses[key] });
  });

  const activity = new Set();
  page.on('request', request => {
    if (request.url().startsWith(origin + '/api/v1/') && !['GET','HEAD','OPTIONS'].includes(request.method())) {
      activity.add(request.method() + ' ' + new URL(request.url()).pathname.replace(/\/boards\/[^/]+/,'/boards/{id}'));
    }
  });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });

  const visible = { state: 'visible', timeout: 30000 };
  const button = (name, root = page) => root.getByRole('button', { name, exact: typeof name === 'string' });
  const modal = page.getByRole('dialog', { name: 'Node detail', exact: true });
  const input = page.getByTestId('discovery-search-input');
  const states = {};
  for (const state of ['node-detail-modal','node-detail-source']) {
    resolved = state === 'node-detail-source';
    const cases = [];
    for (const [size,width,height] of [['desktop',1440,900],['mobile',390,844]]) {
      witnessed = new Set();
      await page.setViewportSize({ width,height });
      const open = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
      if (open?.status() !== 200) throw new Error('Installed frontend did not load');
      const selected = button(board.name), show = button('Show sidebar');
      await selected.or(show).first().waitFor(visible);
      if (await show.isVisible() && !await selected.isVisible()) await show.press('Enter');
      await selected.press('Enter');
      await page.getByRole('banner').getByText('/ ' + board.name, { exact: true }).waitFor(visible);
      const hide = button('Hide sidebar');
      if (width === 390 && await hide.isVisible()) await hide.press('Enter');
      const named = button('Board and application menu');
      const tagged = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
      await (await named.isVisible() ? named : tagged).press('Enter');
      const graph = page.waitForResponse(response => new URL(response.url()).pathname === base + '/graph');
      await button('Knowledge Graph').press('Enter');
      if ((await graph).status() !== 200) throw new Error('Fixture graph did not render');
      await button('Global Discovery').press('Enter');
      await input.fill(nodeTitle);
      await input.press('Enter');
      const result = page.getByTestId('global-search-result-bug');
      await result.waitFor(visible);
      const opener = button(nodeTitle, result);
      const openedBy = await opener.isVisible() ? 'keyboard' : 'pointer';
      if (openedBy === 'keyboard') await opener.press('Enter');
      else await result.click();
      const title = modal.getByRole('heading', { name: nodeTitle, exact: true });
      await title.waitFor(visible);
      const details = modal.getByTestId('kg-node-source');
      const message = resolved ? sourceTitle : 'No source was recorded for this node.';
      await details.getByText(message, { exact: true }).waitFor(visible);
      const row = { size, viewport: [width,height], passed: true, node: nodeTitle, panelHeading: await title.innerText(),
        source: 'global-search', modal: await modal.getAttribute('aria-modal') === 'true', openedBy, reads: [...witnessed] };
      if (resolved) {
        await details.getByText('Recorded against version 7. Opens the current entity.', { exact: true }).waitFor(visible);
        await button('Open bug: ' + sourceTitle, details).waitFor(visible);
        row.resolvedSource = message;
        row.recordedVersion = 7;
      }
      await page.mouse.move(0,0);
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await modal.locator(':scope > div').screenshot({ path: size + '-' + state + '.png', animations: 'disabled', caret: 'hide', scale: 'css' });
      await page.keyboard.press('Escape');
      await modal.waitFor({ state: 'hidden' });
      row.closedByEscape = true;
      row.searchRemains = await input.isVisible();
      row.queryPreserved = row.searchRemains && await input.inputValue() === nodeTitle;
      cases.push(row);
    }
    states[state] = cases;
  }
  if ([...activity].some(action => action !== 'POST /api/v1/boards/{id}/runtime/activate')) throw new Error(JSON.stringify([...activity]));
  return { graphFixture: 'global-search:Retained Bug', states, activity: [...activity].sort() };
}
