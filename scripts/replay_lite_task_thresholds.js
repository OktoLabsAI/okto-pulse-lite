async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const name = 'Task Validation fixture';
  const labels = ['Min Confidence', 'Min Completeness', 'Max Drift'];
  const visible = { state: 'visible', timeout: 30000 };
  const boards = await (await page.request.get(origin + '/api/v1/boards')).json();
  const board = boards.find(item => item.name === name);
  if (!board) throw new Error('Fixture Board is missing');
  const boardSave = '/api/v1/boards/' + board.id;
  const templateSave = '/api/v1/default-board-config/versions';
  const menu = page.getByRole('button', { name: 'Board and application menu' });
  const dialog = page.getByRole('dialog', { name: 'Board', exact: true });
  const taskGate = dialog.getByRole('heading', { name: 'Task Validation Gate', exact: true })
    .locator('xpath=ancestor::section[1]');
  const field = label => taskGate.getByRole('spinbutton', { name: label, exact: true });
  const globalTab = dialog.getByRole('tab', { name: 'Global Default' });
  const writes = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path === boardSave && request.method() === 'PATCH') writes.push('board');
    if (path === templateSave && request.method() === 'POST') writes.push('template');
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

  async function openSettings() {
    await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    const sidebar = page.getByRole('button', { name: 'Show sidebar' });
    const selected = page.getByRole('button', { name, exact: true });
    await selected.or(sidebar).first().waitFor(visible);
    if (await sidebar.isVisible() && !await selected.isVisible()) await sidebar.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + name, { exact: true }).waitFor(visible);
    const hide = page.getByRole('button', { name: 'Hide sidebar' });
    if ((await page.viewportSize()).width === 390 && await hide.isVisible()) await hide.press('Enter');
    await menu.press('Enter');
    const boardItem = page.getByRole('button', { name: 'Board', exact: true });
    await boardItem.waitFor(visible);
    for (let count = 0; count < 20; count++) {
      if (await boardItem.evaluate(node => node === document.activeElement)) {
        await page.keyboard.press('Enter');
        await dialog.waitFor(visible);
        return;
      }
      await page.keyboard.press('Tab');
    }
    throw new Error('Keyboard did not reach Board settings');
  }

  async function values() {
    const result = {};
    for (const label of labels) {
      await field(label).waitFor(visible);
      if (!await field(label).and(taskGate.getByLabel(label, { exact: true })).count()) {
        throw new Error('Visible label is not associated with input: ' + label);
      }
      result[label] = Number(await field(label).inputValue());
    }
    return result;
  }

  function responseFor(path, method) {
    return page.waitForResponse(response => response.request().method() === method
      && new URL(response.url()).pathname === path, { timeout: 30000 });
  }

  async function capture(filename, label) {
    await field(label).scrollIntoViewIfNeeded();
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await page.screenshot({ path: filename, scale: 'css', animations: 'disabled', caret: 'hide' });
  }

  await page.setViewportSize({ width: 1440, height: 900 });
  await openSettings();
  const boardBefore = await values();
  const boardResponse = responseFor(boardSave, 'PATCH');
  await field('Min Confidence').press('ArrowUp');
  await field('Min Confidence').press('Enter');
  const boardSaved = await boardResponse;
  const boardSaveStatus = boardSaved.status();
  await boardSaved.finished();
  const boardSettings = await values();
  await capture('task-validation-board.png', 'Min Confidence');

  await globalTab.press('Enter');
  const templateBefore = await values();
  await field('Max Drift').press('ArrowUp');
  await field('Max Drift').press('Enter');
  const templateResponse = responseFor(templateSave, 'POST');
  await dialog.getByRole('button', { name: 'Save as new version' }).press('Enter');
  const templateSaved = await templateResponse;
  const templateSaveStatus = templateSaved.status();
  await templateSaved.finished();
  const templateSettings = await values();
  await capture('task-validation-global.png', 'Max Drift');

  await page.setViewportSize({ width: 390, height: 844 });
  await openSettings();
  const mobileBoard = await values();
  await capture('task-validation-board-mobile.png', 'Min Confidence');
  await globalTab.press('Enter');
  const mobileTemplate = await values();
  await capture('task-validation-global-mobile.png', 'Max Drift');
  if (boardSaveStatus !== 200 || templateSaveStatus !== 200 || writes.join(',') !== 'board,template') {
    throw new Error(JSON.stringify({ boardSaveStatus, templateSaveStatus, writes }));
  }
  return { boardBefore, boardSettings, boardSave: boardSaveStatus, templateBefore, templateSettings,
    templateSave: templateSaveStatus, mobileBoard, mobileTemplate, writes };
}
