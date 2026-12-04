async (page) => {
  const origin = new URL(page.url()).origin;
  const boardName = 'Spec editor keyboard fixture';
  const specName = 'Keyboard draft editor fixture';
  const frame = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const focus = locator => locator.evaluate(el => el === document.activeElement && el.matches(':focus-visible'));
  const activate = async locator => {await locator.focus(); await page.keyboard.press('Enter');};
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1','true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0','true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion:1, updatedAt:'2026-11-27T00:00:00.000Z', skippedAll:true,
      skippedAllAt:'2026-11-27T00:00:00.000Z', tours:{},
    }));
  });
  const results=[];
  const writes=[];
  page.on('request', request => {
    const url=new URL(request.url());
    if (request.method()!=='GET' && /^\/api\/v1\/(specs(?:\/|$)|boards\/[^/]+\/specs(?:\/|$))/.test(url.pathname)) {
      writes.push({method:request.method(), path:url.pathname});
    }
  });
  for (const [width,height] of [[1440,900],[390,844]]) {
    await page.setViewportSize({width,height});
    await page.goto(origin);
    const board=page.getByRole('button',{name:boardName,exact:true});
    await board.waitFor({timeout:12000});
    await activate(board);
    const sidebar=page.getByRole('button',{name:'Hide sidebar',exact:true});
    if(width===390 && await sidebar.isVisible()) await activate(sidebar);
    await activate(page.getByRole('button',{name:'Specs',exact:true}));
    const specButton=page.getByRole('button',{name:specName,exact:true});
    if(await specButton.count()===1) await activate(specButton);
    else await page.getByText(specName,{exact:true}).click({timeout:10000});
    const parent=page.getByRole('dialog',{name:specName,exact:true});
    await parent.waitFor();
    const cancelOpener=parent.getByRole('button',{name:'Cancelled',exact:true});
    await cancelOpener.waitFor({timeout:10000});
    await activate(cancelOpener);
    const reason=page.getByTestId('cancellation-reason-input');
    const cancellation=reason.locator('xpath=ancestor::div[contains(@class,"shadow-xl")][1]');
    const keep=cancellation.getByTestId('cancellation-dialog-dismiss');
    await reason.waitFor();
    await frame();
    const result={
      width,height,parentSuspended: await parent.getAttribute('aria-modal')===null,
      initialReasonFocus:await focus(reason),
      childModal:await cancellation.getAttribute('aria-modal')==='true',
      childNamed:await page.getByRole('dialog',{name:'Cancellation reason required',exact:true}).count()===1,
      reasonNamed:await page.getByRole('textbox',{name:'Cancellation reason',exact:true}).count()===1,
      confirmDisabled:await cancellation.getByRole('button',{name:'Confirm Cancellation',exact:true}).isDisabled()
    };
    await page.screenshot({path:'output/playwright/'+new URL(origin).port+'-'+width+'-open.png'});
    await page.keyboard.press('Shift+Tab');
    result.cancellationBackwardWrap=await focus(keep);
    await page.keyboard.press('Tab');
    result.cancellationForwardWrap=await focus(reason);
    await reason.fill('Disposable cancellation draft.');
    await page.keyboard.press('Escape');
    await frame();
    if (await reason.isVisible()) {
      result.escapeDismissed=false;
      await keep.click();
      await frame();
    } else {
      result.escapeDismissed=true;
    }
    result.cancellationReturns=await focus(cancelOpener);
    result.parentModalRestored=await parent.getAttribute('aria-modal')==='true';
    await activate(cancelOpener);
    await reason.waitFor();
    await frame();
    result.cancellationDraftCleared=await reason.inputValue()==='';
    await activate(keep);
    await frame();
    result.cancellationKeepReturns=await focus(cancelOpener);
    results.push(result);
    await page.screenshot({path:'output/playwright/'+new URL(origin).port+'-'+width+'-dismissed.png'});
  }
  return {results,writes};
}
