/* Offline LAT-02 controls. No data uploads or requests to MT5. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
async function verify(){
    const url=pathToFileURL(path.resolve(__dirname,'../preview/TradeScope-Latency.html')).href;
    const browser=await chromium.launch({channel:'msedge',headless:true});
    try{
        const context=await browser.newContext({offline:true});
        const page=await context.newPage();
        const errors=[];
        page.setDefaultTimeout(5000);
        page.on('pageerror',e=>errors.push(e.message));
        page.on('request',req=>{if(req.url()!==url)errors.push(req.url())});
        await page.goto(url);
        const numbers=async()=> (await page.locator('#chart b').allTextContents()).map(s=>s==='N/A'?null:Number(s.replace(/\D/g,'')));
        for(const width of [1440,360]){
            await page.setViewportSize({width,height:850});
            for(const lang of ['ru','en']){
                assert.equal(await page.getAttribute('html','lang'),lang);
                for(const light of [false,true]){
                    assert.equal(await page.evaluate(()=>document.body.classList.contains('light')),light);
                    await page.click('#reset');
                    assert.deepEqual(await numbers(),[5,null,null]);
                    await page.check('#sender');
                    assert.deepEqual(await numbers(),[5,5,1005]);
                    for(const pause of [0,490,495,990,995,1500]){
                        await page.locator('#pause').evaluate((el,n)=>{el.value=n;el.dispatchEvent(new Event('input'))},pause);
                        assert.deepEqual(await numbers(),[5,5,pause+5]);
                        assert.equal(await page.locator('#decision b').getAttribute('class'),pause>=995?'alert':pause>=495?'warn':'good');
                    }
                    await page.uncheck('#sender');
                    assert.deepEqual(await numbers(),[5,null,null]);
                    for(const index of [0,1,2]){
                        await page.selectOption('#state',{index});
                        const values=await page.locator('#readings td:last-child').allTextContents();
                        assert.equal(values[0],index===2?'0':'100');
                        assert.equal(values[2]==='N/A',index!==0);
                        assert.deepEqual(values.slice(-2),['N/A','N/A']);
                        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
                    }
                    await page.click('#theme');
                }
                await page.click('#lang');
            }
        }
        assert.deepEqual(errors,[]);
        console.log('LAT-02 offline OK, both languages/themes, desktop and mobile, Edge',browser.version());
    }finally{await browser.close()}
}
verify().catch(e=>{console.error(e);process.exitCode=1});
