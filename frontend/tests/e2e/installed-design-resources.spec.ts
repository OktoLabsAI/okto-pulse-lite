import { expect, test, type APIResponse, type Page, type Response } from '@playwright/test';

const enabled = process.env.PULSE_INSTALLED_DESIGN_RESOURCES_TEST === '1';
const mixedEditor = process.env.PULSE_R5_EXPECT_MIXED_EDITOR === '1';
const narrowCatalog = process.env.PULSE_R5_EXPECT_NARROW_DESIGN_SYSTEM === '1';
const taggedMockupOriginLoss = process.env.PULSE_R5_EXPECT_TAGGED_MOCKUP_ORIGIN_LOSS === '1';
const label = process.env.PULSE_R5_RESOURCE_CASE || 'Resource fixture';
const exact = { exact: true } as const;
const firstPayload = {
  tokens: { colors: { accent: '#176f63' }, spacing: { compact: '8px' } },
  components: { toolbar: { gap: 'spacing.compact' } },
};
const secondPayload = {
  ...firstPayload,
  tokens: { ...firstPayload.tokens, colors: { accent: '#205492' } },
};

async function json(response: Response | APIResponse, status = 200) {
  const text = await response.text();
  expect(response.status(), text.slice(0, 1000)).toBe(status);
  return JSON.parse(text);
}

function responseFor(page: Page, method: string, path: string) {
  return page.waitForResponse(response =>
    response.request().method() === method && new URL(response.url()).pathname === path,
  );
}

async function openCatalog(page: Page) {
  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', ...exact }).click();
  await page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') }).click();
  await page.getByRole('button', { name: 'Design System', ...exact }).press('Enter');
  const panel = page.getByTestId('design-system-panel');
  await expect(panel).toBeVisible();
  return panel;
}

async function openResourceTabs(page: Page, spec: string) {
  await page.getByRole('button', { name: 'Specs', ...exact }).click();
  await page.getByRole('heading', { name: spec, ...exact }).click();
  const detail = page.getByRole('dialog', { name: spec, ...exact });
  await detail.getByRole('tab', { name: /^Resources/ }).click();
  await detail.getByRole('tab', { name: /^Mockups/ }).click();
  return detail;
}

test.beforeEach(async ({ page }) => {
  test.skip(!enabled, 'Requires fresh SQLite homes served by the tagged runtime or an installed wheel');
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({ schemaVersion: 1,
      updatedAt: new Date().toISOString(), skippedAll: true, skippedAllAt: new Date().toISOString(), tours: {} }));
  });
});

