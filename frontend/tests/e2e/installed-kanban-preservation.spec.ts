import { readFile, writeFile } from 'node:fs/promises';
import { expect, test, type APIResponse, type Locator, type Page } from '@playwright/test';

const spec = 'progress-fixture-spec';
const bugSpec = 'progress-fixture-regression';
const origin = 'progress-fixture-origin';
const scenario = 'scenario-shared';
const suffix = process.env.PULSE_KANBAN_FIXTURE_RUN ?? '1';
const taskTitle = `Review saved record ${suffix}`;
const editedTitle = `Review confirmed record ${suffix}`;
const testTitle = `Verify saved-record retrieval ${suffix}`;
const bugTitle = `Repair empty search ${suffix}`;
const discardedTitle = `Discard temporary search task ${suffix}`;
const expectedBehavior = 'Search shows the empty-state message.';
const observedBehavior = 'The empty-state message is absent.';

type Fixture = { board: string; task: string; test: string; bug: string; discarded: string };

async function json(response: APIResponse, status = 200) {
  const raw = await response.text();
  expect(response.status(), `${response.url()}: ${raw.slice(0, 550)}`).toBe(status);
  return JSON.parse(raw);
}

async function openBoard(page: Page) {
  await page.goto('/?accept_terms=1');
  await page.getByRole('button', { name: 'My Board', exact: true }).click();
  await expect(page.getByRole('banner').getByText('/ My Board', { exact: true })).toBeVisible();
}

async function openTasks(page: Page) {
  await openBoard(page);
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Add card to Not Started', exact: true })).toBeEnabled();
}

function selectWithOption(container: Locator, option: string) {
  return container.locator(`select:has(option:text-is(${JSON.stringify(option)}))`);
}

async function createCard(page: Page, board: string, type: 'Task' | 'Test' | 'Bug', title: string) {
  await page.getByRole('button', { name: 'Add card to Not Started', exact: true }).click();
  const form = page.getByRole('dialog', { name: 'New Card', exact: true });
  await form.getByRole('button', { name: type, exact: true }).click();
  await selectWithOption(form, 'Select a spec...').selectOption(type === 'Bug' ? bugSpec : spec);
  if (type === 'Test') {
    await form.getByRole('checkbox', { name: 'Read the same record', exact: true }).check();
  }
  if (type === 'Bug') {
    await selectWithOption(form, 'Select origin task...').selectOption(origin);
    await form.getByPlaceholder('What should happen...').fill(expectedBehavior);
    await form.getByPlaceholder('What actually happens...').fill(observedBehavior);
  }
  await form.getByPlaceholder(type === 'Bug' ? 'E.g.: Login returns 500 with uppercase email' : 'E.g.: Implement feature X').fill(title);
  const creation = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === `/api/v1/boards/${board}/cards`);
  await form.getByRole('button', { name: type === 'Bug' ? 'Create Bug' : 'Create Card', exact: true }).click();
  const response = await creation;
  if (!response.ok()) throw new Error(`Card creation returned ${response.status()}: ${(await response.text()).slice(0, 700)}`);
  const { card } = await response.json();
  expect(card).toMatchObject({ title, status: 'not_started', board_id: board });
  await expect(form).toHaveCount(0);
  await expect(page.getByText(title, { exact: true })).toBeVisible();
  return card.id as string;
}

async function openCard(page: Page, title: string) {
  await page.getByText(title, { exact: true }).click();
  const close = page.getByRole('button', { name: 'Close card dialog', exact: true });
  const modal = page.locator('.modal-content').filter({ has: close });
  await expect(modal.getByRole('heading', { name: title, exact: true })).toBeVisible();
  return modal;
}

async function assertRetainedState(page: Page, fixture: Fixture) {
  const [task, testCard, bug, original, dependencies] = await Promise.all([
    page.request.get(`/api/v1/cards/${fixture.task}`).then(response => json(response)),
    page.request.get(`/api/v1/cards/${fixture.test}`).then(response => json(response)),
    page.request.get(`/api/v1/cards/${fixture.bug}`).then(response => json(response)),
    page.request.get(`/api/v1/cards/${origin}`).then(response => json(response)),
    page.request.get(`/api/v1/cards/${fixture.task}/dependencies`).then(response => json(response)),
  ]);
  expect(task).toMatchObject({ title: editedTitle, card_type: 'normal', board_id: fixture.board, spec_id: spec, status: 'not_started' });
  expect(testCard).toMatchObject({ title: testTitle, card_type: 'test', board_id: fixture.board, spec_id: spec, test_scenario_ids: [scenario] });
  expect(bug).toMatchObject({ title: bugTitle, card_type: 'bug', board_id: fixture.board, spec_id: bugSpec,
    origin_task_id: origin, expected_behavior: expectedBehavior, observed_behavior: observedBehavior });
  expect(original.status).toBe('done');
  expect(dependencies).toMatchObject([{ id: fixture.test, title: testTitle, status: 'not_started' }]);
  expect((await page.request.get(`/api/v1/cards/${fixture.discarded}`)).status()).toBe(404);
  return { task: task.card_type, test: testCard.card_type, bug: bug.card_type, taskState: task.status,
    originState: original.status, scenario: testCard.test_scenario_ids[0], dependency: dependencies[0].title,
    expectedBehavior: bug.expected_behavior, observedBehavior: bug.observed_behavior, discardedStatus: 404 };
}

