/* Requires the validated local WARM-05 report. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
async function run(){
 const root=path.resolve(__dirname,'..','..','private');
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try {
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:1200}});
  const failures=[];
  const url=pathToFileURL(path.join(root,'TradeScope-Warmup.html')).href;
  page.on('pageerror',err=>failures.push(err.message));
  page.on('request',req=>{if(req.url()!==url)failures.push(req.url())});
  await page.goto(url);
  assert.deepEqual(failures,[]);
  assert.equal(await page.locator('#cards .lane').count(),30);
  assert.equal(await page.locator('tbody tr').count(),8);
  await page.screenshot({path:path.join(root,'Warmup-desktop.png'),fullPage:true});
  for (const index of [1,2,0]){
    await page.locator('#buttons button').nth(index).click();
    assert.equal(await page.locator('#buttons button').nth(index).getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('.lane span').first().innerText(),['EURUSD','USDCHF','NZDUSD'][index]);
  }
  await page.click('#lang');
  assert.match(await page.innerText('#title'),/Warming/);
  for (const width of [320,390,768,1024]){
    await page.setViewportSize({width,height:890});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await page.setViewportSize({width:390,height:844});
  await page.click('#lang');
  await page.screenshot({path:path.join(root,'Warmup-mobile.png'),fullPage:true});
  assert.deepEqual(failures,[]);
  console.log('Offline WARM-05 OK, Edge '+browser.version());
 } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
