/* Offline coverage replay, no broker or external requests. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
async function verify(){
    const url=pathToFileURL(path.resolve(__dirname,'../preview/TradeScope-Coverage.html')).href;
    const browser=await chromium.launch({channel:'msedge',headless:true});
    try{
        const context=await browser.newContext({offline:true});
        const page=await context.newPage();
        const errors=[];
        page.setDefaultTimeout(5000);
        page.on('pageerror',e=>errors.push(e.message));
        page.on('request',req=>{if(req.url()!==url)errors.push(req.url())});
        await page.goto(url);
        for(const width of [1440,360]){
            await page.setViewportSize({width,height:820});
            for(const lang of ['ru','en']){
                assert.equal(await page.getAttribute('html','lang'),lang);
                for(const light of [false,true]){
                    assert.equal(await page.evaluate(()=>document.body.classList.contains('light')),light);
                    await page.click('[data-step="0"]');
                    for(let i=0;i<6;i++){
                        if(i)await page.click('#next');
                        const text=await page.innerText('#mae');
                        assert.equal(text.split(' ')[0],['1','N/A','N/A','2','N/A','7'][i]);
                        assert.equal(await page.innerText('#total'),['+$17.00','N/A','+$17.00','+$17.00','N/A','−$2.00'][i]);
                        if(i===2)assert.match(await page.innerText('#quotes'),/120–140/);
                        assert.equal(await page.isDisabled('#next'),i===5);
                        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
                    }
                    await page.click('#back');
                    assert.equal(await page.innerText('#total'),'N/A');
                    await page.click('#theme');
                }
                await page.click('#lang');
            }
        }
        assert.deepEqual(errors,[]);
        console.log('48 states, RU/EN, desktop/mobile, both themes, offline Edge',browser.version());
    }finally{await browser.close()}
}
verify().catch(e=>{console.error(e);process.exitCode=1});
