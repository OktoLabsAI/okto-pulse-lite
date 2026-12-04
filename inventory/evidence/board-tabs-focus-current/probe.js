async (page) => {
  const dialog = page.getByRole('dialog', { name: 'Board', exact: true });
  const tablist = dialog.getByRole('tablist', { name: 'Board settings sections' });
  const config = tablist.getByRole('tab', { name: 'Board Config' });
  const defaults = tablist.getByRole('tab', { name: 'Global Default' });
  const results = [];
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 780 });
    await config.focus();
    await page.keyboard.press('Home');
    await page.keyboard.press('Enter');
    for (const key of ['Home', 'ArrowRight', 'ArrowLeft', 'End']) {
      await page.keyboard.press(key);
      const measurement = await tablist.evaluate(list => {
        const tab = document.activeElement;
        const rect = tab.getBoundingClientRect();
        const style = getComputedStyle(tab);
        let left = 0;
        let right = document.documentElement.clientWidth;
        for (let ancestor = tab.parentElement; ancestor; ancestor = ancestor.parentElement) {
          if (['clip', 'hidden', 'scroll', 'auto'].includes(getComputedStyle(ancestor).overflowX)) {
            const box = ancestor.getBoundingClientRect();
            left = Math.max(left, box.left + ancestor.clientLeft);
            right = Math.min(right, box.left + ancestor.clientLeft + ancestor.clientWidth);
          }
        }
        return {
          name: tab.textContent.trim(), isTab: tab.getAttribute('role') === 'tab',
          visibleFocus: tab.matches(':focus-visible'), selected: tab.getAttribute('aria-selected'),
          left: rect.left, right: rect.right, visibleLeft: left, visibleRight: right,
          horizontallyClipped: rect.left < left - 0.5 || rect.right > right + 0.5,
          tabListWidth: list.clientWidth, tabListScrollWidth: list.scrollWidth,
          documentWidth: document.documentElement.clientWidth,
          documentScrollWidth: document.documentElement.scrollWidth,
          outlineStyle: style.outlineStyle, outlineWidth: style.outlineWidth,
        };
      });
      results.push({ width, key, ...measurement });
      if (measurement.horizontallyClipped) {
        await page.screenshot({ path: 'output/playwright/board-tabs-' + width + '-' + key + '.png' });
      }
    }
    await page.keyboard.press('Enter');
    const panel = dialog.getByRole('tabpanel', { name: 'Global Default' });
    await panel.waitFor({ state: 'visible' });
    const selected = await defaults.getAttribute('aria-selected');
    const stableLink = await defaults.getAttribute('aria-controls') === await panel.getAttribute('id');
    await page.keyboard.press('Tab');
    const entersPanel = await panel.evaluate(panel => panel.contains(document.activeElement));
    await page.keyboard.press('Shift+Tab');
    const returnsToTab = await defaults.evaluate(tab => tab === document.activeElement);
    results.push({ width, selected, stableLink, entersPanel, returnsToTab });
  }
  await page.keyboard.press('Escape');
  await dialog.waitFor({ state: 'hidden' });
  results.push({ escapeFocus: await page.evaluate(() => document.activeElement.getAttribute('aria-label')) });
  return results;
}