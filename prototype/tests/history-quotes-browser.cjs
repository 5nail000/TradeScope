/* HISTORY-10. No connection to a broker or access to saved trade history. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const preview=process.argv.includes('--preview');
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const target=path.join(dir,'TradeScope-Quotes.html');
  const url=pathToFileURL(target).href;
  const html=fixture(false,'quotes');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1040}});
    const issues=[];
    page.setDefaultTimeout(6000);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',req=>{if(req.url()!==url)issues.push('External request');});
    const click=(key,val)=>page.locator('[data-k="'+key+'"]'+(val?'[data-v="'+val+'"]':'')).first().click();
    const text=sel=>page.locator(sel).innerText();
    const fit=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
    const metrics=()=>page.locator('.quote-metrics strong').allTextContents();
    const states=()=>page.locator('.quote-report .quote-event').evaluateAll(nodes=>nodes.map(n=>n.dataset.state));
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(target,html+'\n');
      await page.goto(url);
    }else await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.ok(await fit());
    assert.deepEqual(await states(),['ok','ok','ok']);
    assert.deepEqual(await metrics(),['100,116','+0,068','+0,016','N/A']);
    assert.deepEqual(await page.locator('.quote-report .basis b').allTextContents(),['100,20','100,18','100,10']);
    assert.deepEqual(await page.locator('.quote-report .quote-event').evaluateAll(nodes=>
      nodes.map(n=>Array.from(n.querySelectorAll('.pair b'),b=>b.innerText).slice(0,3))),
      [['0,02','09:00:59.998','2 мс'],['0,03','09:01:00.019','1 мс'],['0,05','09:01:01.016','4 мс']]);
    if(preview)await page.screenshot({path:path.join(dir,'quotes.png')});
    await click('position','17');
    assert.equal(await page.locator('.focused-order').getAttribute('data-order'),'21');
    await page.locator('.focused-order summary').click();
    assert.match(await text('.focused-order .quote-detail'),/100,116/);
    assert.equal(await page.locator('.focused-order .quote-event').count(),3);
    await click('close');
    await click('quoteId','10');
    assert.deepEqual(await metrics(),['100,03','+0,04','−0,01','N/A']);
    assert.deepEqual(await page.locator('.quote-report .basis b').allTextContents(),['100,00','100,04']);
    await click('quoteId','30');
    assert.deepEqual(await states(),['future','stale']);
    assert.deepEqual(await metrics(),['100,00','N/A','N/A','N/A']);
    assert.match(await text('.quote-report'),/11 мс/);
    await click('quoteId','31');
    assert.deepEqual(await states(),['ambiguous','ok','gap']);
    assert.equal(await page.locator('.quote-report .quote-event[data-state=ok] .pair b').first().innerText(),'0,00');
    assert.deepEqual(await metrics(),['100,00','N/A','N/A','N/A']);
    await click('quoteId','40');
    assert.deepEqual(await states(),['missing','missing']);
    await click('lang');
    await click('theme');
    await page.setViewportSize({width:360,height:800});
    for(const id of ['40','31','30','10','21']){
      await click('quoteId',id);
      assert.ok(await fit(),id);
    }
    assert.deepEqual(await metrics(),['100.116','+0.068','+0.016','N/A']);
    assert.match(await text('.quote-report'),/Quote time/);
    if(preview)await page.screenshot({path:path.join(dir,'quotes-mobile.png')});
    await click('position','17');
    await page.locator('.focused-order summary').click();
    assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
    await click('close');
    await click('orderView','distribution');
    await click('position','17');
    assert.equal(await page.locator('.quote-detail').count(),2);
    await click('close');
    await click('orderView','quotes');
    await click('lang');
    assert.ok(await fit());
    await click('page','audit');
    assert.match(await text('main'),/108,60/);
    await page.setContent(fixture(false,'distribution_sample'));
    assert.equal(await page.locator('[data-v=quotes]').count(),0);
    assert.deepEqual(issues,[]);
    console.log('HISTORY-10 passed: 5 orders, BUY/SELL, partial fills, missing quotes, RU/EN, mobile, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
