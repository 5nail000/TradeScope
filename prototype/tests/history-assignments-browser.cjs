/* Edits affect only the synthetic assignment log for an isolated offline browser. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

async function run(){
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const url=pathToFileURL(path.resolve(__dirname,'../dist/history-lab/day.html')).href;
  const key='tradescope.synthetic.assignment.v1.LAB-ORION-01';
  try{
    const context=await browser.newContext({offline:true,viewport:{width:1360,height:960}});
    const errors=[];
    context.on('request',r=>{if(r.url()!==url)errors.push(r.url());});
    const page=await context.newPage();
    page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(5500);
    const loc=s=>page.locator(s);
    const text=s=>loc(s).innerText();
    const choose=(name,value)=>loc('#assign-'+name).selectOption(value);
    const inspect=()=>loc('.assignment-editor summary').click();
    const edit=async(until,from=until)=>{
      await loc('#assign-until').fill('2024-01-02T'+until);
      await loc('#assign-from').fill('2024-01-02T'+from);
      await loc('[data-assign=save]').click();
    };
    const item='.assignment-item[data-v="103"]';
    const check=async()=>{
      assert.match(await text('[data-value=value]'),/\+7[.,]50/);
      assert.match(await text('.period-account'),/338[.,]00.*336[.,]50/);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    };
    await page.goto(url);
    await inspect();
    assert.match(await text('.assignment-total'),/6 \/ 6[\s\S]*\+15,00/);
    await choose('role','mixed');
    assert.match(await text('.assignment-total'),/1 \/ 6[\s\S]*\+12,00/);
    assert.match(await text(item),/V1 \/ SET A[\s\S]*V2 \/ SET B/);
    const deals=async()=>{
      await loc(item).click();
      const rows=await loc('.execution').allInnerTexts();
      await loc('#detail [data-k=close]').click();
      return rows;
    };
    const original=await deals();
    assert.equal(original.length,3);
    await edit('00:00:05');
    assert.match(await text('.assignment-total'),/0 \/ 6/);
    await choose('role','whole');
    assert.match(await text(item),/V1 \/ SET A/);
    assert.deepEqual(await deals(),original);
    await choose('role','exit');
    await choose('version','v2');
    assert.equal(await loc('.assignment-item').count(),0);
    await loc('[data-revision="0"]').click();
    assert.equal(await loc('.assignment-item').count(),1);
    await loc('[data-revision="1"]').click();
    await edit('00:00:05','00:00:03');
    await choose('role','unclear');
    assert.match(await text(item),/Конфликт/);
    await edit('00:00:01','00:00:06');
    assert.match(await text(item),/Без назначения/);
    await loc('#assign-confirmed').uncheck();
    await edit('00:00');
    assert.match(await text(item),/Не подтверждено/);
    await check();
    await page.reload();
    await inspect();
    assert.equal(await loc('[data-revision]').count(),5);
    await loc('[data-revision="0"]').click();
    await loc('[data-k=lang]').click();
    await loc('[data-k=theme]').click();
    for(const width of [768,360]){
      await page.setViewportSize({width,height:900});
      await check();
      assert.match(await text(item),/Mixed periods/);
      await loc(item).click();
      assert.match(await text('.assignment-path'),/V1 \/ SET A[\s\S]*V2 \/ SET B/);
      await loc('#detail [data-k=close]').click();
    }
    await page.evaluate(key=>localStorage.setItem(key,'[]'),key);
    await edit('00:00:09');
    assert.match(await text('.assign-message'),/another tab/);
    assert.equal(await page.evaluate(key=>localStorage.getItem(key),key),'[]');
    await page.evaluate(key=>localStorage.setItem(key,'broken'),key);
    await page.reload();
    assert.match(await text('main'),/Unreadable log/);
    await check();
    await page.addInitScript(()=>Object.defineProperty(window,'localStorage',{get(){throw Error('disabled');}}));
    await page.reload();
    await inspect();
    await edit('00:00:05');
    assert.match(await text('.assign-message'),/только до перезагрузки/);
    assert.equal(await loc('[data-revision]').count(),2);
    assert.deepEqual(errors,[]);
    console.log('HISTORY-52 passed: revisions, filters, dates, overlap, gap, unchanged ledger, stale storage, RU/EN, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