test('native design system and mockup preserve version, scope, editing and preview', async ({ page }, info) => {
  test.setTimeout(120_000);
  const boards = await json(await page.request.get('/api/v1/boards'));
  const starter = boards.find((board: { name: string }) => board.name === 'My Board');
  expect(starter).toBeDefined();
  const board = `/api/v1/boards/${starter.id}`;
  const catalog = '/api/v1/design-systems';
  await json(await page.request.patch(board, { data: { settings: { design_system_gate_mode: 'blocking' } } }));
  const spec = await json(await page.request.post(`${board}/specs`, {
    data: { title: `${label} Spec`, delivery_context: 'greenfield' },
  }), 201);
  const specPath = `/api/v1/specs/${spec.id}`;
  const panel = await openCatalog(page);
  const desktopViewport = page.viewportSize()!;
  if (narrowCatalog) await page.setViewportSize({ width: 320, height: 844 });
  await panel.getByRole('button', { name: 'New design system', ...exact }).click();
  await panel.getByTestId('dsp-new-title').fill(`${label} Design System`);
  await panel.getByTestId('dsp-new-content').fill(JSON.stringify(firstPayload, null, 2));
  const create = responseFor(page, 'POST', catalog);
  await panel.getByTestId('dsp-create-global').click();
  const system = await json(await create);
  const systemPath = `${catalog}/${system.id}`;
  expect(system).toMatchObject({ scope: 'global', version: 1, payload: firstPayload });

  await panel.getByTestId(`dsp-set-default-${system.id}`).click();
  await expect(panel.getByTestId(`dsp-default-${system.id}`)).toBeVisible();
  const secondBoard = await json(await page.request.post('/api/v1/boards', {
    data: { name: `${label} Default Snapshot` },
  }), 201);
  const secondBoardPath = `/api/v1/boards/${secondBoard.id}`;
  await panel.getByTestId(`dsp-link-${system.id}`).click();
  await expect(panel.getByTestId(`dsp-linked-${system.id}`)).toBeVisible();

  await panel.getByTestId(`dsp-edit-${system.id}`).click();
  await expect(panel.getByTestId('dsp-new-content')).toHaveValue(JSON.stringify(firstPayload, null, 2));
  await panel.getByTestId('dsp-new-content').fill(JSON.stringify(secondPayload, null, 2));
  const edit = responseFor(page, 'PATCH', systemPath);
  await panel.getByTestId('dsp-save-edit').click();
  expect(await json(await edit)).toMatchObject({ version: 2, payload: secondPayload });
  expect((await json(await page.request.get(`${board}/design-system`))).effective).toMatchObject({
    source: 'board_link', design_system_id: system.id, version: 1,
  });
  expect((await json(await page.request.get(`${secondBoardPath}/design-system`))).effective).toMatchObject({
    source: 'board_link', design_system_id: system.id, version: 1,
    catalog_version: 2, version_is_current: false,
  });
  expect((await page.request.delete(`${secondBoardPath}/design-system`)).status()).toBe(204);
  expect((await json(await page.request.get(`${secondBoardPath}/design-system`))).effective).toMatchObject({
    source: 'default_snapshot', design_system_id: system.id, version: 1,
  });
  await panel.getByTestId(`dsp-unlink-${system.id}`).click();
  await panel.getByTestId(`dsp-link-${system.id}`).click();
  await expect(panel.getByTestId(`dsp-linked-${system.id}`)).toBeVisible();
  expect((await json(await page.request.get(`${board}/design-system`))).effective).toMatchObject({
    source: 'board_link', design_system_id: system.id, version: 2,
  });

  if (narrowCatalog) {
    const global = panel.getByTestId(`dsp-global-${system.id}`);
    await expect.poll(() => global.getByRole('button').evaluateAll(buttons =>
      buttons.every(button => {
        const { left, right, width } = button.getBoundingClientRect();
        return width > 0 && left >= 0 && right <= window.innerWidth;
      }),
    )).toBe(true);
    await global.scrollIntoViewIfNeeded();
    await page.screenshot({ path: info.outputPath('design-system-mobile-catalog.png'), animations: 'disabled' });
  }
  await panel.getByTestId('dsp-tab-board').click();
  await panel.getByRole('button', { name: 'Create Inline', ...exact }).click();
  await panel.getByTestId('dsp-new-title').fill(`${label} Inline`);
  await panel.getByTestId('dsp-new-content').fill('Board-only instructions.');
  const createInline = responseFor(page, 'POST', catalog);
  await panel.getByTestId('dsp-create-inline').click();
  const inline = await json(await createInline);
  expect(inline).toMatchObject({ board_id: starter.id, scope: 'inline', payload: { content: 'Board-only instructions.' } });
  await expect(panel.getByTestId(`dsp-inline-${inline.id}`)).toBeVisible();
  const otherInlines = await json(await page.request.get(`${catalog}?scope=inline&board_id=${secondBoard.id}`));
  expect(otherInlines.items).toEqual([]);
  await expect(panel.getByTestId('dsp-effective')).toContainText('board_link · v2 · blocking');
  await page.screenshot({ path: info.outputPath('design-system.png'), animations: 'disabled' });
  page.once('dialog', dialog => dialog.accept());
  await panel.getByTestId(`dsp-delete-${inline.id}`).click();
  await expect(panel.getByTestId(`dsp-inline-${inline.id}`)).toHaveCount(0);
  await panel.getByRole('button', { name: 'Close Design System' }).click();
  if (narrowCatalog) await page.setViewportSize(desktopViewport);

  const detail = await openResourceTabs(page, spec.title);
  await detail.getByRole('button', { name: 'Add Mockup', ...exact }).click();
  const title = `${label} Checkout`;
  const html = `<main class="rounded-lg p-4"><h1 style="color: ${secondPayload.tokens.colors.accent}" onclick="">Checkout</h1><script type="text/plain">inert fixture</script></main>`;
  await detail.getByPlaceholder('e.g. Login Page').fill(title);
  await detail.getByPlaceholder('Brief description of this screen').fill('Checkout interaction');
  await detail.getByTestId('mockup-ds-ref').fill(system.id);
  await detail.getByTestId('mockup-ds-version').fill('1');
  await detail.getByTestId('mockup-ds-evidence').fill('Checkout heading uses tokens.colors.accent.');
  await detail.locator('textarea').fill(html);
  const stale = responseFor(page, 'PATCH', specPath);
  await detail.getByRole('button', { name: 'Add Mockup', ...exact }).click();
  expect((await stale).status()).toBe(422);
  await expect(detail.getByTestId('mockup-gate-error')).toContainText(/version/i);
  expect((await json(await page.request.get(specPath))).version).toBe(spec.version);

  await detail.getByTestId('mockup-ds-version').fill('2');
  await detail.getByRole('button', { name: 'Preview', ...exact }).click();
  const draftFrame = detail.frameLocator('iframe[title="Mockup preview"]');
  await expect(draftFrame.getByRole('heading', { name: 'Checkout' })).toHaveCSS('color', 'rgb(32, 84, 146)');
  await expect(draftFrame.locator('script[type="text/plain"], [onclick]')).toHaveCount(0);
  const submit = responseFor(page, 'PATCH', specPath);
  await detail.getByRole('button', { name: 'Add Mockup', ...exact }).click();
  const saved = await json(await submit);
  const mockup = saved.screen_mockups.at(-1);
  const ref = { design_system_id: system.id, version: 2 };
  expect(mockup).toMatchObject({ title, design_system_ref: ref, design_system_evidence: 'Checkout heading uses tokens.colors.accent.' });
  await expect(detail.getByTestId('mockup-ds-badge')).toContainText('v2 · evidence ✓');

  const nextHtml = html.replace('>Checkout<', '>Checkout revised<');
  const editedMockup = await json(await page.request.patch(
    `/api/v1/spec/${spec.id}/screen-mockups/${mockup.id}`, { data: { html_content: nextHtml } },
  ));
  expect(editedMockup.design_system_gate).toMatchObject({ outcome: 'pass', expected_design_system_version: 2 });
  const changed = await json(await page.request.get(specPath));
  expect(changed.version).toBeGreaterThan(saved.version);
  expect(changed.screen_mockups[0]).toMatchObject({ id: mockup.id, title, design_system_ref: ref });
  expect(changed.screen_mockups[0].html_content).toContain('Checkout revised');
  expect(changed.screen_mockups[0].html_content).not.toMatch(/<script|onclick/i);

  const effective = await json(await page.request.get(
    `/api/v1/resource-gate/spec/${spec.id}/effective-resources?board_id=${starter.id}&profile=full&resource_type=mockup`,
  ));
  expect(effective.items).toEqual(expect.arrayContaining([expect.objectContaining({
    representative_resource_id: mockup.id,
    body: expect.objectContaining({ design_system_ref: ref }),
  })]));

  await page.reload();
  const boardPicker = page.getByRole('button', { name: 'My Board', ...exact });
  await boardPicker.click();
  const reopened = await openResourceTabs(page, spec.title);
  const preview = reopened.locator(`iframe[title="${title}"]`);
  const frame = preview.contentFrame();
  await expect(frame.getByRole('heading', { name: 'Checkout revised' })).toHaveCSS('color', 'rgb(32, 84, 146)');
  await expect(frame.locator('main')).toHaveClass('rounded-lg p-4');
  await expect(reopened.getByTestId('mockup-ds-badge')).toContainText('v2');
  const removeMockup = reopened.getByTitle('Delete mockup', exact);
  await expect(removeMockup).toBeEnabled();
  await page.screenshot({ path: info.outputPath('mockup-desktop.png'), animations: 'disabled' });
  await reopened.getByTitle('Mobile view', exact).click();
  await expect.poll(async () => (await preview.boundingBox())?.width).toBeLessThanOrEqual(384);
  await page.setViewportSize({ width: 430, height: 932 });
  await expect(frame.getByRole('heading', { name: 'Checkout revised' })).toBeVisible();
  await expect(removeMockup).toBeEnabled();
  await page.screenshot({ path: info.outputPath('mockup-mobile.png'), animations: 'disabled' });

  page.once('dialog', dialog => dialog.accept());
  const deleteMockup = responseFor(page, 'PATCH', specPath);
  await removeMockup.click();
  expect((await json(await deleteMockup)).screen_mockups).toEqual([]);
  await expect(reopened.getByRole('button', { name: 'Add Mockup', ...exact })).toBeVisible();
});

