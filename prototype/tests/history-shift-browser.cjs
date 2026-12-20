/* HISTORY-09. Run the synthetic study in an isolated offline Edge instance. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const preview=process.argv.includes('--preview');
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const target=path.join(dir,'TradeScope-Shift.html');
  const url=pathToFileURL(target).href;
  const html=fixture(false,'study');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1000}});
    const issues=[];
    page.setDefaultTimeout(6000);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',req=>{if(req.url()!==url)issues.push('External request');});
    const click=(key,val)=>page.locator('[data-k="'+key+'"]'+(val?'[data-v="'+val+'"]':'')).first().click();
    const text=sel=>page.locator(sel).innerText();
    const fit=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
    const focus=()=>page.locator('.focused-order').getAttribute('data-order');
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(target,html+'\n');
      await page.goto(url);
    }else await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.ok(await fit());
    assert.match(await text('.shift-result'),/Устойчивый сдвиг · \+935 мс/);
    assert.match(await text('.shift-facts'),/20\/20 · 100/);
    assert.match(await text('.shift-facts'),/0\/20 · 0/);
    assert.match(await text('.shift-facts'),/3,2 мс/);
    assert.equal(await page.locator('tbody tr').count(),20);
    assert.deepEqual(await page.locator('.shift-windows strong').allTextContents(),['45 мс','980 мс','980 мс']);
    if(preview)await page.screenshot({path:path.join(dir,'shift.png')});
    await click('block','0');
    assert.match(await text('.shift-result'),/База/);
    await click('block','1');
    assert.match(await text('.shift-result'),/Рост в одном окне/);
    await click('position','21');
    assert.equal(await focus(),'21');
    assert.match(await text('.focused-order'),/980 мс/);
    await click('close');
    await click('series','isolated');
    assert.equal(await page.locator('.shift-windows button').count(),4);
    assert.match(await text('.shift-result'),/Сдвига нет/);
    assert.match(await text('.shift-facts'),/1\/20 · 5/);
    await page.locator('.spikes button').click();
    assert.equal(await focus(),'1040');
    await click('close');
    for(const i of ['2','3']){
      await click('block',i);
      assert.match(await text('.shift-result'),/Сдвига нет/);
      assert.equal(await page.locator('.spikes button').count(),0);
    }
    await click('series','partial');
    assert.match(await text('.shift-result'),/Окно неполное/);
    assert.match(await text('.shift-facts'),/19\/20/);
    assert.match(await text('.excluded'),/другой метод/);
    await page.locator('.excluded button').click();
    assert.equal(await focus(),'2060');
    await click('close');
    await click('series','unknown');
    assert.match(await text('.shift-result'),/Сравнение недоступно/);
    assert.match(await text('.excluded'),/версия, SET, сессия/);
    assert.equal(await page.locator('.quantiles strong').filter({hasText:'N/A'}).count(),4);
    await click('lang');
    await click('theme');
    await page.setViewportSize({width:360,height:800});
    assert.match(await text('.shift-result'),/unavailable/);
    for(const key of ['shift','partial','unknown','isolated']){
      await click('series',key);
      assert.ok(await fit(),key);
    }
    if(preview)await page.screenshot({path:path.join(dir,'shift-mobile.png')});
    await page.locator('.spikes button').click();
    assert.equal(await focus(),'1040');
    await click('close');
    await click('orderView','distribution');
    await click('period','day');
    assert.equal(await page.locator('.shift-study').count(),0);
    await click('orderView','study');
    assert.match(await text('.shift-result'),/No shift/);
    assert.equal(await page.locator('[data-filter=start]').count(),0);
    await click('series','shift');
    assert.match(await text('.shift-result'),/Sustained shift/);
    await click('lang');
    assert.ok(await fit());
    await page.setContent(fixture(false,'distribution_sample'));
    assert.equal(await page.locator('[data-k=orderView]').count(),0);
    assert.deepEqual(issues,[]);
    console.log('HISTORY-09 passed: four series, 20 orders per window, exclusions, focus and return, RU/EN, offline.');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
