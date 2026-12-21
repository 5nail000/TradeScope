/* HISTORY-55. Exercise the actual seven-file synthetic build in isolated offline profiles. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

const folder=path.resolve(__dirname,'../dist/history-lab');
const source=name=>pathToFileURL(path.join(folder,name+'.html')).href;
const errors=[];
function monitor(page,allowed){
  page.setDefaultTimeout(9000);
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(!allowed.includes(r.url().split('#')[0]))errors.push('Unexpected request');});
}

async function run(){
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'tradescope-revision-reports-'));
  try{
    const reader=await browser.newPage({offline:true,javaScriptEnabled:false,viewport:{width:360,height:900}});
    const targets=[];
    monitor(reader,targets);
    for(const lang of ['ru','en']){
      const url=name=>source(name)+'#'+lang+'-light';
      const number=s=>lang==='ru'?s.replace('.',','):s;
      const evidence=new Set();
      async function open(context,name){
        const page=await context.newPage();
        monitor(page,[source(name)]);
        await page.goto(url(name));
        const ids=await page.locator('.day-revisions .floating-row small').allTextContents();
        assert.equal(ids.length,2);
        for(const id of ids){
          assert.match(id,/^[a-f0-9]{12}$/);
          evidence.add(id);
        }
        assert.equal(evidence.size,2);
        return page;
      }
      async function save(page,label,broad){
        const preview=await page.locator('.report-preview .report').textContent();
        const pending=page.waitForEvent('download');
        await page.locator('.save-report').click();
        const download=await pending;
        assert.equal(download.suggestedFilename(),broad?'TradeScope-Summary.html':'TradeScope-Selection.html');
        const file=path.join(temp,lang+'-'+label+'.html');
        await download.saveAs(file);
        const bytes=fs.readFileSync(file);
        const html=bytes.toString('utf8');
        assert.match(html,/DEMO \/ SYNTHETIC DATA/);
        assert.doesNotMatch(html,/archiveDay|day-corrected|snapshot_id|LAB-BUY|OPEN-|13020|13021|#302|Orion|Tickmill|localStorage|https?:|<script|33[67][.,](25|50|75)|338[.,]00/i);
        for(const id of evidence)assert.ok(!html.includes(id));
        targets.push(pathToFileURL(file).href);
        await reader.goto(targets.at(-1));
        assert.equal(await reader.locator('html').getAttribute('lang'),lang);
        assert.equal(await reader.locator('.report').textContent(),preview);
        assert.equal(await reader.locator('script,a,form,iframe,link,input').count(),0);
        if(broad){
          assert.doesNotMatch(html,/своп|swap/i);
          assert.doesNotMatch(html,/2024-|\d\d:\d\d|15[.,]00|14[.,]75|7[.,](25|50)|<details/);
          assert.deepEqual(await reader.locator('.line b').allTextContents(),['5–9','[0, 500) USD']);
        }else{
          const corrected=label==='corrected';
          await reader.locator('summary').click();
          assert.match(await reader.locator('.swap-notice').innerText(),/Проверьте своп · P1\.|Check swap · P1\./);
          assert.match(await reader.locator('details').innerText(),/Своп до смены отчётных суток|Swap recorded before the reporting day changed/);
          const totals=await reader.locator('.report section:first-of-type b').allTextContents();
          assert.deepEqual(totals,[corrected?'+2.75':'+3.00','0.00','−6.50','−6.50',corrected?'−3.75':'−3.50'].map(number));
          const amounts=await reader.locator('details .line b').allTextContents();
          assert.deepEqual(amounts.slice(-2),[corrected?'−1.25':'−1.00','+4.00'].map(number));
        }
        assert.ok(await reader.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        return {file,bytes};
      }
      // Both detailed exports are allowed, with an overlap warning on the second one.
      const context=await browser.newContext({offline:true});
      const old=await open(context,'day');
      const current=await open(context,'day-corrected');
      await current.locator('.review-report').click();
      await current.locator('.report-broad').click();
      await current.locator('.save-report').waitFor();
      await old.locator('[data-filter=sym]').selectOption('OPEN-BUY');
      await old.locator('.review-report').click();
      const first=await save(old,'original',false);
      // The earlier preview on the other page must not bypass the shared export history.
      await current.locator('.save-report').click();
      assert.match(await current.locator('#detail [role=alert]').innerText(),/заблокирована|overlap/);
      assert.equal(await current.locator('.save-report,.report-preview').count(),0);
      await current.locator('#detail [data-k=close]').click();
      await current.locator('[data-filter=sym]').selectOption('OPEN-BUY');
      await current.locator('.review-report').click();
      assert.match(await current.locator('.report-history').innerText(),/· 1$/);
      const second=await save(current,'corrected',false);
      assert.notDeepEqual(first.bytes,second.bytes);
      assert.deepEqual(fs.readFileSync(first.file),first.bytes);
      await context.close();

      // Use independent clean profiles for the two allowed aggregate outputs.
      const summaries=[];
      for(const name of ['day','day-corrected']){
        const fresh=await browser.newContext({offline:true});
        const page=await open(fresh,name);
        await page.locator('.review-report').click();
        await page.locator('.report-broad').click();
        summaries.push(await save(page,name+'-summary',true));
        await fresh.close();
      }
      assert.deepEqual(summaries[0].bytes,summaries[1].bytes);
      assert.deepEqual(fs.readFileSync(summaries[0].file),summaries[0].bytes);
    }
    assert.deepEqual(errors,[]);
    console.log('HISTORY-55 passed: 8 exports, RU/EN, stale preview blocked, matching aggregate bytes, offline reader');
  }finally{
    await browser.close();
    fs.rmSync(temp,{recursive:true,force:true});
  }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