test('native editor round-trips prose together with structured tokens', async ({ page }) => {
  test.skip(!mixedEditor, 'Run this regression against the corrected Lite wheel');
  const payload = { ...secondPayload, content: 'Use the brand accent.' };
  const created = await json(await page.request.post('/api/v1/design-systems', {
    data: { title: `${label} Mixed Payload`, scope: 'global', payload },
  }));
  const path = `/api/v1/design-systems/${created.id}`;
  const panel = await openCatalog(page);
  await panel.getByTestId(`dsp-edit-${created.id}`).click();
  const editor = panel.getByTestId('dsp-new-content');
  await expect(editor).toHaveValue(JSON.stringify(payload, null, 2));
  const edited = { ...payload, content: 'Use the brand accent for active items.' };
  await editor.fill(JSON.stringify(edited, null, 2));
  const save = responseFor(page, 'PATCH', path);
  await panel.getByTestId('dsp-save-edit').click();
  expect(await json(await save)).toMatchObject({ version: 2, payload: edited });
  expect(await json(await page.request.get(`${path}?profile=full`))).toMatchObject({ version: 2, payload: edited });
  page.once('dialog', dialog => dialog.accept());
  const remove = responseFor(page, 'DELETE', path);
  await panel.getByTestId(`dsp-delete-${created.id}`).click();
  expect((await remove).status()).toBe(204);
  expect((await page.request.get(path)).status()).toBe(404);
});

