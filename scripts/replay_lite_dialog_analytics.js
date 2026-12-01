async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const boards = await (await page.request.get(origin + '/api/v1/boards')).json();
  const board = boards.find(item => item.name === 'My Board');
  if (!board) throw new Error('The default fixture Board is missing');
  const activations = new Set(boards.map(item => '/api/v1/boards/' + item.id + '/runtime/activate'));
  const writes = new Set(), serverErrors = new Set(), activationErrors = new Set();
  page.on('request', request => {
    if (!request.url().startsWith(origin + '/api/v1/') || ['GET', 'HEAD', 'OPTIONS'].includes(request.method())) return;
    const path = new URL(request.url()).pathname;
    if (request.method() !== 'POST' || (!activations.has(path) && path !== '/api/v1/workspace-revisions/query')) {
      writes.add(request.method() + ' ' + path);
    }
  });
  page.on('response', response => {
    if (!response.url().startsWith(origin + '/api/v1/') || response.status() < 500) return;
    const path = new URL(response.url()).pathname;
    const errors = activations.has(path) ? activationErrors : serverErrors;
    errors.add(response.status() + ' ' + (activations.has(path) ? '/api/v1/boards/{id}/runtime/activate' : path));
  });
  const key = 'okto.onboarding.completed.v1';
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
  const visible = { state: 'visible', timeout: 45000 };
  const heading = (container, name) => container.getByRole('heading', { name, exact: true });
  const button = name => page.getByRole('button', { name, exact: true });
  const onboarding = page.getByTestId('onboarding-modal');
  const createBoard = page.locator('.modal-content').filter({ has: heading(page, 'New Board') });
  const cases = [];

  async function open(path) {
    const response = await page.goto(origin + path, { waitUntil: 'domcontentloaded' });
    if (response?.status() !== 200) throw new Error('Document failed to load: ' + path);
    return response.status();
  }

  async function capture(label, container, details, screenshotTarget = page) {
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await screenshotTarget.screenshot({ path: label + '.png', animations: 'disabled', caret: 'hide', scale: 'css' });
    const { width, height } = page.viewportSize();
    cases.push({ label, viewport: [width, height], theme: 'light', passed: true,
      headings: await container.getByRole('heading').allTextContents(), ...details });
  }

  const views = [
    ['canonical-coverage', 'Coverage & Traceability', 'Per-Spec Code Evidence Matrix'],
    ['delivery-intelligence', 'Delivery Intelligence', 'No delivery evidence in this period'],
    ['flow-health', 'Flow Health & Governed Rework', 'Governed subjects'],
    ['kg-effectiveness', 'KG Health & Cognitive Effectiveness', 'Diagnostics & next steps'],
    ['bug-clusters', 'Bug clusters', /No clusters (found in the available observations|in this scope)\./],
  ];
  for (const [size, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(key => localStorage.removeItem(key), key);
    const document_status = await open('/');
    await heading(onboarding, 'Welcome to Okto Pulse').waitFor(visible);
    await capture(size + '-onboarding', onboarding, { path: '/', document_status, stage: 'modal' });
    await button('Close onboarding').press('Enter');
    await onboarding.waitFor({ state: 'hidden' });
    const launcher = button('New board'), showSidebar = button('Show sidebar');
    await launcher.or(showSidebar).first().waitFor(visible);
    if (await showSidebar.isVisible()) await showSidebar.press('Enter');
    await launcher.press('Enter');
    await heading(createBoard, 'New Board').waitFor(visible);
    const name = createBoard.getByPlaceholder('E.g.: Project X');
    const description = createBoard.getByPlaceholder('Describe the board...');
    await name.fill('Replay Board');
    await description.fill('Disposable fixture.');
    const cancel = createBoard.getByRole('button', { name: 'Cancel', exact: true });
    await cancel.focus();
    await capture(size + '-create-board', createBoard, { path: '/', document_status, stage: 'modal', submitted: false,
      fields: { name: await name.inputValue(), description: await description.inputValue() } }, createBoard);
    await cancel.press('Enter');
    await createBoard.waitFor({ state: 'hidden' });

    for (const [view, title, ready] of views) {
      const status = await open('/analytics/boards/' + board.id + '/' + view);
      await heading(page, title).waitFor(visible);
      await page.getByText(ready, { exact: typeof ready === 'string' }).waitFor(visible);
      const alerts = await page.getByRole('alert').allTextContents();
      if (alerts.length) throw new Error('Unexpected Analytics alerts: ' + JSON.stringify(alerts));
      await capture(size + '-' + view, page, { path: '/analytics/boards/{id}/' + view, document_status: status,
        stage: 'page', board: board.name, alerts });
    }
  }
  if (writes.size || serverErrors.size) throw new Error(JSON.stringify({ writes: [...writes], errors: [...serverErrors] }));
  return { cases, writes: [...writes], server_errors: [...serverErrors], activation_errors: [...activationErrors] };
}
