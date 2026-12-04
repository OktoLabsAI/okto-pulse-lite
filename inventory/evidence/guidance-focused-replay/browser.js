async (page) => {
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.emulateMedia({ colorScheme: 'light' });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-28T00:00:00.000Z', skippedAll: true,
      skippedAllAt: '2026-11-28T00:00:00.000Z', tours: {},
    }));
  });
  const flows = [
    { entity: 'refinement', stage: 'Refinements', title: 'Guide QA Refinement', tab: 'Code Evidence',
      guide: 'discovery', contract: 'POST /specs/{spec_id}/code-evidence-links' },
    { entity: 'task', stage: 'Tasks', title: 'Guide QA Task', tab: 'Implementation Targets',
      guide: 'execution', contract: 'pulse_report_progress' },
  ];
  const history = [];
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: width === 1440 ? 960 : 844 });
    for (const fixture of flows) {
      await page.reload();
      const board = page.getByRole('button', { name: 'Guide QA Board', exact: true });
      const sidebar = page.getByRole('button', { name: 'Show sidebar', exact: true });
      await board.or(sidebar).first().waitFor();
      if (await sidebar.isVisible()) await sidebar.click();
      await board.click();
      const hide = page.getByRole('button', { name: 'Hide sidebar', exact: true });
      if (width === 390 && await hide.isVisible()) await hide.press('Enter');
      await page.getByRole('button', { name: fixture.stage, exact: true }).first().click();
      await page.getByText(fixture.title, { exact: true }).first().click();
      const tab = page.getByRole('button', { name: fixture.tab, exact: true })
        .or(page.getByRole('tab', { name: fixture.tab, exact: true }));
      await tab.first().click();
      const launcher = page.getByRole('button', { name: 'Submission guide', exact: true });
      await launcher.press('Enter');
      const dialog = page.getByRole('dialog', { name: 'Submission guide', exact: true });
      const close = dialog.getByRole('button', { name: 'Close submission guide', exact: true });
      const copy = dialog.getByRole('button', { name: 'Copy agent workflow', exact: true });
      await page.waitForFunction(el => el === document.activeElement, await close.elementHandle());
      const visible = await dialog.innerText();
      if (!visible.includes('Optional source provenance') || !visible.includes(fixture.contract)
          || /okto_pulse_|okto-pulse:\/\/reference/.test(visible)) throw new Error('Incorrect guide on screen');
      const box = await dialog.boundingBox();
      if (!box || box.width > width || box.x < 0 || box.x + box.width > width + 1) {
        throw new Error('Submission guide overflows viewport');
      }
      await page.keyboard.press('Shift+Tab');
      if (!await copy.evaluate(el => el === document.activeElement)) throw new Error('Reverse Tab left guidance');
      await page.keyboard.press('Enter');
      await page.waitForFunction(async text => (await navigator.clipboard.readText()).includes(text),
        'pulse-lite://guides/' + fixture.guide);
      const copied = await page.evaluate(() => navigator.clipboard.readText());
      if (!copied.includes(fixture.contract) || !copied.includes('Formal receipts are optional')
          || /okto_pulse_|okto-pulse:\/\/reference|execution-receipts/.test(copied)) {
        throw new Error('Copied workflow differs from the supported guidance');
      }
      await page.keyboard.press('Escape');
      await dialog.waitFor({ state: 'hidden' });
      await page.waitForFunction(el => el === document.activeElement, await launcher.elementHandle());
      history.push({ entity: fixture.entity, width, visible, copied, keyboardFocusReturned: true });
    }
  }
  return { runs: history };
}
