async (page) => {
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
  const fixtures = {
    story: { stage: 'Stories', title: 'Export audit Story' },
    spec: { stage: 'Specs', title: 'Export audit Spec' },
  };
  const active = locator => locator.evaluate(element => element === document.activeElement);
  const runs = [];
  let exportDownloads = 0;
  let subjectWrites = 0;
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path.includes('/entity-exports/') && path.endsWith('/download')) exportDownloads += 1;
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method())
        && /^\/api\/v1\/(?:boards\/[^/]+\/)?(?:stories|specs)(?:\/|$)/.test(path)) subjectWrites += 1;
  });
  for (const [width, height] of [[1440, 960], [390, 844]]) {
    await page.setViewportSize({ width, height });
    for (const [entity, fixture] of Object.entries(fixtures)) {
      await page.reload();
      const board = page.getByRole('button', { name: 'Entity export audit Board', exact: true });
      const sidebar = page.getByRole('button', { name: 'Show sidebar', exact: true });
      await board.or(sidebar).first().waitFor();
      if (await sidebar.isVisible()) await sidebar.click();
      await board.click();
      const hide = page.getByRole('button', { name: 'Hide sidebar', exact: true });
      if (width === 390 && await hide.isVisible()) await hide.press('Enter');
      await page.getByRole('button', { name: fixture.stage, exact: true }).first().click();
      const subject = page.getByText(fixture.title, { exact: true }).first();
      if (entity === 'story') {
        const topic = page.getByRole('button', { name: /^Export audit topic/ });
        await topic.waitFor();
        if (!await subject.isVisible()) await topic.click();
      }
      await subject.click();

      const opener = page.getByRole('button', { name: 'Export report', exact: true })
        .and(page.locator('button:enabled'));
      const dialog = page.getByRole('dialog', { name: 'Export Report', exact: true });
      const parentModal = () => opener.evaluate(el => el.closest('[role="dialog"]')?.getAttribute('aria-modal') ?? null);
      const originalModal = await parentModal();
      const open = async () => {
        await opener.press('Enter');
        await dialog.waitFor();
        await page.waitForFunction(el => el.contains(document.activeElement), await dialog.elementHandle());
        if (await parentModal() !== null || await dialog.getAttribute('aria-modal') !== 'true') {
          throw new Error('Export failed to take modal ownership');
        }
      };
      const restore = async () => {
        await dialog.waitFor({ state: 'hidden' });
        await page.waitForFunction(el => document.activeElement === el, await opener.elementHandle());
        if (await parentModal() !== originalModal) throw new Error('Export failed to restore the parent modal');
      };
      const preview = dialog.getByRole('tab', { name: 'Preview & manifest', exact: true });
      const previewPanel = dialog.getByRole('tabpanel', { name: 'Preview & manifest', exact: true });
      const showPreview = async () => {
        await dialog.getByRole('heading', { name: 'Content manifest', exact: true }).waitFor();
        if (entity === 'spec') await dialog.getByRole('button', { name: /^Rich HTML / }).press('Enter');
        await dialog.getByRole('tab', { name: 'Export settings', exact: true }).focus();
        await page.keyboard.press('ArrowRight');
        if (!await active(preview)) throw new Error('Preview tab could not be reached by keyboard');
        await page.keyboard.press('Enter');
        await previewPanel.waitFor();
      };

      await open();
      await showPreview();
      await page.keyboard.press('Escape');
      await restore();
      await open();
      await showPreview();
      await dialog.getByRole('button', { name: 'Cancel', exact: true }).press('Enter');
      await restore();
      await open();
      await dialog.getByRole('button', { name: 'Close export report', exact: true }).press('Space');
      await restore();

      let sandboxedPreview = null;
      if (entity === 'spec') {
        await open();
        await showPreview();
        const frame = previewPanel.locator('iframe[title="HTML report structural preview"]');
        await frame.waitFor();
        if (await frame.getAttribute('sandbox') !== '') throw new Error('Preview lost its sandbox');
        await previewPanel.frameLocator('iframe').getByRole('heading', { name: fixture.title, exact: true }).first().waitFor();
        await preview.focus();
        let tabCount = 0;
        for (; tabCount < 8 && !await active(frame); tabCount += 1) await page.keyboard.press('Tab');
        const reachedByTab = await active(frame);
        if (!reachedByTab) throw new Error('Tab did not reach the HTML preview');
        await page.keyboard.press('Escape');
        const escapeClosed = await dialog.waitFor({ state: 'hidden', timeout: 750 }).then(() => true, error => {
          if (error.name !== 'TimeoutError') throw error;
          return false;
        });
        let tabExit = null;
        let recovery = 'escape-from-preview';
        if (!escapeClosed) {
          let tabPresses = 0;
          for (; tabPresses < 12 && await active(frame); tabPresses += 1) await page.keyboard.press('Tab');
          tabExit = {
            presses: tabPresses,
            leftFrame: !await active(frame),
            stayedInDialog: await dialog.evaluate(el => el.contains(document.activeElement)),
          };
          if (tabExit.leftFrame) {
            await page.keyboard.press('Escape');
            recovery = 'tab-then-escape';
          } else {
            await dialog.getByRole('button', { name: 'Cancel', exact: true }).press('Enter');
            recovery = 'focus-cancel-then-enter';
          }
        }
        await restore();
        sandboxedPreview = { tabCount, reachedByTab, escapeClosed, tabExit, recovery, restored: true };
      }
      runs.push({ width, height, entity, escapeFromPreviewTab: true, cancelWithEnter: true,
        closeWithSpace: true, restoredFocusAndParent: true, sandboxedPreview });
    }
  }
  if (exportDownloads || subjectWrites) throw new Error('Dismissal made an unexpected request');
  return { browserVersion: page.context().browser()?.version() ?? null, runs, exportDownloads, subjectWrites };
}