test.beforeEach(async ({ page }) => {
  test.skip(process.env.PULSE_INSTALLED_KANBAN !== '1', 'Requires a disposable board with the paired Card fixture');
  await page.setViewportSize({ width: 1440, height: 960 });
  page.setDefaultTimeout(15_000);
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
});

test('installed Kanban creates, edits, filters and links Tasks, Tests and Bugs', async ({ page }, info) => {
  test.skip(Boolean(process.env.PULSE_KANBAN_STATE), 'Reads the existing fixture after runtime restart');
  test.setTimeout(150_000);
  const boards: { name: string; id: string }[] = await json(await page.request.get('/api/v1/boards'));
  const board = boards.find(({ name }) => name === 'My Board')!.id;
  await openTasks(page);

  const task = await createCard(page, board, 'Task', taskTitle);
  const testCard = await createCard(page, board, 'Test', testTitle);
  const bug = await createCard(page, board, 'Bug', bugTitle);
  const taskModal = await openCard(page, taskTitle);
  const header = taskModal.locator('.modal-header');
  await header.getByText(taskTitle, { exact: true }).click();
  const title = header.getByPlaceholder('Card title');
  await title.fill(editedTitle);
  await title.press('Enter');
  await expect(header.getByRole('heading', { name: editedTitle, exact: true })).toBeVisible();
  await taskModal.getByRole('tab', { name: /^References/ }).click();
  await taskModal.getByRole('tab', { name: /^Dependencies/ }).click();
  const dependencies = taskModal.getByRole('tabpanel', { name: /^Dependencies/ });
  await selectWithOption(dependencies, 'Select a card...').selectOption(testCard);
  await dependencies.getByRole('button', { name: 'Add', exact: true }).click();
  await expect(dependencies.getByText('Depends on:', { exact: true })).toBeVisible();
  await expect(dependencies.getByText(testTitle, { exact: false })).toBeVisible();
  await taskModal.getByRole('button', { name: 'Close card dialog', exact: true }).click();

  const column = page.locator('.kanban-column').filter({ has: page.getByRole('heading', { name: 'Not Started', exact: true }) });
  const toggle = column.getByRole('button', { name: /\d+ test cards/ });
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await expect(column.getByText(testTitle, { exact: true })).toHaveCount(0);
  await expect(column.getByText(bugTitle, { exact: true })).toBeVisible();
  await expect(column.getByText(editedTitle, { exact: true })).toBeVisible();
  await toggle.click();
  await expect(column.getByText(testTitle, { exact: true })).toBeVisible();
  await column.screenshot({ path: info.outputPath('card-types-filter.png') });

  const discarded = await createCard(page, board, 'Task', discardedTitle);
  const toRemove = await openCard(page, discardedTitle);
  page.once('dialog', dialog => dialog.accept());
  const deletion = page.waitForResponse(response => response.request().method() === 'DELETE'
    && new URL(response.url()).pathname === `/api/v1/cards/${discarded}`);
  await toRemove.getByRole('button', { name: 'Delete', exact: true }).click();
  expect((await deletion).status()).toBe(204);
  await expect(column.getByText(discardedTitle, { exact: true })).toHaveCount(0);

  const fixture = { board, task, test: testCard, bug, discarded };
  await writeFile(info.outputPath('kanban-state.json'), JSON.stringify(fixture));
  await writeFile(info.outputPath('kanban-evidence.json'), JSON.stringify(await assertRetainedState(page, fixture), null, 2));
});

