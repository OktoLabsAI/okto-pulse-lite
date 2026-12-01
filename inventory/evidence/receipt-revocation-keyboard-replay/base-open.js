async (page) => {
  const dismiss = async (name) => {
    const button = page.getByRole('button', { name, exact: true });
    const shown = await button.waitFor({ state: 'visible', timeout: 1200 }).then(() => true, () => false);
    if (shown) await button.click();
  };
  await dismiss('Close onboarding');
  await dismiss('Not now');
  await dismiss('Skip all');
  await page.getByRole('button', { name: 'Card receipt policy control', exact: true }).click();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await dismiss('Skip all');
  await page.getByRole('button', { name: 'Receipt policy Task control', exact: true }).click();
  await dismiss('Skip all');
  const card = page.getByRole('dialog', { name: 'Receipt policy Task control' });
  await card.getByRole('tab', { name: 'Implementation Targets' }).click();
  await card.locator('[data-readiness-ref="target:implementation_target_ad5cc21b88584b138dbcde9e8d6a475c"]').getByRole('button', { name: 'View resolution receipt' }).waitFor();
  return await card.ariaSnapshot();
}
