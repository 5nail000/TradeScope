/* HISTORY-07. Render synthetic orders in an isolated offline page without modifying any snapshot. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const {chromium}=require('playwright');

function fixture(preview=false,profile='sample'){
  const coverage=profile==='coverage';
  if(coverage)profile='distribution_sample';
  const lesson={open:'from history_open import lesson as study',
    day:'from history_open import lesson as study',
    owners:'from history_open import lesson as study',
    stops:'from history_stops import lesson as study',
    money:'from history_money import lesson as study',
    rollover:'from history_money import inputs, attach',
    ranges:'from history_excursions import distribution_lesson as study',
    excursions:'from history_excursions import lesson as study',
    overview:'from history_prices import lesson as study',study:'from history_shift import study',quotes:'from history_quotes import lesson as study',
    prices:'from history_prices import lesson as study',spreads:'from history_spreads import lesson as study'}[profile];
  const source=lesson?`
import sys
${lesson}
from tickmill_dashboard import render
${profile==='rollover'?`
from decimal import Decimal
data, feeds, specs, starts = inputs()
next(d for d in data['deals'] if d['ticket']=='11032')['swap'] = '-0.50'
for key in ('balance','equity'):
    data[key] = str(Decimal(data[key])-Decimal("0.50"))
model = dict(attach(data, feeds, specs, flat_starts=starts), previewExcursions=True, previewWinners=True)
`:'model = study()'}
if ${['day','owners'].includes(profile)?'True':'False'}:
    model.update(previewOpen=False, previewDay=True)
if ${profile==='owners'?'True':'False'}:
    # Same synthetic cash flows, different entry owner on the second LAB-SELL position.
    for row in model['rows']:
        if row[3] == '106':
            row[4] = row[9] = '202'
if ${profile==='overview'?'True':'False'}:
    model.update(previewOrders=False, previewOverview=True)
sys.stdout.buffer.write(render(model).encode('utf-8'))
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
    model["previewOrders"] = ${coverage?'False':'True'}
    model["previewCoverage"] = ${coverage?'True':'False'}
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
