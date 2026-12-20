/* HISTORY-08. Offline v1/v2 fixtures only. */
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const html=fixture(false,'distribution_sample');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const preview=process.argv.includes('--preview');
  const issues=[];
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1000}});
    page.setDefaultTimeout(4500);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',()=>issues.push('External request'));
    const click=(key,v)=>page.locator('[data-k="'+key+'"]'+(v?'[data-v="'+v+'"]':'')).first().click();
    const counts=()=>page.locator('.histogram b').evaluateAll(nodes=>nodes.map(b=>Number(b.innerText)));
    const text=sel=>page.locator(sel).innerText();
    const fit=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
    const coverage=()=>text('.order-stats p b');
    const select=(k,v)=>page.locator('[data-filter="'+k+'"]').selectOption(v);
    await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.deepEqual(await counts(),[8,4,3,2,2,2,4]);
    assert.equal(await coverage(),'21 / 23');
    assert.match(await text('.order-stats'),/4 \/ 21 · 19,05/);
    assert.match(await text('.order-stats'),/2 \/ 21 · 9,52/);
    assert.deepEqual(await page.locator('.quantiles strong').evaluateAll(nodes=>nodes.map(b=>b.innerText.replace(/\s/g,''))),
      ['75мс','999мс','1000мс','1020мс']);
    assert.ok(await fit());
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      await page.screenshot({path:path.join(dir,'distribution.png')});
    }
    await click('bin','5');
    assert.equal(await page.locator('tbody tr').count(),2);
    assert.equal(await coverage(),'21 / 23');
    await click('position','17');
    assert.equal(await page.locator('.focused-order').getAttribute('data-order'),'10');
    await click('close');
    assert.equal(await page.locator('tbody tr').count(),2);
    await click('interval','full_ms');
    assert.equal(await coverage(),'20 / 23');
    await click('bin','reason-cancelled');
    assert.match(await text('tbody'),/#221/);
    await click('interval','done_ms');
    assert.equal(await coverage(),'23 / 23');
    await select('outcome','cancelled');
    assert.equal(await coverage(),'2 / 2');
    assert.equal(await page.locator('tbody tr[data-k=position]').count(),1);
    await select('outcome','');
    await click('interval','span_ms');
    assert.equal(await coverage(),'1 / 23');
    await click('scope','ea');
    assert.equal(await coverage(),'1 / 22');
    await select('leg','exit');
    await click('period','day');
    assert.match(await text('main'),/Нет регистраций/);
    await click('older');
    assert.equal(await coverage(),'0 / 10');
    assert.match(await text('.order-stats'),/N\/A/);
    await click('older');
    assert.equal(await coverage(),'1 / 1');
    assert.deepEqual(await counts(),[0,0,0,0,0,1,0]);
    await click('theme');
    await click('lang');
    await page.setViewportSize({width:360,height:800});
    assert.ok(await fit());
    await click('bin','5');
    await click('position','17');
    assert.equal(await page.locator('.focused-order').getAttribute('data-order'),'21');
    assert.equal(await page.locator('.execution .when small').filter({hasText:'outside period'}).count(),2);
    await click('close');
    await click('reset');
    assert.equal(await coverage(),'21 / 22');
    assert.match(await text('.order-summary'),/Latency distribution/);
    await click('lang');
    assert.ok(await fit());
    if(preview)await page.screenshot({path:path.join(dir,'distribution-mobile.png')});
    await click('page','deals');
    await click('page','orders');
    assert.equal(await coverage(),'21 / 22');
    await page.setContent(fixture(false,'snapshot'));
    assert.equal(await page.locator('nav [data-v=orders]').count(),0);
    await click('page','audit');
    assert.match(await text('main'),/N\/A/);
    assert.deepEqual(issues,[]);
    if(preview){
      const target=path.join(dir,'TradeScope-Execution.html');
      fs.writeFileSync(target,html+'\n');
      const saved=await browser.newPage({offline:true,viewport:{width:1360,height:1000}});
      const url=pathToFileURL(target).href;
      saved.on('pageerror',err=>issues.push(err.message));
      saved.on('request',req=>{if(req.url()!==url)issues.push('External request');});
      await saved.goto(url);
      assert.equal(await saved.locator('.order-stats p b').innerText(),'21 / 23');
      await saved.locator('[data-k=bin][data-v="5"]').click();
      await saved.locator('.rowOpen[data-order="10"]').click();
      await saved.locator('[data-k=close]').click();
      await saved.locator('[data-k=lang]').click();
      assert.equal(await saved.locator('tbody tr').count(),2);
      assert.deepEqual(issues,[]);
    }
    console.log('Offline synthetic v2 and v1 passed: coverage, buckets, exclusions, midnight, position, RU/EN, mobile.');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
