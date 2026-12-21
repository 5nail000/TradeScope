/* HISTORY-15. Drill through the closed ledger to exact synthetic ticks offline. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const preview=process.argv.includes('--preview');
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const target=path.join(dir,'TradeScope-Excursions.html'),url=pathToFileURL(target).href;
  const html=fixture(false,'excursions');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1040}});
    const issues=[];
    page.setDefaultTimeout(5000);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',req=>{if(req.url()!==url)issues.push('External request');});
    const text=sel=>page.locator(sel).innerText();
    const click=(key,val)=>page.locator('[data-k="'+key+'"]'+(val?'[data-v="'+val+'"]':'')).first().click();
    const card=()=>text('.excursion-card');
    const fit=async()=>{
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
    };
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(target,html+'\n');
      await page.goto(url);
    }else await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.equal(await text('.excursion-summary strong'),'3 / 6');
    await click('position','106');
    assert.equal(await text('.mae strong'),'0 пт');
    assert.equal(await text('.mfe strong'),'1 пт');
    assert.match(await text('.booked'),/−1,00/);
    await click('close');
    await click('bucket','winners');
    assert.equal(await text('.excursion-summary strong'),'2 / 3');
    assert.equal(await page.locator('.book tbody tr').count(),3);
    assert.equal(await page.locator('.book tbody tr[data-v="106"]').count(),0);
    assert.match(await text('tr[data-v="102"] .excursion-cell'),/Неполные/);
    await click('position','101');
    assert.match(await card(),/SELL · Ask/);
    assert.match(await card(),/Полное покрытие/);
    assert.match(await text('.mae'),/50 пт[\s\S]*0,50[\s\S]*100,50[\s\S]*10:00:07.250 · #2/);
    assert.match(await text('.mfe'),/300 пт[\s\S]*97,00/);
    assert.match(await text('.booked'),/\+120,00/);
    await page.locator('.excursion-card summary').click();
    assert.equal(await page.locator('.tick-row').count(),5);
    assert.equal(await page.locator('.tick-row').filter({hasText:'10:00:07.250'}).count(),2);
    await fit();
    if(preview)await page.locator('#detail').screenshot({path:path.join(dir,'excursions.png')});
    await click('close');
    await click('position','102');
    assert.match(await card(),/Только наблюдаемые[\s\S]*Неполная группа[\s\S]*N\/A/);
    assert.equal(await text('.mae strong'),'10 пт');
    assert.match(await text('.booked'),/\+120,00/);
    await click('close');
    await click('bucket','closed');
    await click('position','104');
    assert.match(await card(),/Нет тиков/);
    assert.equal(await text('.mae strong'),'N/A пт');
    await click('close');
    await click('position','105');
    assert.match(await card(),/Размер пункта неизвестен/);
    assert.match(await text('.mae'),/В цене · 0$/);
    assert.match(await text('.mfe'),/В цене · 0,15/);
    await click('close');
    await click('lang');
    await click('theme');
    for(const width of [768,360]){
      await page.setViewportSize({width,height:800});
      await click('position','102');
      assert.match(await card(),/Observed only[\s\S]*Incomplete tick group/);
      await page.locator('.excursion-card summary').click();
      await fit();
      if(preview&&width===360)await page.screenshot({path:path.join(dir,'excursions-mobile.png')});
      await click('close');
    }
    await click('period','day');
    assert.equal(await text('.excursion-summary strong'),'1 / 1');
    await click('bucket','earlier');
    await click('position','103');
    assert.match(await card(),/BUY · Bid/);
    assert.match(await text('.mae'),/25 pts[\s\S]*99.75[\s\S]*2024-01-01 23:59:55.100/);
    assert.match(await text('.mfe'),/40 pts[\s\S]*100.40[\s\S]*2024-01-02 00:00:01.000/);
    assert.equal(await page.locator('.execution').count(),3);
    await fit();
    await click('close');
    await page.setContent(fixture(false,'quotes'));
    await click('page','deals');
    await click('position','17');
    assert.equal(await page.locator('.excursion-card').count(),0);
    assert.match(await text('.unmeasured'),/MAE\/MFE недоступны/);
    assert.deepEqual(issues,[]);
    console.log('HISTORY-15 passed: closed, winners, coverage, ticks, partial exit, midnight, RU/EN, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