test('native Refinement editing and Card snapshots preserve mockup ancestry', async ({ page }, info) => {
  test.setTimeout(120_000);
  const boards = await json(await page.request.get('/api/v1/boards'));
  const starter = boards.find((board: { name: string }) => board.name === 'My Board');
  expect(starter).toBeDefined();
  const board = `/api/v1/boards/${starter.id}`;
  const urlBoardId = encodeURIComponent(starter.id);
  const system = await json(await page.request.post('/api/v1/design-systems', {
    data: { title: `${label} Ancestry Tokens`, scope: 'global', payload: firstPayload },
  }));
  await json(await page.request.post(`${board}/design-system`, { data: { design_system_id: system.id } }));
  await json(await page.request.patch(board, { data: { settings: {
    require_ideation_ambiguity_gate: false,
    require_refinement_ambiguity_gate: false,
    design_system_gate_mode: 'blocking',
    auto_derive_spec_resources_enabled: true,
    auto_derive_spec_resource_types: ['mockup'],
  } } }));

  const idea = await json(await page.request.post(`${board}/ideations`, { data: {
    title: `${label} Ancestry Idea`,
    description: 'Keep the checkout mockup traceable from discovery through delivery.',
  } }), 201);
  const parentTitle = `${label} Source Preview`;
  const designRef = { design_system_id: system.id, version: system.version };
  const parent = await json(await page.request.post(`/api/v1/ideation/${idea.id}/screen-mockups`, { data: {
    title: parentTitle,
    html_content: '<main class="p-4"><h1>Original checkout</h1></main>',
    design_system_ref: system.id, design_system_version: system.version,
    design_system_evidence: 'Uses the compact spacing token.',
  } }), 201);
  expect(parent.design_system_gate.outcome).toBe('pass');
  await json(await page.request.post(`/api/v1/resource-gate/ideation/${idea.id}/not-applicable?board_id=${urlBoardId}`, {
    data: { resource_type: 'architecture', justification: 'This UI fixture has no architecture diagram.', source_channel: 'ui' },
  }));
  for (const status of ['review', 'approved', 'evaluating', 'done']) {
    expect((await json(await page.request.post(`/api/v1/ideations/${idea.id}/move`, { data: { status } }))).status).toBe(status);
  }
  const refinement = await json(await page.request.post(`/api/v1/ideations/${idea.id}/refinements`, { data: {
    title: `${label} Ancestry Refinement`, ideation_id: idea.id, delivery_context: 'greenfield',
    in_scope: ['Preview the checkout and preserve the source link.'],
  } }), 201);
  const refinementPath = `/api/v1/refinements/${refinement.id}`;
  const copied = refinement.screen_mockups.find((item: { title: string }) => item.title === parentTitle);
  expect(copied).toMatchObject({ design_system_ref: designRef, html_content: parent.screen.html_content });
  expect(copied.id).not.toBe(parent.screen.id);

  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', ...exact }).click();
  await page.getByRole('button', { name: 'Refinements', ...exact }).click();
  await page.getByText(refinement.title, exact).click();
  await page.getByRole('tab', { name: /^Resources/ }).click();
  const panel = page.getByTestId('refinement-resources-panel');
  await expect(panel.frameLocator(`iframe[title="${parentTitle}"]`).getByRole('heading', { name: 'Original checkout' })).toBeVisible();
  await panel.getByRole('button', { name: 'Add', ...exact }).click();
  const localTitle = `${label} Refinement Draft Preview`;
  await panel.getByPlaceholder('e.g. Login Page').fill(localTitle);
  await panel.getByTestId('mockup-ds-ref').fill(system.id);
  await panel.getByTestId('mockup-ds-version').fill(String(system.version));
  await panel.getByTestId('mockup-ds-evidence').fill('Uses the compact spacing token.');
  await panel.locator('textarea').fill('<main><h1>Refinement draft</h1></main>');
  const createPreview = responseFor(page, 'PATCH', refinementPath);
  await panel.getByRole('button', { name: 'Add Mockup', ...exact }).click();
  const savedRefinement = await json(await createPreview);
  const local = savedRefinement.screen_mockups.find((item: { title: string }) => item.title === localTitle);
  expect(local).toMatchObject({ design_system_ref: designRef });
  await expect(panel.frameLocator(`iframe[title="${localTitle}"]`).getByRole('heading', { name: 'Refinement draft' })).toBeVisible();
  await page.screenshot({ path: info.outputPath('refinement-mockups.png'), animations: 'disabled' });
  const revised = '<main class="p-4"><h1 onclick="">Revised checkout</h1><script type="text/plain">inert fixture</script></main>';
  const update = await json(await page.request.patch(`/api/v1/refinement/${refinement.id}/screen-mockups/${copied.id}`, {
    data: { html_content: revised },
  }));
  expect(update.screen).toMatchObject({ id: copied.id, design_system_ref: designRef });
  expect(update.screen.html_content).not.toMatch(/<script|onclick/i);
  expect((await json(await page.request.get(`/api/v1/ideations/${idea.id}`))).screen_mockups[0].html_content)
    .toBe(parent.screen.html_content);

  for (const status of ['review', 'approved', 'done']) {
    expect((await json(await page.request.post(`${refinementPath}/move`, { data: { status } }))).status).toBe(status);
  }
  const derived = await json(await page.request.post(`${refinementPath}/derive-spec`));
  const specPath = `/api/v1/specs/${derived.spec_id}`;
  const spec = await json(await page.request.get(specPath));
  expect(spec.refinement_id).toBe(refinement.id);
  const specMockup = spec.screen_mockups.find((item: { title: string }) => item.title === parentTitle);
  expect(specMockup).toMatchObject({ design_system_ref: designRef, html_content: update.screen.html_content });

  const created = await json(await page.request.post(`${board}/cards`, { data: {
    title: `${label} Ancestry Card`, spec_id: spec.id,
  } }), 201);
  const cardPath = `/api/v1/cards/${created.card.id}`;
  const card = await json(await page.request.get(cardPath));
  expect(card.spec_id).toBe(spec.id);
  expect(card.screen_mockups.find((item: { title: string }) => item.title === parentTitle)).toMatchObject(specMockup);
  type Projection = {
    root_id: string;
    representative_resource_id: string;
    physical_attachments: { source_entity_type: string }[];
  };
  async function mockupProjections(entityType: 'card' | 'spec', entityId: string) {
    const path = `/api/v1/resource-gate/${entityType}/${entityId}/effective-resources?board_id=${urlBoardId}&profile=full&resource_type=mockup`;
    const projections: Projection[] = [];
    let workspace = await json(await page.request.get(path));
    const total = workspace.total_count;
    for (let index = 0; index < total; index += 1) {
      expect(workspace.items).toHaveLength(1);
      projections.push(...workspace.items);
      if (!workspace.next_cursor) break;
      workspace = await json(await page.request.get(`${path}&cursor=${encodeURIComponent(workspace.next_cursor)}`));
    }
    expect(projections).toHaveLength(total);
    expect(workspace.next_cursor).toBeNull();
    return projections;
  }
  const projections = await mockupProjections('card', card.id);
  const projected = projections.find(item => item.representative_resource_id === specMockup.id);
  const root = taggedMockupOriginLoss ? copied.id : parent.screen.id;
  expect(projected).toMatchObject({ root_id: root });
  const ancestry = new Set(projections.filter(item => item.root_id === root)
    .flatMap(item => item.physical_attachments.map(attachment => attachment.source_entity_type)));
  expect([...ancestry].sort()).toEqual(taggedMockupOriginLoss
    ? ['card', 'refinement', 'spec']
    : ['card', 'ideation', 'refinement', 'spec']);

  const denied = await page.request.patch(`/api/v1/card/${card.id}/screen-mockups/${specMockup.id}`, {
    data: { html_content: '<main>Disallowed card edit</main>' },
  });
  expect(denied.status()).toBe(409);
  expect((await json(await page.request.get(cardPath))).screen_mockups).toEqual(card.screen_mockups);

  const currentSpec = await json(await page.request.get(specPath));
  const editedMockups = currentSpec.screen_mockups.map((item: { id: string }) => item.id === specMockup.id
    ? { ...item, html_content: '<main><h1>Spec-only revision</h1></main>' }
    : item);
  const editedSpec = await json(await page.request.patch(specPath, { data: {
    expected_spec_version: currentSpec.version, expected_mockup_snapshot: currentSpec.mockup_snapshot,
    screen_mockups: editedMockups,
  } }));
  expect(editedSpec.screen_mockups).toEqual(editedMockups);
  expect((await mockupProjections('spec', spec.id)).find(item => item.representative_resource_id === specMockup.id))
    .toMatchObject({ root_id: taggedMockupOriginLoss ? specMockup.id : parent.screen.id });
  expect((await json(await page.request.get(cardPath))).screen_mockups).toEqual(card.screen_mockups);

  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', ...exact }).click();
  await page.getByRole('button', { name: 'Tasks', ...exact }).click();
  await page.getByText(card.title, exact).click();
  await page.getByRole('tab', { name: /^Resources/ }).click();
  const cardPanel = page.getByTestId('card-resources-panel');
  await cardPanel.getByRole('button', { name: new RegExp(parentTitle, 'i') }).click();
  const checkout = cardPanel.frameLocator(`iframe[title="${parentTitle}"]`).getByRole('heading', { name: 'Revised checkout' });
  await expect(checkout).toBeVisible();
  await expect(cardPanel.getByTestId('mockup-ds-badge')).toContainText(`v${system.version}`);
  await expect(cardPanel.getByRole('button', { name: /^(Add|Add Mockup)$/ })).toHaveCount(0);
  await expect(cardPanel.getByTitle('Delete mockup', exact)).toHaveCount(0);
  await page.screenshot({ path: info.outputPath('card-mockup-ancestry.png'), animations: 'disabled' });
  await page.setViewportSize({ width: 430, height: 932 });
  await expect(checkout).toBeVisible();
  await page.screenshot({ path: info.outputPath('card-mockup-ancestry-mobile.png'), animations: 'disabled' });
});