test('restarted Kanban keeps the dependency, linked scenario and Bug origin', async ({ page }, info) => {
  const state = process.env.PULSE_KANBAN_STATE;
  test.skip(!state, 'Requires the persisted fixture from the native Kanban run');
  test.setTimeout(90_000);
  const fixture: Fixture = JSON.parse(await readFile(state!, 'utf8'));
  const evidence = await assertRetainedState(page, fixture);
  await openTasks(page);
  const task = await openCard(page, editedTitle);
  await task.getByRole('tab', { name: /^References/ }).click();
  await task.getByRole('tab', { name: /^Dependencies/ }).click();
  await expect(task.getByText(testTitle, { exact: false })).toBeVisible();
  await task.getByRole('button', { name: 'Close card dialog', exact: true }).click();

  const testCard = await openCard(page, testTitle);
  await expect(testCard.getByText('TEST', { exact: true })).toBeVisible();
  await testCard.getByRole('tab', { name: /^Tests/ }).click();
  await expect(testCard.getByText('Read the same record', { exact: true })).toBeVisible();
  await testCard.screenshot({ path: info.outputPath('test-scenario.png') });
  await testCard.getByRole('button', { name: 'Close card dialog', exact: true }).click();

  const bug = await openCard(page, bugTitle);
  await expect(bug.getByText('BUG', { exact: true })).toBeVisible();
  await bug.getByRole('tab', { name: /^References/ }).click();
  await bug.getByRole('tab', { name: 'Lineage', exact: true }).click();
  const lineage = bug.getByTestId('bug-traceability-panel');
  await expect(lineage.getByText('Add record search', { exact: true })).toBeVisible();
  await expect(lineage.getByText('Done', { exact: true })).toBeVisible();
  await lineage.screenshot({ path: info.outputPath('bug-origin.png') });
  await writeFile(info.outputPath('kanban-evidence.json'), JSON.stringify(evidence, null, 2));

  if (process.env.PULSE_STORY_EVIDENCE) {
    const { story, topic, ...before } = JSON.parse(await readFile(process.env.PULSE_STORY_EVIDENCE, 'utf8'));
    const restored = await json(await page.request.get(`/api/v1/stories/${story}`));
    expect(restored).toMatchObject({ topic_id: topic, description: before.description, actor: before.actor,
      goal: before.goal, benefit: before.benefit, archived: false });
    await openBoard(page);
    await page.getByRole('main').getByRole('heading', { name: restored.title, exact: true }).click();
    await expect(page.getByTestId('story-description-field').getByText(before.description, { exact: true })).toBeVisible();
    await writeFile(info.outputPath('story-after-restart.json'), JSON.stringify({ story, topic, ...before }));
  }
});

