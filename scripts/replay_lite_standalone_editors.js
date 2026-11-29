async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const fixtures = [];
  async function list(path) {
    const response = await page.request.get(origin + '/api/v1' + path);
    if (!response.ok()) throw new Error(path + ': ' + response.status());
    const body = await response.json();
    return Array.isArray(body) ? body : body.items;
  }
  async function create(path, data) {
    const response = await page.request.post(origin + '/api/v1' + path, { data });
    if (response.status() !== 201) throw new Error(path + ': ' + response.status() + ' ' + await response.text());
    fixtures.push([path.replace(/\/boards\/[^/]+/, '/boards/{id}'), response.status()]);
    const body = await response.text();
    return body ? JSON.parse(body) : null;
  }
  const name = 'R5 retained UI fixture';
  const board = (await list('/boards')).find(item => item.name === name) ?? await create('/boards', { name });
  const path = '/boards/' + board.id;
  const title = 'Fixture delivery spec';
  const spec = (await list(path + '/specs')).find(item => item.title === title) ??
    await create(path + '/specs', { title, delivery_context: 'greenfield' });
  const existingCards = new Set((await list(path + '/cards')).map(item => item.title));
  for (let index = 1; index <= 11; index++) {
    const title = 'Fixture task ' + String(index).padStart(2, '0');
    if (!existingCards.has(title)) {
      await create(path + '/cards', { title, spec_id: spec.id, description: 'Implementation fixture', status: 'not_started' });
    }
  }
  const guidelineTitle = 'Fixture delivery guideline';
  if (!(await list(path + '/guidelines')).some(item => item.guideline.title === guidelineTitle)) {
    await create(path + '/guidelines', { title: guidelineTitle, content: 'Record verified delivery evidence.' });
  }

  const errors = new Set();
  const writes = new Set();
  page.on('response', response => {
    if (!response.url().startsWith(origin + '/api/v1/') || response.status() < 500) return;
    errors.add(response.status() + ' ' + new URL(response.url()).pathname.replace(/\/boards\/[^/]+/, '/boards/{id}'));
  });
  page.on('request', request => {
    if (!request.url().startsWith(origin + '/api/v1/') || ['GET', 'HEAD', 'OPTIONS'].includes(request.method())) return;
    const path = new URL(request.url()).pathname;
    if (request.method() !== 'POST' || (!/^\/api\/v1\/boards\/[^/]+\/runtime\/activate$/.test(path) && path !== '/api/v1/workspace-revisions/query')) {
      writes.add(request.method() + ' ' + path);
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
  const visible = { state: 'visible', timeout: 35000 };
  const button = name => page.getByRole('button', { name, exact: true });
  const heading = name => page.getByRole('heading', { name, exact: true });
  const cases = [];

  async function snap(label, target = page) {
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await target.screenshot({ path: label + '.png', animations: 'disabled', caret: 'hide', scale: 'css' });
  }

  async function openBoard() {
    const response = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    if (response?.status() !== 200) throw new Error('Board document did not load');
    const selected = button(board.name), sidebar = button('Show sidebar');
    await selected.or(sidebar).first().waitFor(visible);
    if (await sidebar.isVisible() && !await selected.isVisible()) await sidebar.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + board.name, { exact: true }).waitFor(visible);
  }

  async function menu() {
    const named = button('Board and application menu');
    const tagged = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
    await (await named.isVisible() ? named : tagged).press('Enter');
    await button('Guidelines').waitFor(visible);
  }

  for (const [size, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height });
    await openBoard();
    const viewport = [width, height];
    await menu();
    const share = await button('Share').count();
    const presetControls = await button('Presets').count();
    if (presetControls) {
      await button('Presets').press('Enter');
      await heading('Built-in Presets').waitFor(visible);
      await snap(size + '-presets');
      await button('New Preset').press('Enter');
      await heading('New Preset').waitFor(visible);
      await snap(size + '-preset-editor');
      cases.push({ label: size + '-preset-editor', viewport, passed: true, presetControls, share });
      await openBoard();
      await menu();
    }
    cases.push({ label: size + '-presets', viewport, passed: true, presetControls, share });
    await button('Guidelines').press('Enter');
    await page.getByRole('button', { name: /^Board Guidelines/ }).press('Enter');
    await page.getByRole('button', { name: new RegExp(guidelineTitle) }).press('Enter');
    await button('Edit guideline').press('Enter');
    const editor = page.getByRole('dialog', { name: 'Edit guideline', exact: true });
    await editor.getByRole('heading', { name: 'New revision', exact: true }).waitFor(visible);
    const canAddMetric = await editor.getByTestId('add-semantic-metric').count();
    await snap(size + '-guideline-editor', editor);
    await page.keyboard.press('Escape');
    await editor.waitFor({ state: 'hidden', timeout: 10000 });
    cases.push({ label: size + '-guideline-editor', viewport, passed: true,
      closedByKeyboard: true, standaloneShareControls: share, canAddMetric });

    await openBoard();
    await button('Tasks').press('Enter');
    const expand = button('View all 11 cards from Not Started');
    await expand.waitFor(visible);
    await expand.press('Enter');
    const collapse = button('Show fewer cards from Not Started');
    await collapse.waitFor(visible);
    const column = page.locator('.kanban-column').filter({ has: collapse });
    const cards = column.getByRole('heading', { name: /^Fixture task \d+$/ });
    await cards.nth(10).waitFor({ state: 'attached', timeout: 25000 });
    const headings = await cards.allTextContents();
    await snap(size + '-kanban-expanded', column);
    await collapse.press('Enter');
    await expand.waitFor(visible);
    cases.push({ label: size + '-kanban-expanded', viewport, passed: true,
      expandedCount: headings.length, headings, collapsedByKeyboard: true });
  }
  if (writes.size) throw new Error(JSON.stringify([...writes]));
  return { cases, fixturePosts: fixtures, serverErrors: [...errors], domainWritesDuringCapture: [...writes] };
}
