async page => {
  const fixture = {
  "edition": "tagged",
  "origin": "http://127.0.0.1:59824",
  "board_name": "Requirement editor audit",
  "board": "17a4c4eb-b5d8-445a-9ca3-11185218d721",
  "cases": {
    "desktop": {
      "title": "Requirement editors desktop",
      "spec": "14540da7-3878-4bda-b0e9-fd6072df3762",
      "task": "c360e88d-c146-518f-b9e2-754251d33b25",
      "task_title": "Implement note retrieval desktop",
      "initial": {
        "functional_requirements": [],
        "integration_requirements": [],
        "observability_requirements": [],
        "technical_requirements": [],
        "version": 1,
        "status": "draft",
        "edition": 1
      }
    },
    "mobile": {
      "title": "Requirement editors mobile",
      "spec": "12cebcf8-f564-4726-bf0c-5e297d820843",
      "task": "2fda3572-0b8a-5d28-a4c7-ff643784b64d",
      "task_title": "Implement note retrieval mobile",
      "initial": {
        "functional_requirements": [],
        "integration_requirements": [],
        "observability_requirements": [],
        "technical_requirements": [],
        "version": 1,
        "status": "draft",
        "edition": 1
      }
    }
  },
  "values": {
    "fr_title": "Retrieve a saved note",
    "fr_text": "Show the exact note after reopening.",
    "ir_title": "Read the notes endpoint",
    "ir_text": "Return the stored note through the local service.",
    "ir_provider": "Notes service",
    "ir_consumer": "Notes viewer",
    "ir_endpoint": "/fixture/notes/{id}",
    "ir_method": "GET",
    "ir_data": {
      "request": {
        "id": "note-id"
      },
      "response": {
        "text": "stored text"
      }
    },
    "or_title": "Record note retrieval count",
    "or_text": "Count successful note reads in the local service.",
    "or_target": "Notes service",
    "or_metric": "note_reads_total",
    "or_threshold": "Count every successful read",
    "tr_text": "Keep the existing text encoding.",
    "tr_edited": "Keep the existing UTF-8 text encoding."
  },
  "original_stores_used": false
};
  const values = fixture.values;
  const assert = (ok, reason) => { if (!ok) throw new Error(reason); };
  const button = (scope, name) => scope.getByRole('button', {name, exact: typeof name === 'string'});
  const tab = (scope, name) => scope.getByRole('tab', {name, exact: typeof name === 'string'});
  const enabled = locator => locator.and(page.locator('button:enabled'));
  const results = {};
  page.setDefaultTimeout(13000);
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected an isolated loopback fixture');
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({schemaVersion: 1, skippedAll: true, tours: {}}));
  });
  await page.emulateMedia({colorScheme: 'light', reducedMotion: 'reduce'});
  for (const [device, subject] of Object.entries(fixture.cases)) {
    await page.setViewportSize(device === 'desktop' ? {width: 1440, height: 960} : {width: 390, height: 844});
    await page.goto(fixture.origin + '/?accept_terms=1');
    const board = button(page, fixture.board_name);
    const show = button(page, 'Show sidebar');
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.click();
    await board.click();
    const hide = button(page, 'Hide sidebar');
    if (device === 'mobile' && await hide.isVisible()) await hide.click();
    await button(page, 'Specs').first().click();
    await page.getByRole('heading', {name: subject.title, exact: true}).click();
    const modal = page.getByRole('dialog', {name: subject.title, exact: true});
    await tab(modal, 'Requirements & Decisions').click();
    const specPath = '/api/v1/specs/' + subject.spec;
    const getSpec = async () => {
      const response = await page.request.get(fixture.origin + specPath);
      assert(response.ok(), 'Spec read returned ' + response.status());
      return response.json();
    };
    const checkpointKey = 'r5-qa-requirements:' + subject.spec;
    const actions = await page.evaluate(key => JSON.parse(localStorage.getItem(key) || '{}'), checkpointKey);
    async function capture(name, control) {
      await control.scrollIntoViewIfNeeded();
      await page.screenshot({path: device + '-' + name + '.png', animations: 'disabled'});
    }
    async function write(action, kind, control, method = 'POST', entityId = '') {
      const path = specPath + '/structured-entities/' + kind + (entityId ? '/' + entityId : '');
      const [response] = await Promise.all([
        page.waitForResponse(response => response.request().method() === method && new URL(response.url()).pathname === path),
        enabled(control).click(),
      ]);
      assert(response.ok(), action + ' returned ' + response.status());
      const request = response.request().postDataJSON();
      const body = await response.json();
      actions[action] = {method, path, status: response.status(), request, body};
      await page.evaluate(([key, data]) => localStorage.setItem(key, JSON.stringify(data)), [checkpointKey, actions]);
    }
    async function add(collection, addOn, kind, name, start, formSelector, fields, links, submit) {
      await tab(modal, new RegExp('^' + name + '(?: \\d+)?$')).click();
      if (!actions[collection]) {
        await enabled(button(modal, start)).click();
        const form = formSelector();
        for (const [placeholder, value] of fields) await form.getByPlaceholder(placeholder, {exact: typeof placeholder === 'string'}).fill(value);
        for (const label of links) await button(form, label).click();
        const save = button(form, submit);
        await capture(addOn, save);
        await write(collection, kind, save);
      }
      const records = (await getSpec())[kind + 's'];
      assert(records.length === 1, 'Expected exactly one ' + kind);
      return records[0];
    }
    const formWith = placeholder => () => modal.locator('fieldset').filter({has: page.getByPlaceholder(placeholder, {exact: true})});
    await tab(modal, /^Functional(?: \d+)?$/).click();
    if (!actions.functional) {
      await enabled(button(modal, 'Add Functional Requirement')).click();
      const form = modal.getByRole('group', {name: 'New FR', exact: true});
      await form.getByLabel('Title', {exact: true}).fill(values.fr_title);
      await form.getByRole('textbox', {name: 'Content', exact: true}).fill(values.fr_text);
      const save = button(form, 'Save');
      await capture('functional', save);
      await write('functional', 'functional_requirement', save);
    }
    const [fr] = (await getSpec()).functional_requirements;
    assert(fr.title === values.fr_title && fr.text === values.fr_text, 'Saved functional requirement differs');
    const ir = await add('integration', 'integration', 'integration_requirement', 'Integration', 'Add Integration Requirement',
      formWith('Integration requirement title'), [
        ['Integration requirement title', values.ir_title],
        ['Contract, queue, API, stored procedure, event, or file integration expectation', values.ir_text],
        ['Provider', values.ir_provider],
        ['Consumer', values.ir_consumer],
        ['Endpoint, topic, procedure, or file', values.ir_endpoint],
        ['Method/action', values.ir_method],
        [/^Data contract JSON/, JSON.stringify(values.ir_data)],
      ], [/^FR0:/], 'Add IR');
    assert(ir.title === values.ir_title && ir.linked_requirements.includes(fr.id), 'Saved integration link differs');
    const observation = await add('observability', 'observability', 'observability_requirement', 'Observability', 'Add Observability Requirement',
      formWith('Observability requirement title'), [
        ['Observability requirement title', values.or_title],
        ['Dashboard, metric, alert, log, trace, or SLO expectation', values.or_text],
        ['Target component or flow', values.or_target],
        ['Metric/query/dashboard', values.or_metric],
        ['Threshold or SLO', values.or_threshold],
      ], [/^FR0:/, values.ir_title], 'Add OR');
    assert(observation.title === values.or_title && observation.linked_requirements.includes(fr.id) &&
      observation.linked_integration_requirements.includes(ir.id), 'Saved observability links differ');
    const tr = await add('technical', 'technical', 'technical_requirement', 'Technical', 'Add Technical Requirement',
      formWith('Add a technical constraint...'), [['Add a technical constraint...', values.tr_text]], [], 'Add');
    const row = modal.locator('[data-readiness-ref="tr:' + tr.id + '"]');
    await row.waitFor();
    if (!actions['technical-link']) await modal.getByText('TR Task Coverage (0/1)', {exact: true}).waitFor();
    if (!actions['technical-edit']) {
      await enabled(row.getByTitle('Edit', {exact: true})).click();
      await row.locator('fieldset').getByRole('textbox').fill(values.tr_edited);
      const save = button(row, 'Save');
      await capture('technical-edit', save);
      await write('technical-edit', 'technical_requirement', save, 'PATCH', tr.id);
    }
    await row.getByText(values.tr_edited, {exact: true}).waitFor();
    if (!actions['technical-link']) {
      await row.getByTitle('Link task', {exact: true}).click();
      await write('technical-link', 'technical_requirement', button(row, subject.task_title), 'POST', tr.id);
    }
    const request = actions['technical-link'].request;
    assert(request.operation === 'link_task' && request.task_id === subject.task, 'Task link request differs');
    const coverage = modal.getByText('TR Task Coverage (1/1)', {exact: true});
    await coverage.waitFor();
    await capture('technical-linked', row);
    const final = await getSpec();
    assert(final.technical_requirements.length === 1 && final.technical_requirements[0].id === tr.id &&
      final.technical_requirements[0].text === values.tr_edited && final.technical_requirements[0].linked_task_ids.includes(subject.task),
      'Technical requirement identity or Task association changed');
    results[device] = {
      initial_version: subject.initial.version, final_version: final.version, status: final.status, edition: final.edition, writes: actions,
      identities: {functional: fr.id, integration: ir.id, observability: observation.id, technical: tr.id, task: subject.task},
    };
  }
  return {edition: fixture.edition, results};
}

