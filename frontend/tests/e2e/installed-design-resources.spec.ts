import { expect, test, type APIResponse, type Page, type Response } from '@playwright/test';

const enabled = process.env.PULSE_INSTALLED_DESIGN_RESOURCES_TEST === '1';
const mixedEditor = process.env.PULSE_R5_EXPECT_MIXED_EDITOR === '1';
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
