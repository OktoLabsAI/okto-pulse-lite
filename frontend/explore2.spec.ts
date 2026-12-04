import { expect, test } from '@playwright/test';
import { disposableGraphBoard, openKnowledgeGraph } from './tests/fixtures/installed-kg-graph';

test('the Board menu opens the native Knowledge Graph and can return to Stories', async ({ page }, info) => {
  const graph = await openKnowledgeGraph(page, disposableGraphBoard());
  const controls = graph.getByRole('navigation', { name: 'Knowledge graph controls' });
  // The first Graph view waits for the Board's Grafx reader to be prepared.
  await expect(controls).toBeVisible({ timeout: 50_000 });
  for (const view of ['Graph', 'Global Discovery', 'Audit Log', 'Privacy']) {
    await expect(controls.getByRole('button', { name: view, exact: true })).toBeVisible();
  }
  await expect(graph.getByRole('heading', { name: 'Knowledge Graph is empty' })).toBeVisible();
  await page.screenshot({ path: info.outputPath('empty-graph.png'), animations: 'disabled' });

  await page.keyboard.press('Escape');
  await expect(graph).toBeHidden();
  await expect(page.getByRole('group', { name: 'Board views' })
    .getByRole('button', { name: 'Stories', exact: true })).toBeVisible();
});
