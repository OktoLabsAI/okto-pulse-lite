import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { expect, test, type APIResponse, type Page } from '@playwright/test';

const api = '/api/v1';
const markdown = '# Recovery steps\n\nUse the saved reference before retrying.';
const fixtureTitle = 'Operations knowledge fixture';
const referenceTitle = 'Operations reference card';
const fileName = 'scope-notes.txt';
const attachmentText = 'Native attachment content for the Operations fixture.\n';

async function json(response: APIResponse, status = 200) {
  const body = await response.text();
  expect(response.status(), `${response.url()}: ${body.slice(0, 500)}`).toBe(status);
  return JSON.parse(body);
}

async function workspace(page: Page, board: string, kind: string, id: string, profile: string) {
  return json(await page.request.get(`${api}/resource-gate/${kind}/${id}/effective-resources`, {
    params: { board_id: board, resource_type: 'knowledge_base', profile },
  }));
}

type FixtureState = {
  board: string; foreignBoard: string; spec: string; kb: string;
  reference: string; snapshot: string; attachment: string; scopeRevision: number;
};

async function openSpecKnowledge(page: Page) {
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByRole('heading', { name: fixtureTitle, exact: true, level: 3 }).click();
  const modal = page.getByRole('dialog', { name: fixtureTitle, exact: true });
  await modal.getByRole('tab', { name: 'Resources', exact: true }).click();
  await modal.getByRole('tab', { name: 'Knowledge', exact: true }).click();
  return modal;
}

async function openCardResources(page: Page, tab: 'Knowledge' | 'Attachments') {
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await page.getByText(referenceTitle, { exact: true }).first().click();
  await page.getByRole('tab', { name: /^Resources(?: \d+)?$/ }).click();
  await page.getByRole('tab', { name: new RegExp(`^${tab}(?: \\d+)?$`) }).click();
}

async function validatePersistedResources(page: Page, fixture: FixtureState) {
  const { board, foreignBoard, spec, kb, reference, snapshot, attachment, scopeRevision } = fixture;
  const source = await json(await page.request.get(`${api}/specs/${spec}/knowledge/${kb}`));
  const hash = createHash('sha256').update(JSON.stringify({
    content: markdown, description: null, id: kb, mime_type: 'text/markdown', title: 'Operations runbook',
  })).digest('hex');
  expect(source).toMatchObject({ id: kb, root_source_kb_id: kb, source_version: 1, content_hash: hash, content: markdown });
  const referenceAssignment = await json(await page.request.get(`${api}/cards/${reference}/knowledge-assignments`));
  expect(referenceAssignment.revision).toBe(scopeRevision);
  const items = [];
  for (const [card, mode] of [[reference, 'reference'], [snapshot, 'snapshot']]) {
    const selection = await json(await page.request.get(`${api}/cards/${card}/knowledge-assignments`));
    expect(selection.assignments).toEqual([
      expect.objectContaining({ root_knowledge_id: kb, mode, state: 'active', stale: false }),
    ]);
    const summary = await workspace(page, board, 'card', card, 'summary');
    expect(summary.items).toHaveLength(1);
    expect(summary.items[0]).toMatchObject({
      root_id: kb, resource_version: '1', attachment_kind: 'inherited_reference', inherited: true,
    });
    expect(summary.items[0].body).toBeUndefined();
    expect(summary.items[0].detail_cursor).toBeTruthy();
    const detail = await workspace(page, board, 'card', card, 'detail');
    expect(detail.items).toHaveLength(1);
    const [item] = detail.items;
    expect(item).toMatchObject({
      root_id: kb, resource_version: '1', stale: false,
      provenance: { source_entity_type: 'spec', source_entity_id: spec, source_content_sha256: hash },
      body: { content: markdown },
    });
    const { resource_version, stale, inherited, attachment_kind, provenance, body } = item;
    items.push({ mode, resource_version, stale, inherited, attachment_kind, source_type: provenance.source_entity_type,
      source_revision: provenance.source_revision, content: body.content });
  }
  expect((await page.request.get(`${api}/resource-gate/card/${reference}/effective-resources`, {
    params: { board_id: foreignBoard },
  })).status()).toBe(404);
  const response = await page.request.get(`${api}/attachments/${board}/${reference}/${attachment}`);
  expect(response.status()).toBe(200);
  expect(await response.text()).toBe(attachmentText);
  expect(response.headers()['content-disposition']).toContain(fileName);
  expect((await page.request.get(`${api}/attachments/${foreignBoard}/${reference}/${attachment}`)).status()).toBe(404);
  return { scopeRevision, items, canonicalDigestVerified: true, attachmentBytes: Buffer.byteLength(attachmentText) };
}

