async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) {
    throw new Error('Open the disposable loopback server before running the replay');
  }
  const boardName = 'Stage creation fixture';
  const viewports = { desktop: [1440, 960], mobile: [390, 844] };
  const forms = [
    ['story', 'Stories', /^New Story$/],
    ['ideation', 'Ideations', /^New Ideation$/],
    ['refinement', 'Refinements', /^New Refinement$/],
    ['spec', 'Specs', /^New Spec$/],
    ['card', 'Tasks', /^Add card to Not Started$/i],
  ];
  const visible = { state: 'visible', timeout: 25000 };
  const button = (name, parent = page) => parent.getByRole('button', { name, exact: true });
  const writes = [];
  const otherRequests = new Set();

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
    const response = await page.request.get(origin + '/api/v1' + path, { timeout: 60000 });
    if (!response.ok()) throw new Error(path + ' returned HTTP ' + response.status());
    return response.json();
  }
  const board = (await read('/boards')).find(row => row.name === boardName);
  if (!board) throw new Error('The disposable fixture Board is missing');
  const collectionPaths = ['stories', 'topics', 'ideations', 'refinements', 'specs', 'cards'].map(
    name => '/boards/' + board.id + '/' + name);
  const readCollections = () => Promise.all(collectionPaths.map(read));
  const before = await readCollections();
  page.on('request', request => {
    if (!request.url().startsWith(origin + '/api/v1/') || ['GET', 'HEAD', 'OPTIONS'].includes(request.method())) {
      return;
    }
    const path = new URL(request.url()).pathname.slice('/api/v1'.length);
    const action = request.method() + ' ' + path.replace(board.id, '{board_id}');
    if (collectionPaths.includes(path) || /^\/(stories|topics|ideations|refinements|specs|cards)\//.test(path)) {
      writes.push(action);
    } else {
      otherRequests.add(action);
    }
  });

  const results = [];
  for (const [viewport, [width, height]] of Object.entries(viewports)) {
    await page.setViewportSize({ width, height });
    const response = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    if (response.status() !== 200) throw new Error('Installed frontend did not load');
    const boardButton = button(boardName);
    const showSidebar = button('Show sidebar');
    await boardButton.or(showSidebar).first().waitFor(visible);
    if (await showSidebar.isVisible() && !await boardButton.isVisible()) await showSidebar.press('Enter');
    await boardButton.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hideSidebar = button('Hide sidebar');
    if (viewport === 'mobile' && await hideSidebar.isVisible()) await hideSidebar.press('Enter');

    for (const [form, stage, trigger] of forms) {
      const navigation = button(stage, page.getByRole('group', { name: 'Board views' }));
      await navigation.press('Enter');
      if (form === 'story') {
        await page.getByText('Fixture topic', { exact: true }).first().waitFor({ ...visible, state: 'attached' });
      }
      const opener = button(trigger);
      await opener.and(page.locator('button:enabled')).first().waitFor(visible);
      await opener.first().press('Enter');
      const heading = 'New ' + form[0].toUpperCase() + form.slice(1);
      const title = page.getByRole('heading', { name: heading, exact: true });
      await title.waitFor(visible);
      const namedDialog = page.getByRole('dialog', { name: heading, exact: true });
      const hasDialogRole = await namedDialog.isVisible();
      const dialog = hasDialogRole ? namedDialog : page.locator('.fixed.inset-0.z-50 > div').filter({ has: title });
      await dialog.waitFor(visible);
      if (form === 'refinement') await dialog.locator('select').first().waitFor(visible);
      const keyboardFocus = await dialog.evaluate(body => {
        const active = document.activeElement;
        const observation = {
          inside_dialog: body.contains(active),
          tag: active.tagName.toLowerCase(),
          label: active.getAttribute('aria-label') || active.title || active.innerText?.trim() || null,
        };
        // Compare rendering after recording the native keyboard focus.
        if (active instanceof HTMLElement) active.blur();
        return observation;
      });
      await page.mouse.move(0, 0);
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      });
      const screenshot = viewport + '-new-' + form + '.png';
      await page.screenshot({ path: screenshot, animations: 'disabled', caret: 'hide', scale: 'css' });
      const fields = await dialog.locator('input:not([type=hidden]), select, textarea').count();
      const labels = await dialog.evaluate(body => Array.from(body.querySelectorAll('label, [role="group"][aria-labelledby]'))
        .map(node => node.tagName === 'LABEL' ? node.innerText
          : document.getElementById(node.getAttribute('aria-labelledby'))?.innerText)
        .map(text => text?.trim()).filter(Boolean));
      const dialogBox = await dialog.boundingBox();
      const cancel = button(form === 'story' && !hasDialogRole ? 'Close' : 'Cancel', dialog).last();
      if (await cancel.isVisible()) await cancel.press('Enter');
      else await dialog.press('Escape');
      await dialog.waitFor({ state: 'hidden', timeout: 10000 });
      results.push({ screenshot, viewport, width, height, heading, theme: 'light',
        fields, labels, dialog: dialogBox, named_dialog: hasDialogRole, keyboard_focus: keyboardFocus, dismissed: true });
    }
  }
  const collectionsUnchanged = JSON.stringify(before) === JSON.stringify(await readCollections());
  if (!collectionsUnchanged || writes.length !== 0) throw new Error('Browser changed a fixture collection: ' + writes.join(', '));
  return { results, collections_unchanged: collectionsUnchanged, writes: writes.length,
    other_requests: [...otherRequests].sort() };
}
