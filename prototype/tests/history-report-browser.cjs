/* Offline export from a synthetic day. No browser profile or files from the owner. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'tradescope-selection-'));
  const preview=process.argv.includes('--preview');
  const output=path.resolve(__dirname,'../../private/order-demo');
  const file=path.join(dir,'source.html'),report=path.join(dir,'report.html');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const source=fixture(false,'day');
    fs.writeFileSync(file,source);
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1040}});
    const issues=[];
    const monitor=(p,target)=>{
      p.setDefaultTimeout(7500);
      p.on('pageerror',err=>issues.push(err.message));
      p.on('request',req=>{if(req.url()!==pathToFileURL(target).href)issues.push(req.url().slice(0,40));});
    };
    monitor(page,file);
    await page.goto(pathToFileURL(file).href);
    const click=selector=>page.locator(selector).first().click();
    const text=selector=>page.locator(selector).innerText();
    await click('[data-k=directory]');
    await page.locator('#aliases [name=name]').fill('CONTROL_LABEL<script>');
    await click('#aliases button.primary');
    await click('[data-k=close]');
    await page.locator('[data-filter=sym]').selectOption('OPEN-BUY');
    assert.match(await text('.risk-snapshot .swap-notice'),/Проверьте своп[\s\S]*· 1/);
    await page.locator('.risk-snapshot summary').click();
    assert.match(await text('.risk-item[data-v="302"]'),/Совпадает[\s\S]*N\/A[\s\S]*своп до смены отчётных суток/);
    await click('.review-report');
    assert.match(await text('.report-preview .swap-notice'),/Проверьте своп · P1\./);
    assert.match(await text('.report-preview'),/−3,50/);
    assert.match(await text('.report-history'),/· 0/);
    assert.match(await text('.report-unique'),/· 2/);
    assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
    assert.equal(await page.locator('.report-preview details').count(),1);
    await click('.report-broad');
    assert.match(await text('#detail [role=alert]'),/пять операций/);
    assert.equal(await page.locator('.save-report,.report-preview').count(),0);
    await click('.report-detail');
    const data=await page.locator('.report-preview .report').textContent();
    const download=page.waitForEvent('download');
    await click('.save-report');
    await (await download).saveAs(report);
    const html=fs.readFileSync(report,'utf8');
    assert.doesNotMatch(html,/CONTROL_LABEL|Tickmill|OPEN-|LAB-BUY|LAB-SELL|#302|13020|13021|Magic 101|<script|https?:|localStorage|336,50|338,00/i);
    assert.match(html,/DEMO \/ SYNTHETIC DATA/);
    assert.match(html,/−3,50/);
    assert.match(html,/Сверка с тиком/);
    assert.match(html,/Совпало[\s\S]*Своп до смены отчётных суток/);
    assert.doesNotMatch(html,/Уникальные пары|локальными выгрузками|разность итогов/);
    await click('[data-k=close]');
    await click('.review-report');
    assert.match(await text('.report-history'),/· 1/);
    await click('[data-k=close]');
    await page.locator('[data-filter=sym]').selectOption('OPEN-SELL');
    assert.equal(await page.locator('.risk-snapshot .swap-notice').count(),0);
    await click('.review-report');
    assert.doesNotMatch(await page.locator('.report-preview').textContent(),/Проверьте своп|Своп до смены/);
    await click('[data-k=close]');
    await page.locator('[data-filter=sym]').selectOption('');
    await click('[data-k=lang]');
    await click('.review-report');
    assert.match(await text('.report-preview'),/\+7.50/);
    assert.match(await text('.report-preview .swap-notice'),/Check swap · P\d+\./);
    assert.match(await page.locator('.report-preview').textContent(),/Mismatch[\s\S]*Unverified|Unverified[\s\S]*Mismatch/);
    assert.equal(await page.locator('.report-preview details').count(),6);
    await click('.report-broad');
    assert.match(await text('#detail [role=alert]'),/overlap/);
    assert.equal(await page.locator('.save-report,.report-preview').count(),0);
    await click('[data-k=close]');
    await click('[data-k=older]');
    await click('.review-report');
    assert.match(await text('.report-preview'),/Both boundary snapshots required/);
    assert.equal(await page.locator('.report-preview .swap-notice').count(),0);
    assert.match(await page.locator('.report-preview').textContent(),/No historical quotes/);
    await click('[data-k=close]');
    await page.evaluate(()=>localStorage.setItem('tradescope.synthetic.day.issued.v1','invalid'));
    await click('.review-report');
    assert.equal(await page.locator('.save-report').count(),0);
    assert.match(await text('#detail [role=alert]'),/Export unavailable/);
    assert.equal(fs.readFileSync(report,'utf8'),html);
    const reader=await browser.newPage({offline:true,javaScriptEnabled:false,viewport:{width:360,height:800}});
    monitor(reader,report);
    await reader.goto(pathToFileURL(report).href);
    assert.equal(await reader.locator('.report').textContent(),data);
    await reader.locator('summary').click();
    assert.match(await reader.locator('details').innerText(),/11:59:50.000[\s\S]*11:59:53.000/);
    assert.equal(await reader.locator('script,form,a,iframe,link,input').count(),0);
    for(const width of [360,768,1360]){
      await reader.setViewportSize({width,height:900});
      assert.ok(await reader.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    assert.deepEqual(issues,[]);
    if(preview){
      fs.mkdirSync(output,{recursive:true});
      fs.writeFileSync(path.join(output,'TradeScope-Selection.html'),html);
      await reader.screenshot({path:path.join(output,'selection.png'),fullPage:true});
    }
    const context=await browser.newContext({offline:true,viewport:{width:360,height:800}});
    const owner=await context.newPage();
    monitor(owner,file);
    await owner.goto(pathToFileURL(file).href);
    const openSummary=async p=>{
      await p.locator('.review-report').click();
      await p.locator('.report-broad').click();
    };
    await openSummary(owner);
    const second=await context.newPage();
    monitor(second,file);
    await second.goto(pathToFileURL(file).href);
    await openSummary(second);
    const expected=await owner.locator('.report-preview .report').textContent();
    assert.match(expected,/5–9/);
    assert.match(expected,/\[0, 500\) USD/);
    assert.ok(await owner.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
    const saved=owner.waitForEvent('download');
    await owner.locator('.save-report').click();
    const summary=await saved;
    assert.equal(summary.suggestedFilename(),'TradeScope-Summary.html');
    await summary.saveAs(report);
    const bytes=fs.readFileSync(report,'utf8');
    assert.doesNotMatch(bytes,/своп|swap/i);
    assert.doesNotMatch(bytes,/2024-|\d\d:\d\d|15[.,]00|7[.,]50|OPEN-|LAB-|<details|<script|https?:|localStorage|Magic|EA 1|уникальные пары/i);
    await second.locator('.save-report').click();
    assert.match(await second.locator('#detail [role=alert]').innerText(),/заблокирована/);
    assert.equal(await second.locator('.save-report,.report-preview').count(),0);
    await reader.reload();
    assert.equal(await reader.locator('.report').textContent(),expected);
    assert.equal(await reader.locator('details,script,form,a,iframe,link,input').count(),0);
    for(const width of [1360,768,360]){
      await reader.setViewportSize({width,height:900});
      assert.ok(await reader.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    assert.deepEqual(issues,[]);
    if(preview){
      fs.writeFileSync(path.join(output,'TradeScope-Summary.html'),bytes);
      await reader.screenshot({path:path.join(output,'summary.png'),fullPage:true});
    }
    console.log('HISTORY-31/32 passed: detail, summary, limits, stale preview, offline, scripts disabled, RU/EN, mobile');
  }finally{
    await browser.close();
    for(const target of [file,report])if(fs.existsSync(target))fs.unlinkSync(target);
    fs.rmdirSync(dir);
  }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
