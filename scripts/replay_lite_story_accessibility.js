async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Open a disposable Story server on loopback');
  const boardName = 'Story keyboard fixture';
  const visible = { state: 'visible', timeout: 25000 };
  const button = (name, root = page) => root.getByRole('button', { name, exact: true });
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
  async function read(path) {
    const response = await page.request.get(origin + '/api/v1' + path, { timeout: 30000 });
    if (!response.ok()) throw new Error(path + ' returned HTTP ' + response.status());
    return response.json();
  }
  const board = (await read('/boards')).find(row => row.name === boardName);
  if (!board) throw new Error('Disposable Story Board is missing');
  const collection = '/boards/' + board.id + '/stories';
  const collectionRows = async () => {
    const response = await read(collection);
    return Array.isArray(response) ? response : response.items;
  };
  const initialRows = await collectionRows();
  const runs = [];
  for (const [width, height] of [[1440, 960], [390, 844]]) {
    await page.setViewportSize({ width, height });
    const response = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    if (response.status() !== 200) throw new Error('Historical frontend is unavailable');
    const showSidebar = button('Show sidebar');
    const boardButton = button(boardName);
    await boardButton.or(showSidebar).first().waitFor(visible);
    if (await showSidebar.isVisible() && !await boardButton.isVisible()) await showSidebar.press('Enter');
    await boardButton.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hideSidebar = button('Hide sidebar');
    if (width === 390 && await hideSidebar.isVisible()) await hideSidebar.press('Enter');
    await button('Stories', page.getByRole('group', { name: 'Board views' })).press('Enter');
    await page.getByText('Fixture topic', { exact: true }).first().waitFor({ ...visible, state: 'attached' });
    const opener = button('New Story').first();
    const dialog = page.getByRole('dialog', { name: 'New Story', exact: true });
    await opener.press('Enter');
    await dialog.waitFor(visible);
    const names = [
      ['title', 'textbox', /^Title\s*\*?$/],
      ['topic', 'combobox', /^Topic\s*\*?$/],
      ['status', 'combobox', /^Status$/],
      ['actor', 'textbox', /^Actor$/],
      ['goal', 'textbox', /^Goal$/],
      ['benefit', 'textbox', /^Benefit$/],
      ['description', 'textbox', /^Description\s*\*?$/],
      ['labels', 'textbox', /^Labels$/],
    ];
    const present = [];
    const controls = new Map();
    for (const [field, role, name] of names) {
      const element = dialog.getByRole(role, { name });
      controls.set(field, element);
      if (await element.count() === 1 && await element.isVisible()) present.push(field);
    }
    const required = await dialog.locator('[required], [aria-required="true"]').count();
    const statusHelp = await controls.get('status').evaluate(control => {
      const description = control.getAttribute('aria-describedby');
      return description ? document.getElementById(description)?.textContent?.trim() : null;
    });

    const first = button('Expand', dialog);
    const final = button('Close', dialog).last();
    const focused = node => node.evaluate(element => document.activeElement === element);
    await final.focus();
    await page.keyboard.press('Tab');
    const wrapsForward = await focused(first);
    await first.focus();
    await page.keyboard.press('Shift+Tab');
    const wrapsBack = await focused(final);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden', timeout: 10000 });
    const restored = await focused(opener);
    if (!wrapsForward || !wrapsBack || !restored) {
      throw new Error(JSON.stringify({ width, wrapsForward, wrapsBack, restored }));
    }

    const row = { width, present, required, statusHelp, wrapsForward, wrapsBack, restored, created: null };
    if (present.includes('title')) {
      const title = 'Keyboard Story at ' + width;
      const description = 'Disposable keyboard entry for the installed Story test.';
      await opener.press('Enter');
      await dialog.waitFor(visible);
      await controls.get('title').focus();
      await page.keyboard.insertText(title);
      await controls.get('description').focus();
      await page.keyboard.insertText(description);
      const saved = page.waitForResponse(result => result.url() === origin + '/api/v1' + collection
        && result.request().method() === 'POST', { timeout: 40000 });
      await button('Save', dialog).press('Enter');
      const response = await saved;
      if (response.status() !== 201) throw new Error('Native Story creation returned HTTP ' + response.status());
      const story = await response.json();
      const stored = await read('/stories/' + story.id);
      if (stored.title !== title || stored.description !== description || stored.status !== 'draft') {
        throw new Error('Native Story readback differs from the keyboard input');
      }
      await dialog.waitFor({ state: 'hidden', timeout: 10000 });
      row.created = { title };
      row.read_back = true;
    }
    runs.push(row);
  }
  const created = runs.filter(row => row.created).length;
  const finalRows = await collectionRows();
  if (finalRows.length !== initialRows.length + created) throw new Error('Unexpected Story writes in the fixture');
  if (!created && JSON.stringify(initialRows) !== JSON.stringify(finalRows)) throw new Error('Control collection changed');
  return { runs, created_count: created, original_stores_used: false };
}
