/* HISTORY-12. First-fill components on a fixed synthetic series. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const preview=process.argv.includes('--preview');
  const dir=path.resolve(__dirname,'../../private/order-demo');
  const target=path.join(dir,'TradeScope-ExecutionQuality.html');
  const url=pathToFileURL(target).href;
  const html=fixture(false,'prices');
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
    const values=()=>page.locator('.price-summary strong').allTextContents();
    const open=async (id,source='.price-summary')=>{
      await page.locator(source+' button[data-order="'+id+'"]').click();
      assert.equal(await page.locator('.focused-order').getAttribute('data-order'),id);
      assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
      return page.locator('.focused-order .quote-detail[open] .price-detail .pair b').allTextContents();
    };
    if(preview){
      fs.mkdirSync(dir,{recursive:true});
      fs.writeFileSync(target,html+'\n');
      await page.goto(url);
    }else await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.ok(await fit());
    assert.deepEqual(await values(),['+2 пт','+8 пт','+10 пт']);
    if(preview)await page.screenshot({path:path.join(dir,'prices.png')});
    assert.deepEqual(await open('41'),['+2','+8','+10']);
    assert.deepEqual(await page.locator('.focused-order .basis b').allTextContents(),['1,09990','1,09992']);
    await click('close');
    await click('block','1');
    assert.deepEqual(await values(),['+8 пт','+2 пт','+10 пт']);
    assert.deepEqual(await open('21'),['+8','+2','+10']);
    await click('close');
    await click('spreadCase','gaps');
    assert.deepEqual(await values(),['N/A','N/A','N/A']);
    assert.equal(await page.locator('.price-summary button').count(),0);
    await click('block','2');
    assert.match(await text('.price-summary'),/18\/20/);
    assert.deepEqual(await open('41','.spread-gaps'),['N/A','0','N/A']);
    await click('close');
    assert.deepEqual(await open('42','.spread-gaps'),['N/A','N/A','0']);
    await click('close');
    await click('spreadCase','wide');
    assert.deepEqual(await values(),['0 пт','0 пт','0 пт']);
    assert.match(await text('.spread-summary'),/10 пт → 30 пт/);
    await click('spreadCase','price');
    await page.setViewportSize({width:360,height:800});
    assert.ok(await fit());
    await click('lang');
    await click('theme');
    assert.deepEqual(await values(),['+2 pt','+8 pt','+10 pt']);
    assert.match(await text('.price-summary'),/Request price unknown/);
    assert.ok(await fit());
    await page.locator('.price-summary').evaluate(e=>e.scrollIntoView({block:'center'}));
    if(preview)await page.screenshot({path:path.join(dir,'prices-mobile.png')});
    assert.deepEqual(await open('41'),['+2','+8','+10']);
    await click('close');
    await click('orderView','distribution');
    await click('orderView','study');
    assert.deepEqual(await values(),['+2 pt','+8 pt','+10 pt']);
    assert.deepEqual(issues,[]);
    console.log('HISTORY-12 passed: costs in points, coverage, first fill, RU/EN, mobile, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
