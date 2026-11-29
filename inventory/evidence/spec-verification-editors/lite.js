async (page) => {
  const origin=new URL(page.url()).origin;
  const output='C:/Users/jpamb/AppData/Local/Temp/pulse-r5-spec-editors-ef5c1f6d/settled/browser-lite';
  const boardName='Spec verification editors fixture';
  const specTitle='Retained verification editors';
  const scenarioTitle='Verify stored note';
  const expectedCondition='The saved note is available after reopening.';
  const visible={state:'visible',timeout:13000};
  const button=(name,root=page)=>root.getByRole('button',{name,exact:true});
  const cases=[];
  const actions=new Set();
  const errors=new Set();
  await page.addInitScript(()=>{
    localStorage.setItem('omniflow-theme','light');
    localStorage.setItem('okto.onboarding.completed.v1','true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0',new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1',JSON.stringify({schemaVersion:1,updatedAt:new Date().toISOString(),skippedAll:true,skippedAllAt:new Date().toISOString(),tours:{}}));
  });
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  async function call(method,path,data,expected) {
    const response=await page.request.fetch(origin+'/api/v1'+path,{method,data,timeout:50000});
    if(!expected.includes(response.status())) throw new Error(method+' '+path+' HTTP '+response.status()+': '+(await response.text()).slice(0,850));
    return response.json();
  }
  const boards=await call('GET','/boards',undefined,[200]);
  let board=boards.find(row=>row.name===boardName);
  if(!board) board=await call('POST','/boards',{name:boardName},[201]);
  const specPath='/boards/'+board.id+'/specs';
  const payload=await call('GET',specPath,undefined,[200]);
  const specs=Array.isArray(payload)?payload:payload.items;
  let spec=specs.find(row=>row.title===specTitle);
  if(!spec) spec=await call('POST',specPath,{
    title:specTitle,description:'Disposable fixture for comparing the installed editors.',delivery_context:'greenfield',
    functional_requirements:[{id:'fr_retrieve',title:'Retrieve the stored note',text:'The saved note is readable by its identifier.'}],
    test_scenarios:[{id:'ts_note',title:scenarioTitle,given:'A persisted note',when:'Reopening it',then:'The saved content is visible'}],
  },[201]);
  const path='/specs/'+spec.id;
  const before=await call('GET',path,undefined,[200]);
  if(before.status!=='draft'||before.test_scenarios.length!==1||before.functional_requirements.length!==1)
    throw new Error('The installed fixture missed authored Spec data');
  const simulatedOnly=path=>path.replace(/\/boards\/[^/]+/,'/boards/{id}').replace(/\/specs\/[^/]+/,'/specs/{id}');
  page.on('request',req=>{
    if(req.url().startsWith(origin+'/api/v1/')&&!['GET','HEAD','OPTIONS'].includes(req.method()))
      actions.add(req.method()+' '+simulatedOnly(new URL(req.url()).pathname));
  });
  page.on('response',resp=>{
    if(resp.url().startsWith(origin+'/api/v1/')&&resp.status()>=500)
      errors.add(resp.status()+' '+simulatedOnly(new URL(resp.url()).pathname));
  });
  async function openSpec(width) {
    const entry=await page.goto(origin+'/',{waitUntil:'domcontentloaded'});
    if(entry.status()!==200) throw new Error('Installed frontend unavailable');
    const selected=button(boardName),show=button('Show sidebar');
    await selected.or(show).first().waitFor(visible);
    if(await show.isVisible()) await show.press('Enter');
    await selected.press('Enter',{timeout:10000});
    await page.getByRole('banner').getByText('/ '+boardName,{exact:true}).waitFor(visible);
    const hide=button('Hide sidebar');
    if(width===390&&await hide.isVisible()) await hide.press('Enter');
    await button('Specs').press('Enter',{timeout:10000});
    const item=button(specTitle);
    if (await item.waitFor({state:'visible',timeout:2400}).then(()=>true,()=>false)) await item.press('Enter',{timeout:8000});
    else await page.getByRole('heading',{name:specTitle,exact:true}).click({timeout:8000});
    const dialog=page.getByRole('dialog',{name:specTitle,exact:true});
    await dialog.waitFor(visible);
    return dialog;
  }
  async function capture(body,size,view) {
    await page.mouse.move(0,0);
    await page.evaluate(()=>document.fonts.ready.then(()=>true));
    await body.screenshot({path:output+'/'+size+'-'+view+'.png',animations:'disabled',caret:'hide',scale:'css',timeout:11000});
  }
  for(const [size,width,height] of [['desktop',1440,900],['mobile',390,844]]) {
    const viewport=[width,height];
    await page.setViewportSize({width,height});
    const attempt=async (view,procedure)=>{
      try {cases.push({size,view,viewport,passed:true,...await procedure()});}
      catch(error){cases.push({size,view,viewport,passed:false,message:String(error.message).split('\n').slice(0,12).join('\n')});}
    };
    await attempt('decision-verification',async()=>{
      const parent=await openSpec(width);
      const primary=parent.getByRole('tab',{name:'Requirements & Decisions',exact:true});
      if(await primary.count()) await primary.press('Enter',{timeout:9000});
      await parent.getByRole('tab',{name:/^Decisions/}).press('Enter',{timeout:10000});
      const panel=parent;
      const opener=button('Add Decision',panel); 
      await opener.and(panel.locator('button:enabled')).waitFor(visible);
      await opener.press('Enter',{timeout:10000});
      const field=panel.getByText('How will this decision be verified?',{exact:true}).locator('xpath=parent::fieldset');
      await field.waitFor(visible);
      const obligations=field.getByLabel('Verification obligations',{exact:true});
      const option=obligations.locator('option').filter({hasText:/Retrieve the stored note/});
      await option.waitFor({state:'attached',timeout:7000});
      const value=await option.getAttribute('value');
      await obligations.selectOption(value);
      const inspection=field.getByRole('checkbox',{name:'Inspect an observable condition',exact:true});
      await inspection.press('Space');
      const condition=field.getByRole('textbox',{name:'Expected condition',exact:true});
      await condition.focus();
      await page.keyboard.insertText(expectedCondition);
      await field.getByText('Both paths must be satisfied.',{exact:true}).waitFor(visible);
      if(await condition.inputValue()!==expectedCondition || !await inspection.isChecked()) throw new Error('Inspection draft was not retained');
      const scope=field.getByLabel('Inspection scope',{exact:true});
      const inspectionScope=await scope.inputValue();
      await capture(field,size,'decision-verification');
      await button('Cancel',panel).press('Enter',{timeout:8000});
      await field.waitFor({state:'hidden',timeout:8000});
      return {obligation:value,condition:expectedCondition,scope:inspectionScope,draftDiscarded:true};
    });
    await attempt('scenario-method',async()=>{
      const parent=await openSpec(width);
      const primary=parent.getByRole('tab',{name:'Tests & Verifications',exact:true});
      if(await primary.count()) await primary.press('Enter',{timeout:9000});
      await parent.getByRole('tab',{name:/^Tests(?: [0-9]+)?$/}).press('Enter',{timeout:8000});
      const panel=parent;
      await panel.getByRole('button',{name:/^Verify stored note/}).press('Enter',{timeout:10000});
      const select=panel.getByRole('combobox',{name:/^Verification method /});
      await select.waitFor(visible);
      const holder=select.locator('xpath=../..');
      const save=button('Save verification method',holder);
      await save.and(holder.locator('button:enabled')).waitFor(visible);
      const before=await select.inputValue();
      await select.selectOption('inspection');
      await save.and(holder.locator('button:enabled')).waitFor(visible);
      if(await select.inputValue()!=='inspection'||!await save.isEnabled()) throw new Error('Method draft did not become savable');
      const choices=await select.locator('option').evaluateAll(options=>options.map(item=>item.value));
      await capture(holder,size,'scenario-method');
      return {previous:before,selected:'inspection',choices,saveEnabled:true};
    });
  }
  const after=await call('GET',path,undefined,[200]);
  return {cases,actions:[...actions],serverErrors:[...errors],
    fixture:{status:before.status,storedUnchanged:JSON.stringify(before)===JSON.stringify(after),
      savedMethod:after.test_scenarios[0].verification_method??null,decisionCount:(after.decisions??[]).length}};
}