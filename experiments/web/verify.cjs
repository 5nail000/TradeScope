/* Offline acceptance, POC-013. Pass an installed Playwright module via NODE_PATH. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const os=require('node:os');

async function run(name,runNumber) {
    const tmp=await fs.mkdtemp(path.join(os.tmpdir(),'ts-preview-'));
    const file=path.join(tmp,'index.html');
    const source=path.resolve(__dirname,'..','preview',name+'.html');
    await fs.copyFile(source,file);
    const url=pathToFileURL(file).href;
    let browser;
    try {
        browser=await chromium.launch({channel:'msedge',headless:true});
        const context=await browser.newContext({offline:true,viewport:{width:1440,height:940}});
        const page=await context.newPage();
        const errors=[], external=[];
        page.setDefaultTimeout(5000);
        page.on('pageerror',err=>errors.push(err.message));
        page.on('request',req=>{if(req.url()!==url)external.push(req.url())});
        page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text())});
        await page.goto(url);
        await page.waitForSelector('#ea');
        const ready=Math.round(await page.evaluate(()=>performance.now()));
        assert.ok(await page.locator('#curve svg').isVisible());
        const report=name.endsWith('Report');
        const net=await page.locator('.kpi .value').first().innerText();
        assert.equal(net.replace(/[^0-9]/g,''),report?'100113':'207515');
        const size=await page.locator('#ea option').count();
        assert.equal(size,report?4:13);
        assert.equal(await page.locator('#account option').count(),report?1:2);
        if(runNumber===1){
            const snap=async suffix=>page.screenshot({path:path.resolve(__dirname,'..','..','private',name+suffix+'.png')});
            await snap('-desktop');
            await page.click('#seeShift');
            assert.equal(await page.locator('#table .pill').first().innerText(),'60');
            await page.click('tbody tr:first-child');
            assert.ok((await page.innerText('dialog')).includes('P99'));
            await page.click('#close');
            await page.click('[data-nav="3"]');
            await page.click('#seeRisk');
            assert.equal(await page.locator('#ticks .between').count(),5);
            await page.keyboard.press('Escape');
            await page.click('#language');
            await page.click('#theme');
            await page.click('[data-nav="0"]');
            await page.click('tbody tr:first-child');
            assert.equal(await page.locator('nav .active').innerText(),'Trades');
            await page.click('#reset');
            await page.fill('#find','Breakout');
            await page.click('tbody tr:first-child');
            assert.match(await page.innerText('dialog'),/Breakout Pro/);
            await page.click('#close');
            await page.click('[data-nav="4"]');
            await page.click('[data-nav="0"]');
            await page.selectOption('#ea','0');
            await page.selectOption('#symbol','XAUUSD');
            assert.ok(await page.locator('.empty').isVisible());
            await page.click('#reset');
            await page.setViewportSize({width:390,height:844});
            await page.click('[data-nav="0"]');
            assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
            await snap('-mobile');
            await page.click('#seeShift');
            await page.click('tbody tr:first-child');
            assert.ok(await page.locator('dialog .demo').isVisible());
            await page.click('#close');
            await page.click('[data-nav="3"]');
            await page.click('#seeRisk');
            assert.equal(await page.locator('#ticks .between').count(),5);
        }
        assert.deepEqual(errors,[]);
        assert.deepEqual(external,[]);
        console.log(name,runNumber,browser.version(),ready,'ms, no external requests');
    } finally {
        if(browser)await browser.close();
        await fs.unlink(file);
        await fs.rmdir(tmp);
    }
}

(async()=>{
    for(const name of ['TradeScope','TradeScope-Report']){
        for(let i=1;i<=3;i++)await run(name,i)
    }
})().catch(err=>{console.error(err);process.exitCode=1});
