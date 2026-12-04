import { readFile, writeFile } from 'node:fs/promises';
import { expect, test, type APIResponse, type Locator, type Page } from '@playwright/test';

const api = '/api/v1';
const globalTitle = 'Recovery guidance';
const revisedTitle = 'Recovery guidance clarified';
const inlineTitle = 'Local recovery precedence';
const originalContent = 'Record the recovery point before retrying.';
const revisedContent = 'Record the recovery point and the result of the retry.';
const inlineContent = 'Use the recovery point specified for this board.';
const defaultBoardName = 'Guideline default comparison';
const retiredTitle = 'Retire this sample guidance';

type Fixture = {
  board: string; defaultBoard: string; unlinkedBoard: string; unlinkStatus: 204 | 409;
  global: string; inline: string; originalRevision: string; retired: string; retiredRevision: string;
};

async function json(response: APIResponse, status = 200) {
  const text = await response.text();
  expect(response.status(), `${response.url()}: ${text.slice(0, 550)}`).toBe(status);
  return JSON.parse(text);
}

async function openGuidelines(page: Page) {
  await page.getByRole('banner').getByRole('button').filter({ has: page.locator('svg.lucide-menu') }).click();
  await page.getByTestId('menu-guidelines').click();
  return page.getByRole('dialog', { name: 'Guidelines', exact: true });
}

async function selectBoard(page: Page, name: string) {
  await page.getByRole('button', { name, exact: true }).click();
  await expect(page.getByRole('banner').getByText(`/ ${name}`, { exact: true })).toBeVisible();
}

async function boardGuidelines(page: Page, board: string) {
  return json(await page.request.get(`${api}/boards/${board}/guidelines`));
}

async function fillGuideline(panel: Locator, title: string, content: string) {
  await panel.getByPlaceholder('Guideline title').fill(title);
  await panel.getByPlaceholder('Content (Markdown supported)').fill(content);
  await panel.getByPlaceholder('Tags (comma-separated)').fill('recovery, parity');
}

async function readFixture(page: Page, fixture: Fixture) {
  const original = await boardGuidelines(page, fixture.board);
  const inherited = await boardGuidelines(page, fixture.defaultBoard);
  const unlinked = await boardGuidelines(page, fixture.unlinkedBoard);
  expect(original.map((item: { id: string }) => item.id)).toEqual([fixture.inline, fixture.global]);
  expect(inherited.map((item: { id: string }) => item.id)).toEqual([fixture.global]);
  if (fixture.unlinkStatus === 204) {
    expect(unlinked).toEqual([]);
  } else {
    expect(unlinked).toHaveLength(1);
    expect(unlinked[0]).toMatchObject({
      source_kind: 'default_materialization',
      guideline: { id: fixture.global, version: 1, revision_id: fixture.originalRevision },
    });
  }
  expect(original[0]).toMatchObject({
    scope: 'inline', priority: 0, source_kind: 'native',
    guideline: { title: inlineTitle, content: inlineContent, version: 1 },
  });
  expect(original[1]).toMatchObject({
    scope: 'global', priority: 1, source_kind: 'native',
    guideline: { title: revisedTitle, content: revisedContent, version: 2, semantic_version: '1.0.1' },
  });
  expect(inherited[0]).toMatchObject({
    scope: 'global', source_kind: 'default_materialization',
    guideline: { title: globalTitle, content: originalContent, version: 1, revision_id: fixture.originalRevision },
  });
  const revisions = `${api}/boards/${fixture.board}/guidelines/${fixture.global}/revisions`;
  const catalog = await json(await page.request.get(`${api}/guidelines/${fixture.global}`));
  expect(catalog).toMatchObject({ title: revisedTitle, content: revisedContent });
  const authority = await json(await page.request.get(`${revisions}/${fixture.originalRevision}`));
  expect(authority.revision).toMatchObject({ content: originalContent, revision_number: 1 });
  const retired = await json(await page.request.get(`${api}/boards/${fixture.board}/guidelines/${fixture.retired}/revisions/${fixture.retiredRevision}`));
  expect(retired.retirement?.status).toBe('retired');
  const normalize = (items: typeof original) => items.map((item: typeof original[number]) => ({
    priority: item.priority, scope: item.scope, source: item.source_kind,
    enforce: item.enforcement, binding: item.binding_revision,
    title: item.guideline.title, version: item.guideline.version,
    semver: item.guideline.semantic_version, tags: item.guideline.tags, body: item.guideline.content,
  }));
  return { original: normalize(original), inherited: normalize(inherited),
    oldRevisionBody: authority.revision.content, retired: retired.retirement.status,
    unlinkStatus: fixture.unlinkStatus, unlinkedCount: unlinked.length };
}

