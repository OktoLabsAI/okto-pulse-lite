async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const boardName = 'My Board';
  const boards = await (await page.request.get(origin + '/api/v1/boards')).json();
  const board = boards.find(item => item.name === boardName);
  if (!board) throw new Error('The default fixture Board is missing');
  const visible = { state: 'visible', timeout: 45000 };
  const button = name => page.getByRole('button', { name, exact: true });
  const health = page.getByTestId('kg-health-view');
  const action = page.getByTestId('cognitive-action-center');
  const activationPaths = new Map(boards.map(board => ['/api/v1/boards/' + board.id + '/runtime/activate', board.name]));
  const writes = new Set();
  const errors = new Set();
  const activationErrors = [];
  page.on('request', request => {
    if (!request.url().startsWith(origin + '/api/v1/') || ['GET', 'HEAD', 'OPTIONS'].includes(request.method())) return;
    const path = new URL(request.url()).pathname;
    if (request.method() !== 'POST' || (!activationPaths.has(path) && path !== '/api/v1/workspace-revisions/query')) {
      writes.add(request.method() + ' ' + path);
    }
  });
  page.on('response', response => {
    if (!response.url().startsWith(origin + '/api/v1/') || response.status() < 500) return;
    const path = new URL(response.url()).pathname;
    if (activationPaths.has(path)) {
      activationErrors.push({ board: activationPaths.get(path), status: response.status() });
    } else {
      errors.add(response.status() + ' ' + path);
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

  async function chooseBoard(width) {
    await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    const selected = button(boardName), sidebar = button('Show sidebar');
    await selected.or(sidebar).first().waitFor(visible);
    if (await sidebar.isVisible() && !await selected.isVisible()) await sidebar.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hide = button('Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
  }

  async function openHealthFromMenu() {
    const namedMenu = button('Board and application menu');
    const taggedMenu = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
    await (await namedMenu.isVisible() ? namedMenu : taggedMenu).press('Enter');
    const item = button('KG Health');
    await item.waitFor(visible);
    for (let tabs = 0; tabs <= 16; tabs++) {
      if (await item.evaluate(node => node === document.activeElement)) {
        await page.keyboard.press('Enter');
        return;
      }
      await page.keyboard.press('Tab');
    }
    throw new Error('Keyboard did not reach the KG Health menu item');
  }

  const cases = [];
  async function capture(label, container, title) {
    const heading = container.getByRole('heading', { name: title, exact: true });
    await heading.waitFor(visible);
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    const screenshot = label + '.png';
    await page.screenshot({ path: screenshot, animations: 'disabled', caret: 'hide', scale: 'css' });
    const { width, height } = page.viewportSize();
    const url = new URL(page.url());
    cases.push({ label, viewport: [width, height], route: url.pathname, hash: url.hash, board: boardName,
      heading: title, headings: await container.getByRole('heading').allTextContents(), screenshot });
  }

  for (const [size, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height });
    await chooseBoard(width);
    await openHealthFromMenu();
    await page.waitForURL(url => url.pathname === '/kg-health', { timeout: 15000 });
    await health.getByText(/^Board: My Board/).waitFor(visible);
    const diagnostics = health.getByRole('link', { name: 'Diagnostics', exact: true });
    await diagnostics.waitFor(visible);
    for (const name of ['Queue & Dead Letter', 'Canonical Debt', 'Storage Footprint Proxy', 'Decay Scheduler']) {
      await health.getByRole('heading', { name, exact: true }).waitFor(visible);
    }
    await capture(size + '-kg-health', health, 'KG Health Dashboard');
    await diagnostics.press('Enter');
    await page.waitForURL(url => url.hash === '#kg-health-diagnostics', { timeout: 15000 });
    await page.waitForFunction(() => {
      const rect = document.getElementById('kg-health-diagnostics-title')?.getBoundingClientRect();
      return rect && rect.top >= 0 && rect.bottom <= window.innerHeight;
    });
    await capture(size + '-kg-diagnostics', health, 'Diagnostics');
    await button('Open Cognitive Action Center').press('Enter');
    await page.waitForURL(url => url.pathname === '/cognitive-action-center', { timeout: 15000 });
    await action.getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    await action.getByRole('heading', { name: 'Nothing needs attention here', exact: true }).waitFor(visible);
    await capture(size + '-cognitive-action-center', action, 'Resolve knowledge gaps');
  }
  if (writes.size || errors.size) throw new Error(JSON.stringify({ writes: [...writes], errors: [...errors] }));
  return { cases, writes: [...writes], errors: [...errors], activation_errors: activationErrors };
}
