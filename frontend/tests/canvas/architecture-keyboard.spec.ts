import { test, expect, type Page } from '@playwright/test';

const stored = async (page: Page) => JSON.parse(await page.getByTestId('stored-diagram').textContent() || '{}');

test.beforeEach(async ({ page }) => {
  await page.goto('/tests/fixtures/architecture-canvas.html');
  await page.evaluate(() => {
    document.body.dataset.escapeCount = '0';
    window.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        document.body.dataset.escapeCount = String(Number(document.body.dataset.escapeCount) + 1);
      }
    });
  });
});

test('legacy fullscreen consumes Escape before it bubbles', async ({ page }) => {
  const open = page.getByRole('button', { name: 'Fullscreen diagram', exact: true });
  await open.press('Enter');
  await expect(page.getByRole('button', { name: 'Exit fullscreen', exact: true })).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(page.locator('body')).toHaveAttribute('data-escape-count', '0');
  await expect(open).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.locator('body')).toHaveAttribute('data-escape-count', '1');
});

test('legacy element details transfer focus and close before fullscreen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const original = await stored(page);
  await page.getByRole('button', { name: 'Toggle read only' }).click();
  await page.getByRole('button', { name: 'Fullscreen diagram', exact: true }).press('Enter');
  const node = page.getByTestId('architecture-element-local');
  await expect(node).toHaveAttribute('aria-keyshortcuts', 'Shift+Enter');
  await node.press('Shift+Enter');

  const details = page.getByRole('dialog', { name: 'Entity details', exact: true });
  const close = details.getByRole('button', { name: 'Close', exact: true });
  await expect(close).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(close).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(close).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(details).toBeHidden();
  await expect(node).toBeFocused();
  await expect(page.getByRole('button', { name: 'Exit fullscreen', exact: true })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Fullscreen diagram', exact: true })).toBeVisible();
  await expect(page.locator('body')).toHaveAttribute('data-escape-count', '0');
  expect(await stored(page)).toEqual(original);
});

test('closing connection details restores the opener without applying Delete to the canvas', async ({ page }) => {
  const original = await stored(page);
  const edge = page.getByTestId('architecture-element-edge');
  await edge.press('Shift+Enter');
  const details = page.getByRole('dialog', { name: 'Connection details', exact: true });
  const close = details.getByRole('button', { name: 'Close', exact: true });
  await expect(close).toBeFocused();
  await page.keyboard.press('Delete');
  await expect(details).toBeVisible();
  expect(await stored(page)).toEqual(original);
  await close.press('Enter');
  await expect(edge).toBeFocused();
});
