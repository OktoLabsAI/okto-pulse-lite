async (page) => {
  const origin = 'http://127.0.0.1:60445';
  const edition = 'baseline';
  const boardName = 'Spec verification persistence replay';
  const decisionTitle = 'Keep the note available by identifier';
  const condition = 'The saved note is available after reopening.';
  const scenarioTitle = 'Verify stored note';
  const visible = {state: 'visible', timeout: 13000};
  const button = (root, name) => root.getByRole('button', {name, exact: true});
  const results = {};
  const wire = [];
  page.on('response', response => {
    const request = response.request();
    const url = new URL(request.url());
    const method = request.method();
    if (url.origin === origin && (method === 'PATCH' || (method === 'POST' && url.pathname.endsWith('/structured-entities/decision')))) {
      wire.push({method, path: url.pathname, status: response.status(), body: request.postDataJSON()});
    }
  });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({schemaVersion: 1, skippedAll: true, tours: {}}));
  });
  await page.emulateMedia({colorScheme: 'light', reducedMotion: 'reduce'});
  async function api(method, path, expected, data) {
    const response = await page.request.fetch(origin + '/api/v1' + path, {method, data, timeout: 30000});
    if (response.status() !== expected) throw new Error(method + ' ' + path + ' HTTP ' + response.status() + ' ' + await response.text());
    return response.json();
  }
  const board = await api('POST', '/boards', 201, {name: boardName});
  async function openSpec(title, width) {
    await page.goto(origin + '/', {waitUntil: 'domcontentloaded'});
    const selected = button(page, boardName);
    const show = button(page, 'Show sidebar');
    await selected.or(show).first().waitFor(visible);
    if (await show.isVisible()) await show.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, {exact: true}).waitFor(visible);
    const hide = button(page, 'Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await button(page, 'Specs').press('Enter');
    const item = button(page, title);
    if (await item.waitFor({state: 'visible', timeout: 2400}).then(() => true, () => false)) {
      await item.press('Enter');
    } else {
      await page.getByRole('heading', {name: title, exact: true}).click({timeout: 8000});
    }
    const dialog = page.getByRole('dialog', {name: title, exact: true});
    await dialog.waitFor(visible);
    return dialog;
  }
  for (const [device, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({width, height});
    const title = 'Verification methods ' + device;
    const scenarioId = 'ts_note_' + device;
    const spec = await api('POST', '/boards/' + board.id + '/specs', 201, {
      title, delivery_context: 'greenfield',
      functional_requirements: [{id: 'fr_retrieve', title: 'Retrieve the stored note', text: 'The note is readable by identifier.'}],
      test_scenarios: [{id: scenarioId, title: scenarioTitle, given: 'A persisted note', when: 'Reopening it', then: 'The saved content is visible'}],
    });
    const path = '/specs/' + spec.id;
    const initial = await api('GET', path, 200);
    let panel = await openSpec(title, width);
    const requirements = panel.getByRole('tab', {name: 'Requirements & Decisions', exact: true});
    if (await requirements.count()) await requirements.press('Enter');
    await panel.getByRole('tab', {name: /^Decisions/}).press('Enter');
    const add = button(panel, 'Add Decision').and(panel.locator('button:enabled'));
    await add.waitFor(visible);
    await add.click();
    const legend = panel.getByText('How will this decision be verified?', {exact: true});
    const field = legend.locator('xpath=parent::fieldset');
    await field.waitFor(visible);
    await panel.getByPlaceholder(/^Decision title/).fill(decisionTitle);
    await panel.getByPlaceholder(/^Rationale/).fill('Preserve the exact stored note after restart.');
    await field.getByLabel('Verification obligations', {exact: true}).selectOption('fr:fr_retrieve');
    await field.getByRole('checkbox', {name: 'Inspect an observable condition', exact: true}).press('Space');
    await field.getByRole('textbox', {name: 'Expected condition', exact: true}).fill(condition);
    await field.getByText('Both paths must be satisfied.', {exact: true}).waitFor(visible);
    await add.waitFor(visible);
    await add.press('Enter');
    await field.waitFor({state: 'hidden', timeout: 13000});
    await panel.getByText(decisionTitle, {exact: true}).waitFor(visible);
    const withDecision = await api('GET', path, 200);
    if (withDecision.version !== initial.version + 1) throw new Error('The Decision did not create exactly one revision');

    panel = await openSpec(title, width);
    const tests = panel.getByRole('tab', {name: 'Tests & Verifications', exact: true});
    if (await tests.count()) await tests.press('Enter');
    await panel.getByRole('tab', {name: /^Tests(?: [0-9]+)?$/}).press('Enter');
    if (edition === 'baseline') await panel.getByText(scenarioTitle, {exact: true}).click({timeout: 10000});
    else await panel.getByRole('button', {name: /^Verify stored note/}).press('Enter');
    const method = panel.getByRole('combobox', {name: /^Verification method /});
    await method.waitFor(visible);
    if (await method.inputValue() !== '') throw new Error('Fixture unexpectedly already has a method');
    const saveMethod = button(panel, 'Save verification method').and(panel.locator('button:enabled'));
    await saveMethod.waitFor(visible);
    await method.selectOption('inspection');
    await saveMethod.press('Enter');
    await button(panel, 'Reload saved method').waitFor(visible);
    const saved = await api('GET', path, 200);
    const [decision] = saved.decisions;
    const [scenario] = saved.test_scenarios;
    const verification = decision.verification;
    const scope = verification.inspection.scope_refs[0];
    const detailPath = '/api/v1' + path + '/structured-entities/decision';
    const methodPath = '/api/v1/boards/' + board.id + path + '/scenarios/' + scenarioId + '/verification-method';
    const writes = wire.filter(row => row.path === detailPath || row.path === methodPath);
    if (saved.version !== withDecision.version + 1 || saved.status !== 'draft' ||
        saved.decisions.length !== 1 || saved.test_scenarios.length !== 1 ||
        decision.title !== decisionTitle || decision.status !== 'active' ||
        verification.obligation_refs.join(',') !== 'fr:fr_retrieve' ||
        verification.inspection.condition !== condition ||
        verification.inspection.scope_refs.length !== 1 || scope.kind !== 'spec' || scope.id !== spec.id ||
        scenario.id !== scenarioId || scenario.verification_method !== 'inspection' ||
        writes.length !== 2 || writes[0].path !== detailPath || writes[1].path !== methodPath ||
        writes[0].method !== 'POST' || writes[1].method !== 'PATCH' || writes.some(row => row.status !== 200)) {
      throw new Error('Unexpected installed save result ' + JSON.stringify({version: saved.version, decision, scenario, writes}));
    }
    results[device] = {
      spec_id: spec.id, viewport: [width, height],
      versions: [initial.version, withDecision.version, saved.version], writes,
      state: {status: saved.status, version: saved.version,
              decision: {title: decision.title, status: decision.status, verification},
              scenario: {id: scenario.id, verification_method: scenario.verification_method, status: scenario.status}},
    };
  }
  if (wire.length !== 4) throw new Error('Unexpected side writes ' + JSON.stringify(wire));
  return results;
}