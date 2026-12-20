/* HISTORY-07. Render synthetic orders in an isolated offline page without modifying any snapshot. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const {chromium}=require('playwright');

function fixture(preview=false,profile='sample'){
  const source=profile==='study'?`
import sys
from history_shift import study
from tickmill_dashboard import render
sys.stdout.buffer.write(render(study()).encode('utf-8'))
`:`
import sys
from tickmill_dashboard import project, render
from test_order_timing import sample, distribution_sample
from test_tickmill_dashboard import snapshot
data = ${profile}()
data["captured"] = "2024-01-02T00:00:00+00:00"
if ${preview?'True':'False'}:
    data['order_rows'][0]['time_setup_msc'] -= 1020
model = project(data)
model["synthetic"] = True
if ${profile==='distribution_sample'?'True':'False'}:
    model["previewOrders"] = True
sys.stdout.buffer.write(render(model).encode('utf-8'))
`;
  const doc=execFileSync('python',['-c',source],{cwd:path.resolve(__dirname,'../../experiments/python'),
    encoding:'utf8',windowsHide:true});
  return doc.replaceAll('Tickmill Demo','DEMO / SYNTHETIC DATA')
    .replaceAll('Tickmill-Demo','SYNTHETIC').replaceAll('TICKMILL · DEMO','SYNTHETIC')
    .replace('Две выгрузки совпали. Суммы сверены с терминалом.','Учебный набор. Расчёт на синтетических операциях.')
    .replace('Two matching reads, reconciled against the terminal.','Synthetic data. No terminal connection.');
}

async function run(){
  const html=fixture();
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:360,height:800}});
    page.setDefaultTimeout(5000);
    const issues=[];
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',()=>issues.push('External request'));
    await page.setContent(html);
    assert.deepEqual(issues,[]);
    const click=(key,v)=>page.locator('[data-k="'+key+'"]'+(v?'[data-v="'+v+'"]':'')).first().click();
    await click('page','deals');
    await click('position');
    const order=page.locator('.order-time[data-order="21"]');
    assert.equal(await page.locator('.order-time').count(),2);
    assert.equal(await page.locator('.execution').count(),3);
    const values=()=>order.locator('.pair b').evaluateAll(nodes=>nodes.map(b=>b.innerText.replace(/[\s,]/g,'')));
    assert.deepEqual((await values()).slice(1),['20мс','1020мс','1000мс','1021мс']);
    assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
    await click('close');
    await click('lang');
    await click('position');
    assert.deepEqual((await values()).slice(1),['20ms','1020ms','1000ms','1021ms']);
    assert.match(await page.locator('.order-time[data-order="10"]').innerText(),/0 ms/);
    assert.match(await page.locator('.order-time[data-order="10"]').innerText(),/N\/A/);
    await click('close');
    await click('page','audit');
    assert.match(await page.locator('main').innerText(),/Orders with MT5 intervals/);
    assert.deepEqual(issues,[]);
    if(process.argv.includes('--preview')){
      const fs=require('node:fs');
      const dir=path.resolve(__dirname,'../../private/order-demo');
      fs.mkdirSync(dir,{recursive:true});
      const preview=fixture(true);
      fs.writeFileSync(path.join(dir,'TradeScope-Synthetic.html'),preview);
      const demo=await browser.newPage({offline:true,viewport:{width:1200,height:1000}});
      demo.setDefaultTimeout(5000);
      demo.on('pageerror',err=>issues.push(err.message));
      demo.on('request',()=>issues.push('External request'));
      await demo.setContent(preview);
      await demo.locator('[data-k=page][data-v=deals]').first().click();
      await demo.locator('[data-k=position]').first().click();
      assert.equal(await demo.locator('.order-times .order-bars').count(),2);
      await demo.locator('.order-times').screenshot({path:path.join(dir,'intervals.png')});
      await demo.close();
      assert.deepEqual(issues,[]);
    }
    console.log('Synthetic v2 passed: RU/EN, three deals, two distinct orders, timing, zero and N/A, mobile, offline');
  }finally{await browser.close();}
}
module.exports=fixture;
if(require.main===module)run().catch(e=>{console.error(e);process.exitCode=1;});
