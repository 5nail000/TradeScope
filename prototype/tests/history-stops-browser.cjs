/* HISTORY-44. Synthetic v2 stops, isolated from regular market observations. */
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const fixture=require('./order-timing-browser.cjs');

async function run(){
  const html=fixture(false,'stops');
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1040}});
    const issues=[];
    page.setDefaultTimeout(6000);
    page.on('pageerror',err=>issues.push(err.message));
    page.on('request',()=>issues.push('External request'));
    const text=sel=>page.locator(sel).innerText();
    const click=(key,v)=>page.locator('[data-k="'+key+'"]'+(v?'[data-v="'+v+'"]':'')).first().click();
    const detail='.focused-order .stop-detail';
    const open=async id=>{
      await page.locator('.stops [data-order="'+id+'"]').click();
      assert.equal(await page.locator('.focused-order').getAttribute('data-order'),id);
      assert.ok(await page.locator('#detail').evaluate(el=>el.scrollWidth<=el.clientWidth));
      return (await text(detail)).replace(/\s/g,'');
    };
    await page.setContent(html);
    assert.deepEqual(issues,[]);
    assert.match(await text('.stops'),/Оценено · 4 \/ 7/);
    assert.deepEqual(await page.locator('.execution-values strong').allTextContents(),
      ['7 / 7','45 мс','45 мс','0 / 7','0 / 7']);
    assert.match(await open('501'),/BuyStop·Ask·Перескок.*3600000мс.*11:00:00.000.*11:00:00.080.*80мс/);
    const sides=()=>page.locator('.focused-order .stop-side').allTextContents();
    assert.deepEqual(await sides(),['99,99','100,01']);
    await click('close');
    assert.match(await open('502'),/SellStop·Bid·Перескок/);
    assert.deepEqual(await sides(),['100,01','99,99']);
    await click('close');
    assert.match(await open('503'),/Касание/);
    await click('close');
    assert.match(await open('504'),/Уровеньv1.*100,10.*Уровеньv2.*100,00.*11:03:00.000/);
    assert.equal(await page.locator('.focused-order .stop-ticks .matched').count(),1);
    await click('close');
    for(const [id,why] of [['505','Пропусккотировок'],['506','Нетпредыдущейцены'],['507','Историяуровнянеполна']]){
      const note=await open(id);
      assert.ok(note.includes(why)&&note.includes('ОценкаотподходаN/A')&&note.includes('Перваясделка'));
      await click('close');
    }
    await click('execution','distribution');
    assert.equal(await text('.order-stats p b'),'7 / 7');
    await click('bin','reason-pending');
    assert.equal(await page.locator('.book tbody tr').count(),7);
    await page.locator('.book .rowOpen[data-order="501"]').click();
    assert.match(await text(detail),/80 мс/);
    await click('close');
    await click('returnView');
    await page.locator('[data-filter="sym"]').selectOption('LAB-STOP-2');
    assert.match(await text('.stops'),/Оценено · 1 \/ 1/);
    await click('lang');
    await click('theme');
    for(const width of [768,360]){
      await page.setViewportSize({width,height:800});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.match(await open('502'),/SellStop·Bid·Jump.*80ms.*Serveractivationtimeunknown/);
      assert.deepEqual(await sides(),['100.01','99.99']);
      await click('close');
    }
    await click('scope','manual');
    assert.equal(await page.locator('.stops').count(),0);
    await page.setContent(fixture(false,'coverage'));
    assert.equal(await page.locator('.stops').count(),0);
    assert.deepEqual(issues,[]);
    console.log('HISTORY-44 passed: stop quotes, versions, estimates, omissions, market exclusion, RU/EN, offline');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
