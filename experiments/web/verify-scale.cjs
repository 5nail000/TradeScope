/* Requires an already generated private LOAD-03 report. No network. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
async function run(){
 const root=path.resolve(__dirname,'..','..','private');
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try {
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:1100}});
  const failures=[];
  const url=pathToFileURL(path.join(root,'TradeScope-Load.html')).href;
  page.on('pageerror',err=>failures.push(err.message));
  page.on('request',req=>{if(req.url()!==url)failures.push(req.url())});
  await page.goto(url);
  assert.deepEqual(failures,[]);
  assert.equal(await page.locator('#bars .bar').count(),10);
  assert.equal(await page.locator('tbody tr').count(),8);
  assert.equal(await page.locator('polyline').count(),2);
  await page.screenshot({path:path.join(root,'Load-desktop.png'),fullPage:true});
  const old=await page.innerText('#cards');
  await page.click('#private');
  assert.notEqual(await page.innerText('#cards'),old);
  await page.focus('#time');
  await page.keyboard.press('End');
  assert.match(await page.innerText('#cursor'),/Выгружены/);
  await page.click('#lang');
  assert.match(await page.innerText('#title'),/Ten collectors/);
  for (const width of [320,390,768,1024]){
    await page.setViewportSize({width,height:890});
    await page.click('#plot');
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await page.setViewportSize({width:390,height:844});
  await page.click('#ram');
  await page.screenshot({path:path.join(root,'Load-mobile.png'),fullPage:true});
  assert.deepEqual(failures,[]);
  console.log('Offline LOAD-03 OK, Edge '+browser.version());
 } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
