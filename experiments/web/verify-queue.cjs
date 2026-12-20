/* Check the already generated local WARM-06 page without network access. */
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
  const url=pathToFileURL(path.join(root,'TradeScope-Queue.html')).href;
  page.on('pageerror',err=>failures.push(err.message));
  page.on('request',req=>{if(req.url()!==url)failures.push(req.url())});
  await page.goto(url);
  assert.deepEqual(failures,[]);
  assert.equal(await page.locator('#cards .lane').count(),20);
  assert.equal(await page.locator('tbody tr').count(),6);
  assert.equal(await page.locator('#cards strong').count(),10);
  await page.screenshot({path:path.join(root,'Queue-desktop.png'),fullPage:true});
  await page.focus('#time');
  await page.keyboard.press('End');
  for(const i of [1,2,3,4,5,0]){
    await page.locator('#cases button').nth(i).click();
    const counts=await page.locator('.big').allInnerTexts();
    assert.deepEqual(counts,i<2?['1 / 10','9 / 10']:['10 / 10','10 / 10']);
  }
  await page.click('#lang');
  assert.match(await page.innerText('#title'),/two slots/);
  await page.focus('#time');
  await page.keyboard.press('Home');
  await page.click('#play');
  await page.waitForFunction(()=>Number(document.getElementById('time').value)>500);
  await page.click('#play');
  for(const width of [320,390,768,1024]){
    await page.setViewportSize({width,height:890});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await page.setViewportSize({width:390,height:844});
  await page.click('#lang');
  await page.focus('#time');
  await page.keyboard.press('End');
  await page.screenshot({path:path.join(root,'Queue-mobile.png'),fullPage:true});
  assert.deepEqual(failures,[]);
  console.log('Offline WARM-06 OK, Edge '+browser.version());
 } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
