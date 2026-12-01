async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Open a disposable loopback installation');
  const promptKey = 'okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0';
  const visibility = { state: 'visible', timeout: 20000 };
  const panel = page.getByTestId('metrics-settings-panel');
  const close = panel.getByRole('button', { name: 'Close metrics settings' });
  const toggle = panel.getByRole('switch');
  const labeledMenu = page.getByRole('button', { name: 'Board and application menu' });
  const taggedMenu = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
  const metricsItem = page.getByTestId('menu-metrics');
  const metricWrites = [];
  const metricErrors = [];
  const isMetrics = url => url.startsWith(origin + '/api/v1/metrics/');
  page.on('request', request => {
    if (isMetrics(request.url()) && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) {
      metricWrites.push(request.method() + ' ' + new URL(request.url()).pathname);
    }
  });
  page.on('response', response => {
    if (isMetrics(response.url()) && response.status() !== 200) {
      metricErrors.push(response.status() + ' ' + new URL(response.url()).pathname);
    }
  });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });

  async function readConsent() {
    const response = await page.request.get(origin + '/api/v1/metrics/local/summary?window_days=7');
    if (response.status() !== 200) throw new Error('Metrics summary request failed');
    const summary = await response.json();
    return {
      source: summary.source,
      mode: summary.ui_mode,
      consent: summary.consent,
      schema_version: summary.schema_version,
    };
  }

  async function observe(title, screenshot, accessible) {
    await panel.getByRole('heading', { name: title, exact: true }).waitFor(visibility);
    await panel.getByText('Current setting: Off', { exact: true }).waitFor(visibility);
    await panel.getByTestId('metrics-scope').waitFor(visibility);
    await panel.getByText('Anonymous metrics included', { exact: true }).waitFor(visibility);
    if (await toggle.getAttribute('aria-checked') !== 'false') throw new Error('Metrics sending is active');
    const initialFocusOnClose = await close.evaluate(node => node === document.activeElement);
    if (accessible && !initialFocusOnClose) throw new Error('The Lite panel did not focus its Close button');
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await page.screenshot({ path: screenshot, animations: 'disabled', caret: 'hide', scale: 'css' });
    return {
      title,
      mode: 'off',
      dialog: await page.getByRole('dialog', { name: title, exact: true }).isVisible(),
      switch_named: await panel.getByRole('switch', { name: 'Send metrics', exact: true }).isVisible(),
      initial_focus_on_close: initialFocusOnClose,
      screenshot,
    };
  }

  const before = await readConsent();
  if (before.mode !== 'off' || before.source !== 'default') throw new Error('Expected a clean metrics fixture');
  const cases = [];
  for (const [size, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(key => localStorage.removeItem(key), promptKey);
    await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    await labeledMenu.or(taggedMenu).first().waitFor(visibility);
    const accessible = await labeledMenu.isVisible();
    const menu = accessible ? labeledMenu : taggedMenu;
    const startup = await observe('Metrics opt-in', size + '-opt-in.png', accessible);
    await panel.getByRole('button', { name: 'Not now', exact: true }).press('Enter');
    await panel.waitFor({ state: 'hidden', timeout: 10000 });
    startup.dismissed = await page.evaluate(key => Boolean(localStorage.getItem(key)), promptKey);
    if (!startup.dismissed) throw new Error('Startup dismissal was not saved in the browser');
    await page.reload({ waitUntil: 'domcontentloaded' });
    await menu.waitFor(visibility);
    if (await panel.isVisible()) throw new Error('The startup prompt reopened after reload');
    startup.dismissal_survives_reload = true;

    await menu.press('Enter');
    await metricsItem.waitFor(visibility);
    let reached = false;
    for (let tabs = 0; tabs < 16; tabs++) {
      if (await metricsItem.evaluate(node => node === document.activeElement)) {
        reached = true;
        break;
      }
      await page.keyboard.press('Tab');
    }
    if (!reached) throw new Error('The keyboard did not reach the Metrics menu item');
    await page.keyboard.press('Enter');
    const settings = await observe('Metrics', size + '-settings.png', accessible);
    const summaryResponse = page.waitForResponse(response =>
      isMetrics(response.url()) && new URL(response.url()).pathname.endsWith('/local/summary'), { timeout: 15000 });
    await panel.getByRole('button', { name: 'Refresh', exact: true }).press('Enter');
    settings.refreshed_status = (await summaryResponse).status();
    await panel.getByText('Current setting: Off', { exact: true }).waitFor(visibility);
    await panel.getByRole('button', { name: 'Refresh', exact: true }).waitFor(visibility);
    await page.keyboard.press('Escape');
    await panel.waitFor({ state: 'hidden', timeout: 10000 });
    settings.dismissed = true;
    cases.push({ size, viewport: [width, height], startup, settings });
  }
  const after = await readConsent();
  if (JSON.stringify(before) !== JSON.stringify(after) || metricWrites.length || metricErrors.length) {
    throw new Error(JSON.stringify({ before, after, metricWrites, metricErrors }));
  }
  return { cases, before, after, metric_writes: metricWrites, metric_errors: metricErrors };
}
