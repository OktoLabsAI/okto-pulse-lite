async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Open a disposable navigation server on loopback');
  const boardName = 'Stage creation fixture';
  const routes = ['/', '/analytics', '/kg-health', '/cognitive-action-center'];
  const stages = ['Stories', 'Ideations', 'Refinements', 'Specs', 'Tasks'];
  const visible = { state: 'visible', timeout: 30000 };
  const button = (name, parent = page) => parent.getByRole('button', { name, exact: typeof name === 'string' });
  const boardViews = page.getByRole('group', { name: 'Board views' });
  const analytics = page.getByRole('heading', { name: 'Analytics', exact: true });
  const health = page.getByRole('heading', { name: 'KG Health Dashboard', exact: true });
  const action = page.getByTestId('cognitive-action-center');
  const screens = { '/': boardViews, '/analytics': analytics, '/kg-health': health, '/cognitive-action-center': action };
  const writes = new Set();
  const errors = new Set();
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
  const boards = await (await page.request.get(origin + '/api/v1/boards')).json();
  const board = boards.find(row => row.name === boardName);
  if (!board) throw new Error('The disposable navigation Board is missing');
  const localPath = url => new URL(url).pathname.replace(board.id, '{board_id}');
  page.on('response', response => {
    if (response.url().startsWith(origin + '/api/v1/') && response.status() >= 500) {
      errors.add(response.status() + ' ' + localPath(response.url()));
    }
  });
  page.on('request', request => {
    if (!request.url().startsWith(origin + '/api/v1/') || ['GET', 'HEAD', 'OPTIONS'].includes(request.method())) return;
    const path = localPath(request.url());
    if (request.method() !== 'POST'
        || !['/api/v1/boards/{board_id}/runtime/activate', '/api/v1/workspace-revisions/query'].includes(path)) {
      writes.add(request.method() + ' ' + path);
    }
  });
  const namedMenu = button('Board and application menu');
  const taggedMenu = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
  let menuLabel;
  async function fromMenu(name) {
    const named = await namedMenu.isVisible();
    menuLabel = named ? 'Board and application menu' : 'tagged menu icon';
    await (named ? namedMenu : taggedMenu).press('Enter');
    const item = button(name);
    await item.waitFor(visible);
    for (let tabs = 0; tabs <= 16; tabs++) {
      if (await item.evaluate(element => document.activeElement === element)) {
        await page.keyboard.press('Enter');
        return tabs;
      }
      await page.keyboard.press('Tab');
    }
    throw new Error('Keyboard focus did not reach the ' + name + ' menu item');
  }
  async function at(path) {
    await page.waitForURL(url => url.pathname === path, { timeout: 15000 });
    await screens[path].waitFor(visible);
    return new URL(page.url()).pathname;
  }
  async function chooseBoard(width) {
    await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    const selected = button(boardName), show = button('Show sidebar');
    await selected.or(show).first().waitFor(visible);
    if (await show.isVisible() && !await selected.isVisible()) await show.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hide = button('Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await boardViews.waitFor(visible);
  }
  function same(actual, expected) {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) throw new Error(JSON.stringify({ actual, expected }));
  }

  const results = [];
  for (const [width, height] of [[1440,900],[390,844]]) {
    await page.setViewportSize({ width, height });
    await chooseBoard(width);
    const cases = {};
    for (const route of routes) {
      const response = await page.goto(origin + route, { waitUntil: 'domcontentloaded' });
      if (!response || response.status() !== 200) throw new Error('Direct route failed: ' + route);
      await at(route);
      cases['direct ' + route] = { route, status: response.status(), rendered: true, passed: true };
    }
    await chooseBoard(width);
    const first = boardViews.getByRole('button', { pressed: true });
    const defaultTab = (await first.innerText()).trim();
    const selected = [];
    for (const stage of stages) {
      const item = button(stage, boardViews);
      await item.press('Enter');
      await item.and(boardViews.getByRole('button',{pressed:true})).waitFor(visible);
      selected.push(stage);
    }
    if (defaultTab !== 'Stories') throw new Error('Unexpected default Board view: ' + defaultTab);
    cases['SDLC tabs from Board'] = { selected, default_tab: defaultTab, passed: true };

    const analyticsTabs = await fromMenu('Analytics');
    const analyticsHistory = [await at('/analytics')];
    await page.goBack();
    analyticsHistory.push(await at('/'));
    await page.goForward();
    analyticsHistory.push(await at('/analytics'));
    await button(/Back to Board$/, analytics.locator('xpath=..')).press('Enter');
    analyticsHistory.push(await at('/'));
    same(analyticsHistory, ['/analytics', '/', '/analytics', '/']);
    cases['Analytics keyboard and browser history'] = { menu_tabs: analyticsTabs, steps: analyticsHistory, passed: true };

    const graphTabs = await fromMenu('KG Health');
    const graphHistory = [await at('/kg-health')];
    await button('Open Cognitive Action Center').press('Enter');
    graphHistory.push(await at('/cognitive-action-center'));
    await page.goBack();
    graphHistory.push(await at('/kg-health'));
    await page.goForward();
    graphHistory.push(await at('/cognitive-action-center'));
    await button('Close action center').press('Enter');
    graphHistory.push(await at('/'));
    same(graphHistory, ['/kg-health', '/cognitive-action-center', '/kg-health', '/cognitive-action-center', '/']);
    cases['KG and Action Center keyboard and browser history'] = { menu_tabs: graphTabs, steps: graphHistory, passed: true };

    await fromMenu('KG Health');
    await at('/kg-health');
    await button('Open Cognitive Action Center').press('Enter');
    await at('/cognitive-action-center');
    await button('Close action center').press('Enter');
    await page.waitForURL(url => url.pathname === '/', { timeout: 15000 });
    await action.waitFor({ state: 'hidden', timeout: 15000 });
    await health.waitFor(visible);
    cases['Close Action Center opened from KG'] = {
      final_path: new URL(page.url()).pathname, kg_health_visible: true,
      board_focus: await boardViews.evaluate(node => node.contains(document.activeElement)), passed: true,
    };
    if (width === 390) {
      await page.mouse.move(0, 0);
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await page.screenshot({ path: 'mobile-kg-after-close.png', animations: 'disabled', caret: 'hide', scale: 'css' });
    }
    results.push({ width, height, cases });
  }
  return { results, menu_label: menuLabel, writes: [...writes].sort(), server_errors: [...errors].sort() };
}
