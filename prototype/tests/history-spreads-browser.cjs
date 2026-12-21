/* HISTORY-11. Fixed synthetic latency series, alternate quote streams. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const preview=process.argv.includes('--preview');
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const target=path.join(dir,'TradeScope-Spreads.html');
  const url=pathToFileURL(target).href;
  const html=fixture(false,'spreads');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1040}});
    const issues=[];
    page.setDefaultTimeout(5000);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',req=>{if(req.url()!==url)issues.push('External request');});
    const click=(key,val)=>page.locator('[data-k="'+key+'"]'+(val?'[data-v="'+val+'"]':'')).first().click();
    const text=sel=>page.locator(sel).innerText();
    const fit=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
    const values=()=>page.locator('.spread-values strong').allTextContents();
    const verifyOrder=async (id,states,from='.spread-gaps')=>{
      await page.locator(from+' button[data-order="'+id+'"]').click();
      assert.equal(await page.locator('.focused-order').getAttribute('data-order'),id);
      const events=page.locator('.focused-order .quote-detail[open] .quote-event');
      assert.deepEqual(await events.evaluateAll(nodes=>nodes.map(n=>n.dataset.state)),states);
      assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
    };
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(target,html+'\n');
      await page.goto(url);
    }else await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.ok(await fit());
    const verdict='Устойчивый сдвиг · +935 мс';
    assert.equal(await text('.shift-result'),verdict);
    assert.deepEqual(await values(),['10 пт → 30 пт','+20 пт','20 / 20']);
    assert.deepEqual(await page.locator('.spread-line b').allTextContents(),['10','10','10','30','10','30']);
    if(preview)await page.screenshot({path:path.join(dir,'spreads.png')});
    await click('spreadCase','stable');
    assert.equal(await text('.shift-result'),verdict);
    assert.deepEqual(await values(),['10 пт → 10 пт','0 пт','0 / 20']);
    await click('block','0');
    await click('spreadCase','wide');
    assert.match(await text('.shift-result'),/База/);
    assert.deepEqual(await values(),['10 пт → 10 пт','0 пт','0 / 20']);
    await click('block','1');
    await click('spreadCase','gaps');
    assert.match(await text('.shift-result'),/Рост в одном окне · \+935/);
    assert.deepEqual(await values(),['N/A → N/A','N/A','N/A']);
    assert.deepEqual(await page.locator('.spread-caption small').allTextContents(),['20/20','0/20','18/20']);
    await verifyOrder('21',['gap','gap']);
    await click('close');
    await click('block','2');
    assert.equal(await text('.shift-result'),verdict);
    assert.deepEqual(await values(),['10 пт → 30 пт','+20 пт','18 / 18']);
    await verifyOrder('41',['stale','ok']);
    assert.match(await text('.focused-order .quote-detail'),/11 мс/);
    await click('close');
    await verifyOrder('43',['ok','ok'],'tr');
    assert.deepEqual(await page.locator('.focused-order .quote-pair b').allTextContents(),
      ['1,09990','1,10000','1,09970','1,10000']);
    await click('close');
    await page.setViewportSize({width:360,height:800});
    assert.ok(await fit());
    if(preview){
      await page.evaluate(()=>scrollTo(0,0));
      await page.screenshot({path:path.join(dir,'spreads-mobile.png')});
    }
    await click('lang');
    await click('theme');
    assert.match(await text('.shift-result'),/Sustained shift/);
    assert.match(await text('.spread-gaps'),/Stale quote/);
    await verifyOrder('42',['ok','gap']);
    assert.match(await text('.focused-order .quote-detail'),/Feed gap/);
    await click('close');
    for(const mode of ['stable','wide','gaps']){
      await click('spreadCase',mode);
      assert.ok(await fit(),mode);
    }
    await click('orderView','distribution');
    assert.equal(await page.locator('.spread-summary').count(),0);
    await click('orderView','study');
    assert.deepEqual(await values(),['10 pt → 30 pt','+20 pt','18 / 18']);
    assert.deepEqual(issues,[]);
    console.log('HISTORY-11 passed: fixed windows, paired spreads, coverage, order details, RU/EN, mobile, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