test('imported architecture canvas remains pointer-accessible in a narrow Spec', async ({ page }) => {
  test.skip(!mixedEditor, 'Requires the current architecture workspace in Lite');
  test.setTimeout(120_000);

  const boards = await json(await page.request.get('/api/v1/boards'));
  const starter = boards.find((board: { name: string }) => board.name === 'My Board');
  expect(starter).toBeDefined();
  const spec = await json(await page.request.post(`/api/v1/boards/${starter.id}/specs`, {
    data: { title: `${label} Responsive Architecture`, delivery_context: 'greenfield' },
  }), 201);
  const design = await json(await page.request.post(`/api/v1/specs/${spec.id}/architecture`, {
    data: { title: 'Imported container', global_description: 'The application and its local store.' },
  }), 201);
  const architecture = `/api/v1/architecture/${design.id}`;
  await json(await page.request.post(`${architecture}/diagrams/import-excalidraw`, {
    data: {
      title: 'Legacy system layout',
      expected_version: design.version,
      diagram_type: 'container',
      payload: {
        type: 'excalidraw',
        version: 2,
        appState: {},
        files: {},
        elements: [
          { id: 'adapter', type: 'rectangle', x: -360, y: -240, width: 240, height: 100, text: 'Application adapter' },
          { id: 'store', type: 'rectangle', x: -540, y: 24, width: 240, height: 100, text: 'Project store' },
          { id: 'edge', type: 'arrow', sourceElementId: 'adapter', targetElementId: 'store', text: 'Local persistence' },
        ],
      },
    },
  }));
  const readback = `${architecture}?include_payloads=true`;
  const original = await json(await page.request.get(readback));
  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', ...exact }).click();
  const detail = await openResourceTabs(page, spec.title);
  await detail.getByRole('tab', { name: /^Architecture(?: \d+)?$/ }).click();
  await detail.getByRole('button', { name: design.title, ...exact }).click();
  const fullscreen = detail.getByRole('button', { name: 'Fullscreen diagram', ...exact });
  const exit = detail.getByRole('button', { name: 'Exit fullscreen', ...exact });

  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await fullscreen.click();
    const canvas = detail.getByTestId('architecture-canvas');
    await expect.poll(() => canvas.evaluate(element => {
      const bounds = element.getBoundingClientRect();
      return bounds.left >= 16 && bounds.right <= window.innerWidth - 16;
    })).toBe(true);
    await detail.getByRole('button', { name: 'Fit to view', ...exact }).click();
    const node = detail.getByTestId('architecture-element-store');
    await node.dblclick();
    const properties = page.getByRole('dialog', { name: 'Entity details', ...exact });
    await expect(properties.getByRole('heading', { name: 'Project store', ...exact })).toBeVisible();
    await properties.getByRole('button', { name: 'Close', ...exact }).click();
    await exit.click();
    await expect(fullscreen).toBeVisible();
  }

  await page.setViewportSize({ width: 1440, height: 960 });
  await detail.getByRole('button', { name: 'Expand', ...exact }).click();
  await expect.poll(() => fullscreen.evaluate(button => {
    const workspace = button.closest('main')?.parentElement;
    if (!workspace) return [];
    const tracks = getComputedStyle(workspace).gridTemplateColumns.split(' ');
    return [tracks.length, tracks[0], tracks.at(-1)];
  })).toEqual([3, '260px', '320px']);
  expect(await json(await page.request.get(readback))).toEqual(original);
});
