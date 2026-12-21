/* Real observer, projection, loopback server and browser. The MT5 API is simulated. */
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const path=require('node:path');
const {chromium}=require('playwright');
const demo=String.raw`
import sys, sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from test_tickmill_observer import Demo, Clock
from tickmill_capture import observe
from tickmill_session import Viewer
import tickmill_dashboard as app

with TemporaryDirectory() as tmp, Viewer(status_file=Path(tmp)/"history-v2.status.json") as server:
    root=app.PRIVATE=Path(tmp)
    api=Demo(root)
    api.data["order_rows"].append(dict(api.data["order_rows"][0],ticket="45",position_id="0",
                                         state=2,volume_current=0.3))
    print(server.url(),flush=True)
    Thread(target=server.serve_forever,daemon=True).start()
    def pause(seconds):
        if seconds==2: return
        server.update(app.build(orders=True))
        app.check(orders=True)
        print("published",flush=True)
        cmd=sys.stdin.readline().strip()
        Clock.tick+=1
        if cmd=="wait":
            print("published",flush=True)
            cmd=sys.stdin.readline().strip()
        if not cmd: raise KeyboardInterrupt
        if cmd=="unstable": api.account.equity=500
        if cmd=="deposit": api.deposit()
        if cmd=="disconnect": api.terminal.connected=False
        if cmd=="offline-entry": api.booking("entry")
        if cmd=="resume": api.terminal.connected=True
        if cmd in ("rollover", "exit"): api.booking(cmd)
        if cmd=="stop": api.account.login=18
    try:
        with patch("tickmill_capture.time.sleep",side_effect=pause),patch("tickmill_capture.datetime",Clock),patch("tickmill_session.datetime",Clock):
            observe(api,root,17,root,60,resume=True)
    except SystemExit as exc:
        assert "connectivity" in str(exc)
        db=sqlite3.connect(root/"history-v2.sqlite")
        assert db.execute("SELECT count(*) FROM snapshots").fetchone()[0]==5
        db.close()
        print("published",flush=True)
        sys.stdin.readline()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
`;
async function run(){
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const child=spawn('python',['-u','-c',demo],{cwd:path.resolve(__dirname,'../../experiments/python'),stdio:['pipe','pipe','inherit']});
  const done=new Promise(resolve=>child.once('exit',resolve));
  try{
    const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
    const url=new URL((await lines.next()).value);
    const step=async cmd=>{
      if(cmd)child.stdin.write(cmd+'\n');
      for(;;){
        const line=await lines.next();
        assert.ok(!line.done);
        if(line.value==='published')break;
      }
    };
    await step();
    const page=await browser.newPage({viewport:{width:1366,height:900}});
    const errors=[];
    page.setDefaultTimeout(10000);
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',req=>{if(new URL(req.url()).origin!==url.origin)errors.push('outside request');});
    await page.goto(url.href);
    const view=page.frameLocator('iframe');
    const signal=s=>page.locator('header[data-observer="'+s+'"]').waitFor();
    await signal('updated');
    const time=view.locator('.export-status time');
    const original=await time.getAttribute('datetime');
    const lookup=view.locator('.ticket-lookup');
    await lookup.locator('summary').click();
    await lookup.locator('input').fill('45');
    await lookup.locator('input').press('Enter');
    assert.match(await lookup.locator('[data-match=unfilled]').innerText(),/Отменён/);
    assert.equal(await lookup.locator('[data-match=position]').count(),0);
    await lookup.locator('input').fill('21');
    await lookup.locator('input').press('Enter');
    await lookup.locator('[data-match=order]').click();
    assert.equal(await view.locator('.focused-order').getAttribute('data-order'),'21');
    await view.locator('[data-k=close]').click();
    await lookup.locator('summary').click();
    await view.locator('.export-status > summary').click();
    for(const [key,n] of Object.entries({orders:3,linked:2,multiple:1,difference:1,first:2,full:2,span:1,done:3})){
      assert.equal(await view.locator('[data-coverage='+key+'] b').innerText(),String(n));
    }
    await view.locator('.export-status > summary').click();
    const amount=await view.locator('[data-value=booked] b').last().innerText();
    await step('repeat');
    await signal('unchanged');
    await page.locator('header[data-timing=current]').waitFor();
    await step('wait');
    await page.locator('header[data-observer=unchanged][data-timing=due]').waitFor();
    assert.match(await page.locator('#state').innerText(),/ждём результат/);
    await page.locator('#lang').click();
    assert.match(await page.locator('#state').innerText(),/awaiting the next reading/);
    await page.locator('#lang').click();
    assert.equal(await time.getAttribute('datetime'),original);
    await step('unstable');
    await signal('unstable');
    await page.locator('header[data-timing=current]').waitFor();
    assert.equal(await time.getAttribute('datetime'),original);
    await step('deposit');
    await signal('updated');
    await view.locator('.export-changes').waitFor();
    assert.notEqual(await time.getAttribute('datetime'),original);
    assert.equal(await view.locator('[data-value=booked] b').last().innerText(),amount);
    assert.equal(await view.locator('[data-filter=start]').inputValue(),'2024-01-01');
    await view.locator('.export-changes > summary').click();
    assert.match(await view.locator('.export-changes').innerText(),/10[,.]00/);
    assert.equal(await view.locator('[data-delta=equity] b').innerText(),'+10,00');
    assert.equal(await view.locator('[data-delta=net] b').innerText(),'0,00');
    const verifyBooking=async (stage,day,net,openSwap,bookedSwap)=>{
      const previous=await time.getAttribute('datetime');
      if(!await view.locator('.export-changes[open]').count()){
        await view.locator('.export-changes > summary').click();
      }
      await step(stage);
      // Hold the old version while the previous comparison is expanded.
      await page.locator('#apply:enabled').click();
      await view.locator('.export-status time:not([datetime="'+previous+'"])').waitFor();
      assert.equal(await view.locator('[data-filter=start]').inputValue(),day);
      await view.locator('.export-changes > summary').click();
      for(const [field,value] of Object.entries({net,openSwap,bookedSwap})){
        assert.equal(await view.locator('[data-delta='+field+'] b').textContent(),value);
      }
      await view.locator('.observed-positions > summary').click();
      await view.locator('.observed-positions [data-k=costPosition][data-v="51"]').click();
      assert.equal(await view.locator('.execution').count(),stage==='exit'?2:1);
      await view.locator('[data-k=close]').click();
    };
    const retained=await time.getAttribute('datetime');
    await step('disconnect');
    await signal('disconnected');
    assert.match(await page.locator('#state').innerText(),/Нет связи MT5/);
    await page.locator('#lang').click();
    assert.match(await page.locator('#state').innerText(),/disconnected from broker/);
    await page.locator('#lang').click();
    await step('offline-entry');
    await signal('disconnected');
    assert.equal(await time.getAttribute('datetime'),retained);
    await verifyBooking('resume','2024-01-02','+4,30','0,00','0,00');
    await signal('resumed');
    assert.match(await page.locator('#state').innerText(),/История перечитана/);
    await verifyBooking('rollover','2024-01-02','−0,35','−0,35','0,00');
    await verifyBooking('exit','2024-01-03','−0,10','+0,35','−0,35');
    const cumulative=view.locator('.observation-summary');
    await cumulative.locator('summary').click();
    assert.equal(await cumulative.locator('[data-count]').innerText(),'2');
    assert.match(await cumulative.locator('summary').innerText(),/\+3,85/);
    assert.equal(await cumulative.locator('[data-observed=external] b').innerText(),'+10,00');
    assert.equal(await cumulative.locator('[data-observed=openSwap] b').innerText(),'0,00');
    assert.match(await cumulative.innerText(),/Своп уже учтён −0,35/);
    await cumulative.locator('[data-deal="52"]').click();
    assert.equal(await view.locator('#detail[open] .execution:focus').getAttribute('data-deal'),'52');
    await view.locator('[data-k=close]').click();
    await step('stop');
    await signal('stopped');
    await page.locator('#lang').click();
    assert.match(await page.locator('#state').innerText(),/Collector stopped/);
    assert.deepEqual(errors,[]);
    console.log('Simulated demo v2: repeat, deposit, disconnect, catch-up, rollover, exit and account guard passed.');
  }finally{
    child.stdin.end();
    await browser.close();
    assert.equal(await done,0);
  }
}
run().catch(error=>{console.error(String(error).replace(/#[\w-]{32,}/g,'#hidden'));process.exitCode=1;});