test.beforeEach(async ({ page }) => {
  test.skip(process.env.PULSE_INSTALLED_GUIDELINES !== '1', 'Requires a disposable Guidelines runtime');
  page.setDefaultTimeout(20_000);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
});

test('installed Guidelines preserve the catalog and board adoption workflow', async ({ page }, info) => {
  test.skip(Boolean(process.env.PULSE_GUIDELINE_STATE), 'Use the persisted fixture on restart');
  test.setTimeout(120_000);
  const boards = await json(await page.request.get(`${api}/boards`));
  const board: string = boards.find((entry: { name: string }) => entry.name === 'My Board').id;
  await page.goto('/?accept_terms=1');
  await selectBoard(page, 'My Board');
  const panel = await openGuidelines(page);
  await panel.getByRole('button', { name: /^Board Guidelines/ }).click();

  await panel.getByRole('button', { name: 'Create Inline', exact: true }).click();
  await fillGuideline(panel, inlineTitle, inlineContent);
  await panel.getByRole('button', { name: 'Create Inline', exact: true }).last().click();
  await expect(panel.getByRole('heading', { name: inlineTitle, exact: true })).toBeVisible();
  const [inline] = await boardGuidelines(page, board);
  expect(inline.scope).toBe('inline');

  await panel.getByRole('button', { name: /^Global Catalog/ }).click();
  await panel.getByRole('button', { name: 'New Global Guideline', exact: true }).click();
  await fillGuideline(panel, globalTitle, originalContent);
  await panel.getByRole('button', { name: 'Create Global', exact: true }).click();
  await expect(panel.getByText(globalTitle, { exact: true })).toBeVisible();
  await expect(panel.getByText(inlineTitle, { exact: true })).toHaveCount(0);
  const byTag = await json(await page.request.get(`${api}/guidelines`, { params: { tag: 'parity' } }));
  const global = byTag.find((item: { title: string }) => item.title === globalTitle);
  expect(global).toMatchObject({ scope: 'global', tags: ['parity', 'recovery'] });

  const setDefault = panel.getByTestId(`guideline-set-default-${global.id}`);
  await setDefault.click();
  await panel.getByTestId('guideline-default-save').click();
  await expect(panel.getByTestId('guideline-default-draft')).toHaveCount(0);
  const inherited = await json(await page.request.post(`${api}/boards`, { data: { name: defaultBoardName } }), 201);
  const unlinked = await json(await page.request.post(`${api}/boards`, { data: { name: 'Guideline unlink comparison' } }), 201);
  expect((await boardGuidelines(page, board)).map((item: { id: string }) => item.id)).toEqual([inline.id]);
  const [defaultBinding] = await boardGuidelines(page, inherited.id);
  expect(defaultBinding).toMatchObject({
    source_kind: 'default_materialization', guideline: { id: global.id, version: 1 },
  });

  async function applyBoardGuideline(dialog: Locator) {
    const adopt = dialog.getByTestId('guideline-impact-adopt');
    await expect(adopt).toBeEnabled();
    await adopt.click();
    await expect(dialog).toHaveCount(0);
  }

  await panel.getByTestId(`guideline-adopt-board-${global.id}`).click();
  await applyBoardGuideline(page.getByRole('dialog', { name: /^Add Recovery guidance to this board/ }));
  await panel.getByRole('button', { name: /^Board Guidelines/ }).click();
  const row = panel.getByTestId(`guideline-expand-${global.id}`);
  await expect(row).toContainText('On board v1.0.0');
  await row.click();
  await panel.getByRole('button', { name: 'Edit guideline', exact: true }).click();
  const editor = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'New revision' }) });
  await editor.getByLabel('Title', { exact: true }).fill(revisedTitle);
  await editor.getByRole('textbox', { name: 'Guideline body', exact: true }).fill(revisedContent);
  await editor.getByTestId('create-guideline-revision').click();
  await expect(editor.getByTestId('guideline-revision-history')).toContainText('1.0.1');
  await editor.getByRole('button', { name: 'Close revision editor', exact: true }).click();
  await expect(row).toContainText('On board v1.0.0');
  await expect(row).toContainText('Latest v1.0.1');
  expect((await boardGuidelines(page, inherited.id))[0].guideline.version).toBe(1);
  await panel.getByTestId(`guideline-review-adoption-${global.id}`).click();
  await applyBoardGuideline(page.getByRole('dialog', { name: /^Review .* update/ }));
  await expect(row).toContainText('On board v1.0.1');
  await expect(panel.getByTestId(`guideline-priority-${inline.id}`)).toHaveText('p0');
  await expect(panel.getByTestId(`guideline-priority-${global.id}`)).toHaveText('p1');
  await panel.screenshot({ path: info.outputPath('guideline-board.png') });

  await panel.getByRole('button', { name: 'Close guidelines', exact: true }).click();
  await page.reload();
  await selectBoard(page, 'Guideline unlink comparison');
  const comparison = await openGuidelines(page);
  await comparison.getByRole('button', { name: /^Board Guidelines/ }).click();
  await comparison.getByTestId(`guideline-expand-${global.id}`).click();
  const unlinkStatus = process.env.PULSE_GUIDELINE_BASELINE === '1' ? 409 : 204;
  const deletion = page.waitForResponse(response => response.request().method() === 'DELETE'
    && new URL(response.url()).pathname === `${api}/boards/${unlinked.id}/guidelines/${global.id}`);
  page.once('dialog', dialog => dialog.accept());
  await comparison.getByRole('button', { name: 'Remove from board', exact: true }).click();
  const unlink = await deletion;
  expect(unlink.status()).toBe(unlinkStatus);
  if (unlinkStatus === 204) {
    await expect(comparison.getByTestId(`guideline-expand-${global.id}`)).toHaveCount(0);
  } else {
    expect((await unlink.json()).details.reason_code).toBe('guideline_unlink_binding_append_conflict');
  }

  const spare = await json(await page.request.post(`${api}/guidelines`, {
    data: { title: retiredTitle, content: 'Temporary example used to check retained history.' },
  }), 201);
  const candidates = await json(await page.request.get(`${api}/guidelines/default-candidates`));
  const spareCandidate = candidates.candidates.find((candidate: { guideline_id: string }) => candidate.guideline_id === spare.id);
  const retired = await json(await page.request.post(`${api}/boards/${board}/guidelines/${spare.id}/retire`, {
    data: { retirement_id: 'parity-retirement', idempotency_key: 'parity-retirement',
      reason: 'Keep the immutable record when the sample retires.' },
  }));
  expect(retired.retirement.status).toBe('retired');
  const fixture: Fixture = {
    board, defaultBoard: inherited.id, unlinkedBoard: unlinked.id, unlinkStatus, global: global.id,
    inline: inline.id, originalRevision: defaultBinding.guideline.revision_id, retired: spare.id,
    retiredRevision: spareCandidate.head_revision.revision_id,
  };
  const evidence = await readFixture(page, fixture);
  await writeFile(info.outputPath('guidelines-state.json'), JSON.stringify(fixture));
  await writeFile(info.outputPath('guidelines-evidence.json'), JSON.stringify(evidence, null, 2));
});

