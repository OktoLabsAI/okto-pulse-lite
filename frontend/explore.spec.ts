import { expect, test } from '@playwright/test';
import { disposableGraphBoard, openFixtureBoard } from './tests/fixtures/installed-kg-graph';

test('home opens the selected Board and exposes its five stage views', async ({ page }, info) => {
  await openFixtureBoard(page, disposableGraphBoard());

  const views = page.getByRole('group', { name: 'Board views' });
  await expect(views).toBeVisible();
  const stages = ['Stories', 'Ideations', 'Refinements', 'Specs', 'Tasks'];
  expect((await views.getByRole('button').allTextContents()).map(text => text.trim())).toEqual(stages);
  await expect(views.getByRole('button', { name: 'Stories', exact: true }))
    .toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText('No topics yet', { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath('home-board.png'), animations: 'disabled' });
});
