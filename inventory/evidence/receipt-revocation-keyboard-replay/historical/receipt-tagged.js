async (page) => {
  const writes = [];
  const reads = [];
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname;
    if (!path.startsWith('/api/v1/')) return;
    if (request.method() !== 'GET') writes.push({ method: request.method(), path });
  });
  page.on('response', (response) => {
    const path = new URL(response.url()).pathname;
    if (path.endsWith("/code-investigation-receipts/code_receipt_eec5d149cc2c469fb56e8d4e01540bf6"))
      reads.push({ method: response.request().method(), status: response.status(), path });
  });
  const focus = (locator) => locator.evaluate((element) => document.activeElement === element);
  const active = () => page.evaluate(() => ({
    element: document.activeElement?.tagName,
    label: document.activeElement?.getAttribute('aria-label'),
    inReceipt: document.activeElement?.closest('[aria-labelledby="receipt-detail-title"]') !== null,
  }));
  const tabTo = async (target, max) => {
    for (let count = 0; count <= max; count++) {
      if (await focus(target)) return count;
      await page.keyboard.press('Tab');
    }
    throw new Error('Could not reach a visible receipt control by Tab');
  };
  const card = page.getByRole('tabpanel', { name: 'Implementation Targets' });
  const tab = page.getByRole('tab', { name: 'Implementation Targets' });
  const launcher = card.locator('[data-readiness-ref="target:implementation_target_ad5cc21b88584b138dbcde9e8d6a475c"]').getByRole('button', { name: 'View resolution receipt' });
  const receipt = page.getByRole('dialog', { name: 'Investigation receipt' });
  const results = [];
  for (const [width, height] of [[1440, 900], [390, 844]]) {
    await page.setViewportSize({ width, height });
    await tab.focus();
    const tabsToReceipt = await tabTo(launcher, 40);
    await page.keyboard.press('Enter');
    const close = receipt.getByRole('button', { name: 'Close receipt detail' });
    const revoke = receipt.getByRole('button', { name: 'Revoke receipt' });
    await revoke.waitFor();
    await receipt.getByText("code_receipt_eec5d149cc2c469fb56e8d4e01540bf6", { exact: true }).waitFor();
    const initial = await focus(close);
    await page.keyboard.press('Shift+Tab');
    const reverseWrap = await focus(revoke);
    await page.keyboard.press('Tab');
    const forwardWrap = await focus(close);
    const bounds = await receipt.boundingBox();
    const fitsViewport = bounds.x >= 0 && bounds.y >= 0 && bounds.x + bounds.width <= width && bounds.y + bounds.height <= height;
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Enter');
    const reason = receipt.getByRole('textbox', { name: 'Receipt revocation reason code' });
    const justification = receipt.getByRole('textbox', { name: 'Receipt revocation justification' });
    const cancel = receipt.getByRole('button', { name: 'Cancel', exact: true });
    await reason.waitFor();
    const focusOnOpeningForm = await active();
    const reasonFocused = await focus(reason);
    await reason.scrollIntoViewIfNeeded();
    await page.screenshot({ path: "D:/Projetos/Techridy/okto-pulse-lite/.worktrees/r5/output/playwright/r5-receipt-keyboard/tagged" + '/revocation-' + width + '.png' });
    if (!reasonFocused) await reason.focus();
    await page.keyboard.press('Tab');
    const justificationReached = await focus(justification);
    await page.keyboard.press('Tab');
    const cancelReached = await focus(cancel);
    await page.keyboard.press('Enter');
    await revoke.waitFor();
    const focusOnCancel = await active();
    const revokeFocusedOnCancel = await focus(revoke);
    if (!focusOnCancel.inReceipt) await close.focus();
    await page.keyboard.press('Escape');
    await receipt.waitFor({ state: 'hidden' });
    results.push({ width, height, tabsToReceipt, initial, reverseWrap, forwardWrap, fitsViewport,
      reasonFocused, focusOnOpeningForm, justificationReached, cancelReached,
      revokeFocusedOnCancel, focusOnCancel, openerRestored: await focus(launcher), parentRetained: await card.isVisible(),
    });
  }
  return { results, reads, writes };
}
