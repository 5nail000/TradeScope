/* HISTORY-16. Distribution -> closed cohort -> exact synthetic tick. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const preview=process.argv.includes('--preview');
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const target=path.join(dir,'TradeScope-Ranges.html'),url=pathToFileURL(target).href;
  const html=fixture(false,'ranges');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1040}});
    const issues=[];
    page.setDefaultTimeout(5000);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',req=>{if(req.url()!==url)issues.push('External request');});
    const text=sel=>page.locator(sel).innerText();
    const click=(key,val)=>page.locator('[data-k="'+key+'"]'+(val===undefined?'':'[data-v="'+val+'"]')).first().click();
    const range=key=>click('riskRange',key);
    const symbol=value=>page.locator('[data-filter="sym"]').selectOption(value);
    const reason=value=>page.locator('[data-filter="finalExit"]').selectOption(value);
    const coverage=()=>text('.excursion-summary strong');
    const chart=key=>page.locator('.excursion-chart.'+key+' b').allTextContents();
    const ids=()=>page.locator('.book tbody tr').evaluateAll(nodes=>nodes.map(n=>n.dataset.v).sort());
    const fit=async()=>{
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.ok(await page.locator('.excursion-summary').evaluate(d=>d.scrollWidth<=d.clientWidth));
    };
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(target,html+'\n');
      await page.goto(url);
    }else await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.equal(await coverage(),'12 / 14');
    assert.deepEqual(await chart('down'),['2','2','2','3','2','1']);
    assert.deepEqual(await chart('up'),['1','3','2','3','1','2']);
    const net=await text('[data-result="closed"] strong');
    assert.equal(net,'+73,00');
    await fit();
    if(preview)await page.locator('.excursion-summary').screenshot({path:path.join(dir,'ranges.png')});
    for(const [metric,bins] of Object.entries({
      mae:[[201,202],[203,204],[205,206],[207,208,209],[210,211],[212]],
      mfe:[[211],[202,206,209],[201,203],[204,205,210],[207],[208,212]]
    })){
      for(const [i,group] of bins.entries()){
        await range(metric+i);
        assert.deepEqual(await ids(),group.map(String));
        assert.equal(await text('[data-result="closed"] strong'),net);
      }
    }
    await range('skip-no_ticks');
    assert.deepEqual(await ids(),['213']);
    await range('skip-partial_group');
    assert.deepEqual(await ids(),['214']);
    await click('position','214');
    assert.match(await text('.excursion-card'),/Только наблюдаемые/);
    await click('close');
    await range('');
    assert.equal((await ids()).length,14);
    await click('bucket','winners');
    assert.equal(await coverage(),'8 / 10');
    await range('mae3');
    assert.deepEqual(await ids(),['207','208']);
    await click('positionSort','cash');
    assert.deepEqual(await ids(),['207','208']);
    await range('mae5');
    await click('position','212');
    assert.match(await text('.mae'),/240 пт[\s\S]*Ask 102,40/);
    assert.match(await text('.booked'),/\+12,00/);
    await page.locator('.excursion-card summary').click();
    assert.match(await page.locator('.tick-row').first().innerText(),/MAE[\s\S]*102,40/);
    await click('close');
    assert.deepEqual(await ids(),['212']);
    await click('lang');
    await click('theme');
    assert.match(await text('.book .heading'),/Profitable.*MAE.*200 pts/);
    await range('');
    await reason('5');
    assert.deepEqual(await ids(),['208','212']);
    assert.equal(await coverage(),'2 / 2');
    assert.equal(await text('[data-result="closed"] strong'),'+73.00');
    await reason('4');
    assert.equal((await ids()).length,0);
    await click('bucket','losers');
    assert.deepEqual(await ids(),['204','211']);
    await reason('');
    assert.deepEqual(await ids(),['204','209','211']);
    await click('bucket','flatRows');
    assert.deepEqual(await ids(),['205']);
    await click('bucket','closed');
    await range('mfe5');
    await symbol('');
    assert.match(await text('.excursion-summary'),/Select one symbol/);
    assert.equal((await ids()).length,20);
    await symbol('LAB-PRICE');
    assert.equal(await coverage(),'0 / 1');
    assert.match(await text('.excursion-summary'),/Unknown point size/);
    assert.equal(await page.locator('.excursion-chart').count(),0);
    await symbol('LAB-RANGE');
    for(const width of [768,360]){
      await page.setViewportSize({width,height:800});
      await fit();
      await range('mfe5');
      assert.deepEqual(await ids(),['208','212']);
      await click('position','208');
      assert.match(await text('.mfe'),/200 pts/);
      await click('close');
      await range('');
    }
    if(preview)await page.locator('.excursion-summary').screenshot({path:path.join(dir,'ranges-mobile.png')});
    await click('period','day');
    assert.equal(await page.locator('.excursion-chart').count(),0);
    await click('older');
    assert.equal(await coverage(),'12 / 14');
    await symbol('LAB-BUY');
    await click('newer');
    await reason('5');
    await click('bucket','earlier');
    assert.equal(await coverage(),'1 / 1');
    await range('mae2');
    assert.deepEqual(await ids(),['103']);
    await click('position','103');
    assert.match(await text('.mae'),/2024-01-01 23:59:55.100/);
    assert.equal(await page.locator('.execution').count(),3);
    await click('close');
    assert.deepEqual(issues,[]);
    console.log('HISTORY-16 passed: both histograms, 12 bins, exclusions, net groups, filters, ticks, RU/EN, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
