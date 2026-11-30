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
  const flows = {
    story: { stage: 'Stories', title: 'Export audit Story', format: 'Markdown', extension: 'md' },
    spec: { stage: 'Specs', title: 'Export audit Spec', format: 'HTML', extension: 'html' },
  };
  const active = locator => locator.evaluate(element => element === document.activeElement);
  const runs = [];
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: width === 1440 ? 960 : 844 });
    for (const [entity, fixture] of Object.entries(flows)) {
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
      const opener = page.getByRole('button', { name: 'Export report', exact: true }).and(page.locator('button:enabled'));
      await opener.waitFor();
      const parentModal = () => opener.evaluate(el => el.closest('[role="dialog"]')?.getAttribute('aria-modal') ?? null);
      const beforeParent = await parentModal();
      await opener.press('Enter');
      const dialog = page.getByRole('dialog', { name: 'Export Report', exact: true });
      const close = dialog.getByRole('button', { name: 'Close export report', exact: true });
      await dialog.waitFor();
      await page.waitForFunction(el => el.contains(document.activeElement), await dialog.elementHandle());
      if (await parentModal() !== null) throw new Error('The export parent kept modal ownership');
      const settings = dialog.getByRole('tab', { name: 'Export settings', exact: true });
      const preview = dialog.getByRole('tab', { name: 'Preview & manifest', exact: true });
      const manifest = dialog.getByRole('heading', { name: 'Content manifest', exact: true });
      await manifest.waitFor();
      await dialog.getByRole('button', { name: /^Current / }).press('Enter');
      await manifest.waitFor();
      const downloadButton = dialog.getByRole('button', { name: `Download ${fixture.format}`, exact: true });
      if (entity === 'spec') await dialog.getByRole('button', { name: /^Rich HTML / }).press('Enter');
      await downloadButton.and(dialog.locator('button:enabled')).waitFor({ timeout: 12000 });
      await close.focus();
      await page.keyboard.press('Shift+Tab');
      if (!await active(downloadButton)) throw new Error('Export reverse Tab left the dialog');
      await page.keyboard.press('Tab');
      if (!await active(close)) throw new Error('Export forward Tab left the dialog');
      const viewport = await dialog.boundingBox();
      if (!viewport || viewport.x < 0 || viewport.y < 0 || viewport.x + viewport.width > width + 1
          || viewport.y + viewport.height > (width === 1440 ? 961 : 845)) {
        throw new Error(`Export dialog exceeds viewport for ${entity} at ${width}px`);
      }
      await page.screenshot({ path: `settings-${entity}-${width}.png`, animations: 'disabled' });
      await settings.focus();
      await page.keyboard.press('ArrowRight');
      if (!await active(preview)) throw new Error('ArrowRight did not focus Preview & manifest');
      await page.keyboard.press('Enter');
      const previewPanel = dialog.getByRole('tabpanel', { name: 'Preview & manifest', exact: true });
      await previewPanel.waitFor();
      let previewTitle = false;
      let sandboxed = null;
      if (entity === 'spec') {
        const htmlPreview = previewPanel.locator('iframe[title="HTML report structural preview"]');
        sandboxed = await htmlPreview.getAttribute('sandbox') === '';
        const heading = previewPanel.frameLocator('iframe[title="HTML report structural preview"]')
          .getByRole('heading', { name: fixture.title, exact: true }).first();
        await heading.waitFor();
        previewTitle = await heading.isVisible();
        if (width === 390) await htmlPreview.scrollIntoViewIfNeeded();
      } else {
        previewTitle = (await previewPanel.locator('pre').innerText()).includes(fixture.title);
      }
      if (!previewTitle || sandboxed === false) throw new Error('Wrong or unsandboxed structural preview');
      await page.screenshot({ path: `preview-${entity}-${width}.png`, animations: 'disabled' });
      const awaitedFile = page.waitForEvent('download', { timeout: 15000 });
      const awaitedResponse = page.waitForResponse(response =>
        response.url().endsWith('/download') && response.url().includes('/entity-exports/'), { timeout: 15000 });
      await downloadButton.press('Enter');
      const [download, response] = await Promise.all([awaitedFile, awaitedResponse]);
      const filename = download.suggestedFilename();
      const request = response.request().postDataJSON();
      if (response.status() !== 200 || !filename.endsWith('.' + fixture.extension) || request.scope !== 'current'
          || !request.expected_snapshot_fingerprint || request.format !== fixture.format.toLowerCase()) {
        throw new Error(`Export response or snapshot request differed for ${entity} at ${width}px`);
      }
      await download.saveAs(`report-${entity}-${width}.${fixture.extension}`);
      await dialog.waitFor({ state: 'hidden' });
      await page.waitForFunction(el => document.activeElement === el, await opener.elementHandle());
      if (await parentModal() !== beforeParent) throw new Error('Download did not restore parent modal state');
      await opener.press('Enter');
      await dialog.waitFor();
      await page.waitForFunction(el => el.contains(document.activeElement), await dialog.elementHandle());
      await page.keyboard.press('Escape');
      await dialog.waitFor({ state: 'hidden' });
      await page.waitForFunction(el => document.activeElement === el, await opener.elementHandle());
      if (await parentModal() !== beforeParent) throw new Error('Export dismissal did not restore parent modal state');
      runs.push({ entity, width, format: request.format, scope: request.scope,
        modalNamed: true, focusEntered: true, tabWrap: true, previewKeyboard: true, previewTitle, sandboxed,
        downloadStatus: response.status(), filename, closesAfterDownload: true,
        restoredFocus: true, restoredParentModal: true });
    }
  }
  return { runs };
}
