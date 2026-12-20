/* Offline check of a locally generated, aggregate-only QUEUE-01 report. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
async function verify(){
    const url=pathToFileURL(path.resolve(__dirname,'../../private/TradeScope-Observer.html')).href;
    const browser=await chromium.launch({channel:'msedge',headless:true});
    try{
        const page=await browser.newPage({offline:true});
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
                    for(let index=0;index<9;index++){
                        await page.selectOption('#case',{index});
                        for(const lane of ['combined','split']){
                            const numbers=await page.evaluate(([k,l])=>{
                                const v=data.stages[k][l];
                                return [v.received,v.attempts];
                            },[index,lane]);
                            const label=await page.innerText('#'+lane+' .big');
                            assert.deepEqual(label.split('/').map(s=>Number(s.replace(/\D/g,''))),numbers);
                        }
                        assert.equal(await page.locator('#model .sim b').count(),3);
                        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
                    }
                    await page.click('#theme');
                }
                await page.click('#lang');
            }
        }
        assert.deepEqual(errors,[]);
        console.log('72 views, RU/EN, offline Edge',browser.version());
    }finally{await browser.close()}
}
verify().catch(e=>{console.error(e);process.exitCode=1});