test.beforeEach(async ({ page }) => {
  test.skip(process.env.PULSE_INSTALLED_KNOWLEDGE !== '1', 'Requires a disposable v0.4.3 or R5 runtime');
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
});

test('installed Knowledge and Attachments preserve the native operations', async ({ page }, info) => {
  test.skip(Boolean(process.env.PULSE_KNOWLEDGE_STATE), 'Use the persisted fixture on restart');
  test.setTimeout(120_000);
  const boards = await json(await page.request.get(`${api}/boards`));
  const board: string = boards.find((entry: { name: string }) => entry.name === 'My Board').id;
  const foreign = await json(await page.request.post(`${api}/boards`, { data: { name: 'Knowledge scope comparison' } }), 201);
  const spec = await json(await page.request.post(`${api}/boards/${board}/specs`, {
    data: { title: fixtureTitle, delivery_context: 'greenfield' },
  }), 201);
  const specKnowledge = `${api}/specs/${spec.id}/knowledge`;
  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', exact: true }).click();
  const modal = await openSpecKnowledge(page);

  async function addKnowledge(title: string, content: string) {
    await modal.getByRole('button', { name: 'Add Knowledge', exact: true }).click();
    await modal.getByLabel('Knowledge title').fill(title);
    await modal.getByLabel('Knowledge content').fill(content);
    const pending = page.waitForResponse(response =>
      response.request().method() === 'POST' && new URL(response.url()).pathname === specKnowledge);
    await modal.getByRole('button', { name: 'Add', exact: true }).click();
    return json(await pending, 201);
  }

  const kb = await addKnowledge('Operations runbook', markdown);
  await modal.getByRole('button', { name: /Operations runbook/ }).filter({ has: page.getByText('Operations runbook', { exact: true }) }).click();
  const sourceWorkspace = modal.getByRole('region', { name: 'Knowledge Workspace' });
  await expect(sourceWorkspace.getByRole('heading', { name: 'Recovery steps', exact: true })).toBeVisible();
  await sourceWorkspace.screenshot({ path: info.outputPath('spec-knowledge.png') });
  const disposable = await addKnowledge('Delete this draft', '# Disposable knowledge');
  const deleteResponse = page.waitForResponse(response => response.request().method() === 'DELETE'
    && new URL(response.url()).pathname === `${specKnowledge}/${disposable.id}`);
  page.once('dialog', dialog => dialog.accept());
  await modal.getByRole('button', { name: 'Delete Delete this draft', exact: true }).click();
  expect((await deleteResponse).status()).toBe(204);
  expect((await page.request.get(`${specKnowledge}/${disposable.id}`)).status()).toBe(404);
  const sourceList = await json(await page.request.get(specKnowledge));
  expect(sourceList.map((item: { id: string }) => item.id)).toEqual([kb.id]);
  await modal.getByRole('button', { name: 'Close spec', exact: true }).click();

  const cards = [];
  for (const title of [referenceTitle, 'Operations snapshot card']) {
    const created = await json(await page.request.post(`${api}/boards/${board}/cards`, {
      data: { title, spec_id: spec.id },
    }), 201);
    cards.push(created.card ?? created);
  }
  const [reference, snapshot] = cards;
  const refPath = `${api}/cards/${reference.id}/knowledge-assignments`;
  async function setAssignment(cardId: string, mode: 'reference' | 'snapshot') {
    const route = `${api}/cards/${cardId}/knowledge-assignments`;
    const head = await json(await page.request.get(route));
    const data = {
      knowledge_ids: [kb.id], mode, expected_revision: head.revision,
      idempotency_key: `knowledge-fixture-${mode}`, justification: 'Keep the original operations reference.',
    };
    const assigned = await json(await page.request.put(route, { data }));
    expect(assigned.revision).toBe(head.revision + 1);
    const repeated = await json(await page.request.put(route, { data }));
    expect(repeated).toMatchObject({ operation_id: assigned.operation_id, revision: assigned.revision, replayed: true });
    return assigned;
  }
  const refAssignment = await setAssignment(reference.id, 'reference');
  await setAssignment(snapshot.id, 'snapshot');
  expect((await page.request.put(refPath, { data: {
    knowledge_ids: [kb.id], mode: 'snapshot', expected_revision: refAssignment.revision - 1,
    idempotency_key: 'stale-assignment', justification: 'This edit uses an old assignment revision.',
  } })).status()).toBe(409);

  await openCardResources(page, 'Knowledge');
  const cardWorkspace = page.getByRole('region', { name: 'Knowledge Workspace' });
  await cardWorkspace.getByRole('button', { name: /Operations runbook/ }).filter({ has: page.getByText('Operations runbook', { exact: true }) }).click();
  await expect(cardWorkspace.getByRole('heading', { name: 'Recovery steps', exact: true })).toBeVisible();
  await expect(cardWorkspace.getByText('inherited', { exact: true })).toBeVisible();
  await cardWorkspace.screenshot({ path: info.outputPath('card-knowledge.png') });

  await page.getByRole('tab', { name: /^Attachments(?: \d+)?$/ }).click();
  const attachments = page.getByTestId('card-attachments-panel');
  const attachmentRoute = `${api}/attachments/${board}/${reference.id}`;
  const pendingUpload = page.waitForResponse(response =>
    response.request().method() === 'POST' && new URL(response.url()).pathname === attachmentRoute);
  await attachments.locator('input[type=file]').setInputFiles({
    name: fileName, mimeType: 'text/plain', buffer: Buffer.from(attachmentText),
  });
  const attachment = await json(await pendingUpload, 201);
  await expect(attachments.getByText(fileName, { exact: true })).toBeVisible();
  const download = page.waitForEvent('download');
  await attachments.getByRole('button', { name: `Download ${fileName}`, exact: true }).click();
  const downloaded = await download;
  await downloaded.saveAs(info.outputPath(fileName));
  expect(await readFile(info.outputPath(fileName), 'utf8')).toBe(attachmentText);

  const temporary = await json(await page.request.post(attachmentRoute, { multipart: {
    file: { name: 'temporary.txt', mimeType: 'text/plain', buffer: Buffer.from('To be removed') },
  } }), 201);
  const deleteFile = page.waitForResponse(response => response.request().method() === 'DELETE'
    && new URL(response.url()).pathname === `${attachmentRoute}/${temporary.id}`);
  await attachments.getByText(fileName, { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Close card dialog', exact: true }).click();
  await openCardResources(page, 'Attachments');
  await expect(attachments.getByText('temporary.txt', { exact: true })).toBeVisible();
  page.once('dialog', dialog => dialog.accept());
  await attachments.getByRole('button', { name: 'Delete temporary.txt', exact: true }).click();
  expect((await deleteFile).status()).toBe(204);
  expect((await page.request.get(`${attachmentRoute}/${temporary.id}`)).status()).toBe(404);
  await attachments.screenshot({ path: info.outputPath('card-attachments.png') });

  const fixture: FixtureState = {
    board, foreignBoard: foreign.id, spec: spec.id, kb: kb.id, reference: reference.id,
    snapshot: snapshot.id, attachment: attachment.id, scopeRevision: refAssignment.revision,
  };
  const evidence = await validatePersistedResources(page, fixture);
  await writeFile(info.outputPath('fixture-state.json'), JSON.stringify(fixture));
  await writeFile(info.outputPath('resource-evidence.json'), JSON.stringify(evidence, null, 2));
});

test('restarted runtime retains Knowledge and Attachments', async ({ page }, info) => {
  const fixturePath = process.env.PULSE_KNOWLEDGE_STATE;
  test.skip(!fixturePath, 'Requires the fixture from the installed browser run');
  const fixture = JSON.parse(await readFile(fixturePath!, 'utf8')) as FixtureState;
  const evidence = await validatePersistedResources(page, fixture);
  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', exact: true }).click();
  await openCardResources(page, 'Knowledge');
  const cardWorkspace = page.getByRole('region', { name: 'Knowledge Workspace' });
  await cardWorkspace.getByRole('button', { name: /Operations runbook/ })
    .filter({ has: page.getByText('Operations runbook', { exact: true }) }).click();
  await expect(cardWorkspace.getByRole('heading', { name: 'Recovery steps', exact: true })).toBeVisible();
  await page.getByRole('tab', { name: /^Attachments(?: \d+)?$/ }).click();
  await expect(page.getByTestId('card-attachments-panel').getByText(fileName, { exact: true })).toBeVisible();
  await writeFile(info.outputPath('resource-evidence.json'), JSON.stringify(evidence, null, 2));
});
