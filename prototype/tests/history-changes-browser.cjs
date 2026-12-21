/* Synthetic exports only. Exercise the same local SQLite publication as real imports. */
const {execFileSync}=require('node:child_process');
const path=require('node:path');
const fs=require('node:fs');
const os=require('node:os');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');

const fixtures=String.raw`
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from test_tickmill_store import source
import tickmill_dashboard as app

with TemporaryDirectory() as temp:
    app.PRIVATE=Path(temp)
    def page(data):
        (app.PRIVATE/"history.json").write_text(json.dumps(data), encoding="utf-8")
        with redirect_stdout(StringIO()):
            app.build()
            app.check()
        return (app.PRIVATE/"TradeScope-Tickmill.html").read_text(encoding="utf-8")
    initial=page(source())
    addition=source(1)
    addition["deals"].append(dict(addition["deals"][2], ticket="14", volume=0.1))
    addition["positions"][0]["volume"]=0.1
    addition.update(balance="123.30",equity="127.55")
    accepted=page(addition)
    changed=source(2)
    changed["deals"][1]["price"]=1.06
    review=page(changed)
    newer=source(3)
    newer["deals"]=addition["deals"]+[dict(addition["deals"][2], ticket="15", time_msc=1704153600000)]
    newer.update(positions=[],balance="135.05",equity="135.05")
    updated=page(newer)
    foreign=app.render(app.imported_snapshot(dict(source(),source_ref="b"*64)))
    # Reuse a distinct temporary stream to test floating changes without new deals.
    app.PRIVATE=Path(temp)/"marks"
    app.PRIVATE.mkdir()
    page(source())
    mark=source(1)
    mark["positions"][0]["swap"]=-0.45
    mark["equity"]="115.60"
    marked=page(mark)
    app.PRIVATE=Path(temp)/"large"
    app.PRIVATE.mkdir()
    large=source()
    high,near=str(2**64-1),str(2**64-2)
    large["deals"][1].update(ticket=high,order=high,position_id=high)
    large["deals"][2].update(ticket=near,order=near,position_id=high)
    large["positions"][0]["identifier"]=high
    print(json.dumps([accepted,review,initial,updated,foreign,marked,page(large)]))
`;
async function preferences(browser,initial,updated,foreign){
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),'tradescope-view-'));
  const file=path.join(dir,'snapshot.html');
  const page=await browser.newPage({offline:true,viewport:{width:360,height:800}});
  page.setDefaultTimeout(5000);
  const click=k=>page.locator('[data-k="'+k+'"]').first().click();
  const date=()=>page.inputValue('[data-filter=start]');
  try{
    fs.writeFileSync(file,initial);
    await page.goto(pathToFileURL(file).href);
    assert.equal(await date(),'2024-01-01');
    await click('directory');
    await page.fill('#aliases input[name=name]','Local alias');
    await page.click('#aliases .primary');
    await page.click('#create-group');
    await page.fill('#edit-group input[name=name]','Local group');
    await page.locator('#edit-group input[name=members]').first().check();
    await page.click('#edit-group .primary');
    await click('group');
    await page.click('[data-k=compareMetric][data-v=costs]');
    await click('lang');
    fs.writeFileSync(file,updated);
    await page.reload();
    assert.equal(await date(),'2024-01-02');
    assert.match(await page.locator('[data-filter=ea]').innerText(),/Local alias/);
    assert.match(await page.locator('[data-k=group][aria-pressed=true]').innerText(),/Local group/);
    assert.equal(await page.locator('[data-k=compareMetric][aria-pressed=true]').getAttribute('data-v'),'costs');
    await page.fill('[data-filter=start]','2023-12-31');
    await page.locator('[data-filter=start]').blur();
    await page.reload();
    assert.equal(await date(),'2023-12-31');
    fs.writeFileSync(file,foreign);
    await page.reload();
    assert.equal(await date(),'2024-01-01');
    assert.equal(await page.locator('[data-k=group]').count(),0);
    assert.doesNotMatch(await page.locator('[data-filter=ea]').innerText(),/Local alias/);
    assert.equal(await page.locator('html').getAttribute('lang'),'ru');
    fs.writeFileSync(file,updated);
    await page.reload();
    assert.equal(await date(),'2023-12-31');
    assert.equal(await page.locator('[data-k=group][aria-pressed=true]').count(),1);
  }finally{
    await page.close();
    fs.rmSync(file,{force:true});
    fs.rmdirSync(dir);
  }
}
async function run(){
  const [accepted,review,initial,updated,foreign,mark,large]=JSON.parse(execFileSync('python',['-c',fixtures],{
    cwd:path.resolve(__dirname,'../../experiments/python'),encoding:'utf8',maxBuffer:5000000
  }));
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    await preferences(browser,initial,updated,foreign);
    const edge=await browser.newPage({offline:true,viewport:{width:360,height:800}});
    await edge.setContent(large);
    const lookup=edge.locator('.ticket-lookup');
    await lookup.locator('summary').click();
    const find=async value=>{
      await lookup.locator('input').fill(value);
      await lookup.locator('input').press('Enter');
    };
    for(const id of ['18446744073709551614','18446744073709551615']){
      await find(id);
      assert.equal(await lookup.locator('[data-match=deal]').getAttribute('data-deal'),id);
      assert.ok(await edge.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await lookup.locator('[data-match=deal]').click();
      assert.equal(await edge.locator('.execution:focus').getAttribute('data-deal'),id);
      await edge.keyboard.press('Escape');
    }
    for(const value of ['09','18446744073709551616']){
      await find(value);
      assert.equal(await lookup.locator('[data-match]').count(),0);
      assert.match(await lookup.innerText(),/ведущих нулей/);
    }
    await edge.close();
    const sample=await browser.newPage({offline:true,viewport:{width:360,height:800}});
    await sample.setContent(mark);
    const changes=sample.locator('.export-changes');
    await changes.locator(':scope > summary').click();
    assert.match(await changes.innerText(),/За последнее обновление проводки не изменились/);
    for(const field of ['openSwap','net','equity']){
      assert.equal(await changes.locator('[data-delta='+field+'] b').innerText(),'−0,20');
    }
    assert.equal(await changes.locator('[data-delta=balance] b').innerText(),'0,00');
    await changes.locator('.observed-positions summary').click();
    assert.ok(await sample.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await changes.locator('[data-k=costPosition]').click();
    await sample.locator('dialog[open] .execution').first().waitFor();
    await sample.close();
    for(const [html,pending] of [[accepted,false],[review,true]]){
      const page=await browser.newPage({offline:true,viewport:{width:360,height:800}});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      page.on('request',()=>errors.push('external request'));
      page.setDefaultTimeout(5000);
      await page.setContent(html);
      const panel=page.locator('.export-changes');
      assert.equal(await panel.evaluate(e=>e.open),pending);
      if(!pending)await panel.locator(':scope > summary').click();
      assert.match(await panel.innerText(),pending?/Требуется сверка/:/Новые 1/);
      assert.equal(await panel.locator('.observed-change').count(),pending?0:1);
      const date=panel.locator('.change-day').first();
      await date.locator('summary').click();
      const fill=date.locator('[data-k=bookingFill]');
      assert.equal(await fill.getAttribute('data-deal'),'14');
      await fill.click();
      assert.equal(await page.locator('.execution:focus').getAttribute('data-deal'),'14');
      await page.keyboard.press('Escape');
      await page.locator('[data-k=lang]').click();
      if(!pending)await panel.locator(':scope > summary').click();
      assert.match(await panel.innerText(),pending?/Missing from new export 1/:/New 1/);
      if(!pending)assert.match(await panel.innerText(),/Equity change excluding cash flow/);
      if(pending){
        await panel.locator('.change-day').last().locator('summary').click();
        assert.match(await panel.innerText(),/price 1.1 → 1.06/);
        assert.match(await page.locator('header').innerText(),/Previous balance/);
      }
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert.deepEqual(errors,[]);
      await page.close();
    }
    console.log('Synthetic additions and review passed in Edge, RU/EN, 360px.');
  }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