test('installed Stories create, search, edit, archive and restore through the native UI', async ({ page }, info) => {
  test.skip(Boolean(process.env.PULSE_KANBAN_STATE), 'Authoring runs before the runtime restart');
  test.setTimeout(90_000);
  const boards: { name: string; id: string }[] = await json(await page.request.get('/api/v1/boards'));
  const board = boards.find(({ name }) => name === 'My Board')!.id;
  const stories = `/api/v1/boards/${board}/stories`;
  const storyRun = process.env.PULSE_STORIES_FIXTURE_RUN ?? suffix;
  const topicName = `Story operation fixture ${storyRun}`;
  const newTopic = await page.request.post(`/api/v1/boards/${board}/topics`, { data: { name: topicName } });
  expect(newTopic.ok()).toBe(true);
  const topic = await newTopic.json();
  const storyTitle = `Find the last search result ${storyRun}`;
  const description = 'Keep the last search result visible.';
  const revisedDescription = 'Keep the last saved search result visible after reloading.';
  await openBoard(page);
  const storyStage = page.getByRole('main');
  await storyStage.getByRole('button').filter({ has: page.getByText(topicName, { exact: true }) }).click();
  await storyStage.getByRole('button', { name: 'New Story', exact: true }).first().click();
  const editor = page.locator('.fixed.inset-0').filter({ has: page.getByTitle('Close', { exact: true }) })
    .filter({ has: page.getByRole('heading', { name: 'New Story', exact: true }) });
  await editor.locator('input:not([placeholder])').fill(storyTitle);
  await editor.locator('textarea').fill(description);
  await editor.getByPlaceholder('As a...').fill('search operator');
  await editor.getByPlaceholder('I want...').fill('to find the last result');
  await editor.getByPlaceholder('So that...').fill('I can resume the search');
  await selectWithOption(editor, topicName).selectOption(topic.id);
  const created = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === stories);
  await editor.getByRole('button', { name: 'Save', exact: true }).click();
  const response = await created;
  expect(response.ok(), await response.text()).toBe(true);
  const story = await response.json();
  expect(story).toMatchObject({ title: storyTitle, description, topic_id: topic.id, archived: false });
  const row = storyStage.getByRole('heading', { name: storyTitle, exact: true });
  await row.click();
  const details = page.getByTestId('story-description-field');
  await details.getByText(description, { exact: true }).click();
  const input = details.getByRole('textbox');
  await input.fill(revisedDescription);
  await input.press('Control+Enter');
  await expect(details.getByText(revisedDescription, { exact: true })).toBeVisible();
  await page.getByTitle('Close', { exact: true }).click();

  await storyStage.getByPlaceholder('Search stories...').fill('last search result');
  await expect(row).toBeVisible();
  await row.click();
  await expect(page.getByTestId('story-description-field').getByText(revisedDescription, { exact: true })).toBeVisible();
  const storyPath = `/api/v1/stories/${story.id}`;
  const archive = page.waitForResponse(response => response.request().method() === 'DELETE'
    && new URL(response.url()).pathname === storyPath);
  await page.getByRole('button', { name: 'Archive story', exact: true }).click();
  expect(await json(await archive)).toMatchObject({ archived: true });
  await page.getByTitle('Close', { exact: true }).click();
  await expect(row).toHaveCount(0);
  await storyStage.getByRole('button', { name: 'Show archived', exact: true }).click();
  await expect(row).toBeVisible();
  await row.click();
  await page.getByRole('button', { name: 'Restore story', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Archive story', exact: true })).toBeVisible();
  const restored = await json(await page.request.get(storyPath));
  expect(restored).toMatchObject({ title: storyTitle, description: revisedDescription, actor: 'search operator',
    goal: 'to find the last result', benefit: 'I can resume the search', topic_id: topic.id, archived: false });
  await page.getByTestId('story-details-read-view').screenshot({ path: info.outputPath('story-restored.png') });
  await writeFile(info.outputPath('story-evidence.json'), JSON.stringify({ story: story.id, topic: topic.id, description: restored.description,
    actor: restored.actor, goal: restored.goal, benefit: restored.benefit, archiveStatus: 200, archivedAfterRestore: restored.archived }, null, 2));
});

test('native Activity retains Spec and Card changes through tree archive and restore', async ({ page }, info) => {
  test.skip(process.env.PULSE_NATIVE_ACTIVITY_PROOF !== '1', 'Requires the disposable history runtime');
  test.setTimeout(90_000);
  const boards: { name: string; id: string }[] = await json(await page.request.get('/api/v1/boards'));
  const board = boards.find(({ name }) => name === 'My Board')!.id;
  const boardPath = `/api/v1/boards/${board}`;
  const specTitle = `Keep native revision history ${suffix}`;
  const oldDescription = '<strong>Original requirement</strong>';
  const newDescription = 'Confirm that restoring preserves the original revision.';
  const oldCardTitle = `Read the archived revision ${suffix}`;
  const newCardTitle = `Read the restored revision ${suffix}`;
  const created = await json(await page.request.post(boardPath + '/specs', {
    data: { title: specTitle, description: oldDescription, delivery_context: 'greenfield' },
  }), 201);
  const specPath = `/api/v1/specs/${created.id}`;
  const { card } = await json(await page.request.post(boardPath + '/cards', {
    data: { title: oldCardTitle, spec_id: created.id, card_type: 'normal' },
  }), 201);
  const cardPath = `/api/v1/cards/${card.id}`;
  const edited = await json(await page.request.patch(specPath, { data: { description: newDescription } }));
  expect(edited.version).toBeGreaterThan(created.version);
  await json(await page.request.patch(cardPath, { data: { title: newCardTitle } }));

  async function readActivity() {
    const [specHistory, cardHistory] = await Promise.all([
      page.request.get(specPath + '/history').then(response => json(response)),
      page.request.get(cardPath + '/activity').then(response => json(response)),
    ]);
    return { specHistory, cardHistory };
  }

  const before = await readActivity();
  const specChange = { field: 'description', old: oldDescription, new: newDescription };
  const cardChange = { field: 'title', old: oldCardTitle, new: newCardTitle };
  const specEntry = before.specHistory.find((entry: { action: string }) => entry.action === 'updated');
  const cardEntry = before.cardHistory.find((entry: { action: string }) => entry.action === 'card_updated');
  expect(specEntry).toMatchObject({
    actor_id: 'local-user', actor_type: 'user', version: edited.version,
    changes: expect.arrayContaining([specChange]),
  });
  expect(cardEntry).toMatchObject({
    actor_id: 'local-user', actor_type: 'user', details: { changes: expect.arrayContaining([cardChange]) },
  });

  await openBoard(page);
  await expect(page.getByRole('button', { name: 'Archives', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  const heading = page.getByRole('heading', { name: specTitle, exact: true, level: 3 });
  const row = page.locator('div.group').filter({ has: heading });
  const archivePath = `${boardPath}/archive/spec/${created.id}`;
  const archived = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === archivePath);
  await row.getByTitle('Archive tree', { exact: true }).click();
  expect(await json(await archived)).toMatchObject({ success: true, archived_count: { specs: 1, cards: 1 } });
  await expect(heading).toHaveCount(0);
  const archivedSpec = await json(await page.request.get(specPath));
  expect(archivedSpec).toMatchObject({ archived: true, version: edited.version + 1, description: newDescription });
  expect(await json(await page.request.get(cardPath))).toMatchObject({ archived: true, spec_id: created.id });
  const during = await readActivity();
  expect(during.specHistory).toContainEqual(specEntry);
  expect(during.cardHistory).toContainEqual(cardEntry);

  await page.getByRole('button', { name: 'Show archived', exact: true }).click();
  await expect(heading).toBeVisible();
  const restorePath = `${boardPath}/restore/spec/${created.id}`;
  const restored = page.waitForResponse(response => response.request().method() === 'POST'
    && new URL(response.url()).pathname === restorePath);
  await row.getByTitle('Restore tree', { exact: true }).click();
  expect(await json(await restored)).toMatchObject({ success: true, restored_count: { specs: 1, cards: 1 } });
  await page.getByRole('button', { name: 'Hide archived', exact: true }).click();
  await expect(heading).toBeVisible();
  const restoredSpec = await json(await page.request.get(specPath));
  expect(restoredSpec).toMatchObject({ archived: false, version: archivedSpec.version + 1, description: newDescription });
  expect(await json(await page.request.get(cardPath))).toMatchObject({
    archived: false, spec_id: created.id, title: newCardTitle, status: card.status,
  });

  await page.reload();
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await heading.click();
  const specModal = page.getByRole('dialog', { name: specTitle, exact: true });
  await expect(specModal.getByRole('tab', { name: 'Historical context', exact: true })).toHaveCount(0);
  await specModal.getByRole('tab', { name: 'Activity', exact: true }).click();
  const specActivity = specModal.getByRole('tabpanel', { name: 'Activity', exact: true });
  const specUpdate = specActivity.getByRole('button', { name: /^Updated\b/ });
  await specUpdate.click();
  await expect(specUpdate).toHaveAttribute('aria-expanded', 'true');
  await expect(specActivity.getByRole('region', { name: 'description before value' })).toContainText(oldDescription);
  await expect(specActivity.getByRole('region', { name: 'description before value' }).locator('strong')).toHaveCount(0);
  await expect(specActivity.getByRole('region', { name: 'description after value' })).toContainText(newDescription);
  await specActivity.screenshot({ path: info.outputPath('native-spec-activity.png') });
  await specModal.getByRole('button', { name: 'Close spec' }).click();

  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  const cardModal = await openCard(page, newCardTitle);
  await expect(cardModal.getByRole('tab', { name: 'Historical context', exact: true })).toHaveCount(0);
  await cardModal.getByRole('tab', { name: 'Activity', exact: true }).click();
  const cardActivity = cardModal.getByTestId('activity-log-list');
  const cardUpdate = cardActivity.getByRole('button', { name: /^Updated\b/ });
  await cardUpdate.click();
  await expect(cardUpdate).toHaveAttribute('aria-expanded', 'true');
  await expect(cardActivity.getByRole('region', { name: 'title before value' })).toContainText(oldCardTitle);
  await expect(cardActivity.getByRole('region', { name: 'title after value' })).toContainText(newCardTitle);
  await cardActivity.screenshot({ path: info.outputPath('native-card-activity.png') });

  const after = await readActivity();
  expect(after.specHistory).toContainEqual(specEntry);
  expect(after.cardHistory).toContainEqual(cardEntry);
  const unsupported = ['/historical-archives', '/historical-archives/sprint/sprint-1/content',
    `/historical-context/spec/${created.id}`, `/historical-context/card/${card.id}`];
  const unsupportedStatus = await Promise.all(unsupported.map(path => page.request.get(boardPath + path).then(response => response.status())));
  expect(unsupportedStatus).toEqual([404, 404, 404, 404]);
  await writeFile(info.outputPath('native-activity-preservation.json'), JSON.stringify({
    spec: { change: specChange, revision: specEntry.version, actor: specEntry.actor_id, actorType: specEntry.actor_type },
    card: { change: cardChange, status: card.status, actor: cardEntry.actor_id, actorType: cardEntry.actor_type },
    archive: { specs: 1, cards: 1, revision: archivedSpec.version },
    restore: { specs: 1, cards: 1, revision: restoredSpec.version }, unsupportedStatus,
  }, null, 2));
});
