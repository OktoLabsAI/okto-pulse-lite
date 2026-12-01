async (page) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-28T00:00:00.000Z', skippedAll: true,
      skippedAllAt: '2026-11-28T00:00:00.000Z', tours: {},
    }));
  });
  const runs = [];
  const path = url => new URL(url).pathname;
  const writes = [];
  page.on('request', request => {
    if (['POST', 'PATCH', 'PUT', 'DELETE'].includes(request.method())
        && /^\/api\/v1\/(?:architecture|specs)(?:\/|$)/.test(path(request.url()))
        && !path(request.url()).endsWith('/validate')) {
      writes.push({ method: request.method(), path: path(request.url()).replace(/[0-9a-f-]{36}/g, '{id}') });
    }
  });
  for (const { title, width, height } of [
    { title: 'Desktop', width: 1440, height: 960 },
    { title: 'Mobile', width: 390, height: 844 },
  ]) {
    await page.setViewportSize({ width, height });
    await page.reload();
    const board = page.getByRole('button', { name: 'Connection audit Board', exact: true });
    const sidebar = page.getByRole('button', { name: 'Show sidebar', exact: true });
    await board.or(sidebar).first().waitFor();
    if (await sidebar.isVisible()) await sidebar.click();
    await board.click();
    const hide = page.getByRole('button', { name: 'Hide sidebar', exact: true });
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await page.getByRole('button', { name: 'Specs', exact: true }).first().click();
    const specTitle = 'Connection audit ' + title;
    await page.getByRole('heading', { name: specTitle, exact: true }).click();
    const detail = page.getByRole('dialog', { name: specTitle, exact: true });
    await detail.getByRole('tab', { name: /^Resources/ }).click();
    await detail.getByRole('tab', { name: /^Architecture(?:\s+\d+)?$/ }).click();
    await detail.getByRole('button', { name: 'Imported connection layout', exact: true }).click();
    await detail.getByRole('button', { name: 'Fullscreen diagram', exact: true }).press('Enter');
    await detail.getByRole('button', { name: 'Fit to view', exact: true }).click();
    const connection = detail.getByTestId('architecture-element-edge');
    if (width === 1440) await connection.click();
    else await connection.press('Enter');
    const panel = detail.getByText('Linked Interfaces', { exact: true }).locator('xpath=../..');
    await panel.waitFor();
    if (!await panel.evaluate(el => el.tagName === 'ASIDE')) throw new Error('Connection panel did not open');
    const storage = panel.getByRole('checkbox', { name: /Storage API/ });
    const direction = panel.getByRole('combobox', { name: 'Connection type', exact: true });
    if (await storage.isChecked() || await direction.inputValue() !== 'direct') {
      throw new Error('The seeded connection did not start with Direct and no interface');
    }
    await storage.press('Space');
    if (!await storage.isChecked()) throw new Error('Space did not link the interface');
    await direction.selectOption('elbow');
    if (await direction.inputValue() !== 'elbow') throw new Error('Connection type did not update');
    const bounds = value => ({
      x: Math.round(value.x), y: Math.round(value.y),
      width: Math.round(value.width), height: Math.round(value.height),
    });
    const panelBounds = bounds(await panel.boundingBox());
    const selectorBounds = bounds(await direction.boundingBox());
    await page.screenshot({ path: `connection-panel-${width}.png`, animations: 'disabled' });
    await detail.getByRole('button', { name: 'Exit fullscreen', exact: true }).press('Enter');

    const save = detail.getByRole('button', { name: 'Save', exact: true });
    const enabledSave = save.and(detail.locator('button:enabled'));
    const acknowledge = detail.getByRole('checkbox', { name: /I reviewed these architecture warnings/ });
    await enabledSave.or(acknowledge).first().waitFor();
    const warningsAcknowledged = await acknowledge.isVisible();
    if (warningsAcknowledged && !await acknowledge.isChecked()) await acknowledge.check();
    await enabledSave.waitFor();
    const response = page.waitForResponse(response => response.request().method() === 'PATCH'
      && /^\/api\/v1\/architecture\/[^/]+$/.test(path(response.url())));
    await enabledSave.press('Enter');
    const saved = await response;
    if (saved.status() !== 200) throw new Error(`Architecture save returned ${saved.status()}`);
    const request = saved.request().postDataJSON();
    const diagram = request.diagrams[0];
    const payload = typeof diagram.adapter_payload === 'string' ? JSON.parse(diagram.adapter_payload) : diagram.adapter_payload;
    const edge = payload.elements.find(element => element.id === 'edge');
    if (edge.connectionType !== 'elbow' || edge.linkedInterfaceIds.length !== 1) {
      throw new Error('The native save did not send both connection edits');
    }
    runs.push({
      width, height, selectedBy: width === 1440 ? 'pointer' : 'enter', interfaceSelected: true,
      connectionType: edge.connectionType, versionGuard: request.expected_version,
      status: saved.status(), warningsAcknowledged, panelBounds, selectorBounds,
    });
  }
  return { browserVersion: page.context().browser()?.version() ?? null, writes, runs };
}