test('restarted Guidelines retain precedence, the pinned default and history', async ({ page }, info) => {
  const fixturePath = process.env.PULSE_GUIDELINE_STATE;
  test.skip(!fixturePath, 'Requires the fixture from the installed browser run');
  const fixture = JSON.parse(await readFile(fixturePath!, 'utf8')) as Fixture;
  const evidence = await readFixture(page, fixture);
  await page.goto('/?accept_terms=1');
  await selectBoard(page, defaultBoardName);
  const panel = await openGuidelines(page);
  await panel.getByRole('button', { name: /^Board Guidelines/ }).click();
  await expect(panel.getByTestId(`guideline-expand-${fixture.global}`)).toContainText('On board v1.0.0');
  await expect(panel.getByTestId(`guideline-expand-${fixture.inline}`)).toHaveCount(0);
  await panel.screenshot({ path: info.outputPath('guideline-default.png') });
  await writeFile(info.outputPath('guidelines-evidence.json'), JSON.stringify(evidence, null, 2));
});

for (const theme of ['light', 'dark'] as const) {
  test(`installed Guidelines controls fit at narrow widths in ${theme} mode`, async ({ page }, info) => {
    test.setTimeout(95_000);
    await page.emulateMedia({ colorScheme: theme });
    await page.goto('/?accept_terms=1', { waitUntil: 'domcontentloaded', timeout: 45_000 });
    await selectBoard(page, 'My Board');
    const panel = await openGuidelines(page);
    const close = panel.getByRole('button', { name: 'Close guidelines', exact: true });
    const search = panel.getByPlaceholder('Search...');
    const global = panel.getByRole('button', { name: /^Global Catalog/ });
    const board = panel.getByRole('button', { name: /^Board Guidelines/ });
    const waivers = panel.getByRole('button', { name: 'Waivers', exact: true });
    const capture = (name: string) => panel.screenshot({
      path: info.outputPath(name),
      animations: 'disabled',
      style: 'article:has(button[aria-label="Dismiss notification"]) { visibility: hidden; }',
    });
    const controls = {
      title: panel.getByRole('heading', { name: 'Guidelines', exact: true }),
      export: panel.getByRole('button', { name: 'Export v3', exact: true }),
      import: panel.getByRole('button', { name: 'Import v3', exact: true }),
      policy: panel.getByTestId('guidelines-contextual-help'),
      examples: panel.getByRole('button', { name: 'Examples', exact: true }),
      close,
      global,
      board,
      waivers,
      template: panel.getByText('Default template', { exact: true }),
      create: panel.getByRole('button', { name: 'New Global Guideline', exact: true }),
      search,
    };
    await expect(panel.getByText('No global guidelines yet', { exact: true })).toBeVisible();
    await expect(close).toBeFocused();
    const layout = [];
    for (const width of [1440, 768, 390, 320]) {
      await page.setViewportSize({ width, height: width >= 768 ? 1000 : 720 });
      const bounds = await panel.boundingBox();
      expect(bounds).not.toBeNull();
      const boxes = await Promise.all(Object.entries(controls).map(async ([name, control]) => {
        const box = await control.boundingBox();
        expect(box, name).not.toBeNull();
        const fits = box!.x >= bounds!.x && box!.x + box!.width <= bounds!.x + bounds!.width + 1;
        expect.soft(fits, `${name} fits in Guidelines at ${width}px`).toBe(true);
        return [name, { ...box, fits }];
      }));
      layout.push({ width, dialog: bounds, controls: Object.fromEntries(boxes) });
      await capture(`guidelines-${width}.png`);
    }
    await writeFile(info.outputPath('guidelines-layout.json'), JSON.stringify(layout, null, 2));
    expect(test.info().errors, 'Guidelines layout has no clipped controls').toHaveLength(0);

    await expect(search).toHaveAccessibleName('Search global guidelines');
    await close.focus();
    for (const control of [global, board, waivers, controls.create, search]) {
      await page.keyboard.press('Tab');
      await expect(control).toBeFocused();
      await expect(control).toBeInViewport({ ratio: 1 });
    }
    await page.keyboard.type('unmatched example');
    await expect(panel.getByText('No matching guidelines', { exact: true })).toBeVisible();
    await search.fill('');
    await expect(panel.getByText('No global guidelines yet', { exact: true })).toBeVisible();
    await board.press('Enter');
    await expect(board).toHaveAttribute('aria-pressed', 'true');
    await expect(panel.getByText('No guidelines on this board', { exact: true })).toBeVisible();
    await expect(panel.getByRole('button', { name: 'Create Inline', exact: true })).toBeVisible();
    await capture('guidelines-board-320.png');
    await waivers.press('Enter');
    await expect(waivers).toHaveAttribute('aria-pressed', 'true');
    await expect(panel.getByText('No semantic metric waiver has been requested on this board.', { exact: true }))
      .toBeVisible();
    await capture('guidelines-waivers-320.png');
    await page.keyboard.press('Escape');
    await expect(panel).toBeHidden();
  });
}
