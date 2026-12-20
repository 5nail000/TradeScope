/* Offline regressions for the nine findings in Dialog 026. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const url=pathToFileURL(path.resolve(__dirname,'../dist/TradeScope-Demo.html')).href;
async function run(){
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const errors=[];
  try {
    const p=await browser.newPage({offline:true,viewport:{width:1440,height:940}});
    p.setDefaultTimeout(4500);
    p.on('pageerror',err=>errors.push(err.message));
    p.on('request',req=>{if(req.url()!==url) errors.push(req.url());});
    const action=(k,v)=>p.locator('[data-action="'+k+'"]'+(v==null?'':'[data-value="'+v+'"]'));
    const click=(k,v)=>action(k,v).first().click();
    const text=sel=>p.innerText(sel);
    const count=async n=>assert.equal(await text('.book h2 small'),String(n));
    const fits=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth &&
      [...document.querySelectorAll('dialog[open]')].every(d=>d.scrollWidth<=d.clientWidth)));
    await p.goto(url);
    await click('nav','deal');
    await p.fill('#search','D1580');
    await click('position');
    assert.match(await text('.risk-path'),/MAE ≥ 339 · MFE ≥ 234/);
    assert.equal(await p.locator('dialog .point').count(),396);
    await click('replay-open');
    for(const [index,exp] of [/D1559·T3/,/D1529·T5/,/D1580·Q/,/D1581·T3/].entries()){
      await action('replay-jump').nth(index).click();
      assert.match(await text('#frame'),exp);
    }
    await click('close');
    await click('days','120');
    await p.fill('#search','D0300');
    await click('position');
    assert.match(await text('.risk-path'),/MFE 624/);
    await click('replay-open');
    await action('replay-jump').nth(2).click();
    assert.match(await text('#frame'),/99376/);
    await click('replay-next');
    assert.match(await text('#frame'),/Регистрация/);
    await click('close');
    await click('days','1');
    await click('nav','advisor');
    await p.selectOption('#risk-symbol','EURJPY');
    for(const width of [360,768,1440]){
      await p.setViewportSize({width,height:800});
      for(let lang=0;lang<2;lang++){
        for(let theme=0;theme<2;theme++){
          await click('result','losses');
          await click('riskMetric',theme?'mae':'mfe');
          assert.equal(await p.inputValue('#risk-symbol'),'EURJPY');
          assert.equal(await p.locator('.risk-rank button').count(),0);
          assert.match(await text('.detail [role=status]'),/EURJPY/);
          await fits();
          await click('theme');
          await click('result','all');
          assert.deepEqual((await p.locator('.risk-rank button').allTextContents()).map(s=>s.match(/P\d+/)[0]).sort(),['P854','P858']);
        }
        await click('lang');
      }
    }
    await click('nav','overview');
    await click('filter');
    await p.selectOption('select[name=ea]','Range Trader');
    await p.locator('#filters .primary').click();
    await click('result','losses');
    await count(0);
    await click('reset-table');
    await count(1);
    await click('export');
    assert.match(await text('dialog'),/Range Trader/);
    assert.match(await p.locator('dialog .pair b').first().innerText(),/^1 · /);
    await click('close');
    await click('reset');
    await click('days','30');
    await click('filter');
    await click('edit-group');
    await p.fill('[name=name]','Audit group');
    await p.check('[name=members][value="Gold Grid"]');
    await p.locator('#group-form .primary').click();
    await click('group');
    await click('filter');
    await p.locator('[data-action=edit-group][data-value]').click();
    await click('remove-group');
    assert.equal(await action('return-view').count(),0);
    assert.doesNotMatch(await text('main'),/user\d+|Audit group/);
    assert.match(await text('main'),/Группа удалена/);
    await click('nav','overview');
    await click('quality');
    assert.match(await text('#source-counts'),/A 0 · B 2 · операций 2/);
    await p.fill('#search','D0855');
    assert.match(await text('#source-counts'),/A 0 · B 1 · операций 1/);
    await p.fill('#search','');
    await click('gap-toggle');
    assert.match(await text('#source-counts'),/A 277 · B 279 · операций 279/);
    await click('nav','overview');
    await click('breakdown','groups');
    await click('group','gold');
    await click('next');
    const before=await text('.book');
    await click('days','30');
    await count(38);
    assert.equal(await text('.book'),before);
    await p.fill('#search','D0853');
    await click('days','30');
    await count(1);
    await click('return-view');
    await click('shift');
    await click('window','2');
    await click('days','7');
    await count(20);
    await click('return-view');
    await p.setViewportSize({width:360,height:800});
    for(let lang=0;lang<2;lang++){
      await click('cases');
      await p.selectOption('#case-number','5');
      const lanes=p.locator('dialog .lanes .card');
      assert.match(await lanes.nth(0).innerText(),/68[\s\S]+55\.5/);
      assert.match(await lanes.nth(1).innerText(),/60[\s\S]+980/);
      await fits();
      await p.selectOption('#case-number','6');
      assert.match(await lanes.nth(1).innerText(),/27[\s\S]+13[,.]74/);
      await click('case-alt','1');
      assert.match(await lanes.nth(1).innerText(),/28[\s\S]+14[,.]07/);
      await click('case-target','D0533');
      assert.match(await text('dialog'),/V1 S7-1 → V2 S7-2/);
      await fits();
      await click('close');
      await click('cases');
      await p.selectOption('#case-number','19');
      assert.match(await text('dialog'),/−62[,.]50 USD/);
      assert.doesNotMatch(await text('dialog'),/EUR\/USD/);
      await click('case-alt','1');
      assert.match(await text('dialog'),/N\/A USD/);
      await fits();
      await click('close');
      await click('lang');
    }
    assert.deepEqual(errors,[]);
    console.log(browser.version(),'UIA-001..009 offline OK, 12 risk layouts, RU/EN comparisons');
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
