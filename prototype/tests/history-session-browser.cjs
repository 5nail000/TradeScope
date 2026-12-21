/* Isolated loopback session with synthetic exports only. Never log the access URL. */
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const path=require('node:path');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');

const fixture=String.raw`
import json, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from test_tickmill_store import source
import tickmill_dashboard as app
from tickmill_session import Viewer

with TemporaryDirectory() as temp, Viewer() as viewer:
    app.PRIVATE=Path(temp)
    path=app.PRIVATE/"history.json"
    def export(data):
        tmp=path.with_suffix(".part")
        tmp.write_text(json.dumps(data),encoding="utf8")
        tmp.replace(path)
    export(source())
    Thread(target=viewer.serve_forever,daemon=True).start()
    print(viewer.url(),flush=True)
    # Run the actual watcher, synchronizing iterations with the test client.
    def next_step(_):
        print("settled",flush=True)
        action=sys.stdin.readline().strip()
        if not action: raise KeyboardInterrupt
        if action=="expire": viewer.expires=0
        elif action=="partial": path.write_text("{",encoding="utf8")
        elif action=="foreign": export(dict(source(4),source_ref="b"*64))
        else:
            version=int(action)
            data=source(version)
            if version==3: data["deals"][1]["price"]=1.08
            export(data)
    from unittest.mock import patch
    try:
        with patch.object(app.time,"sleep",next_step):
            app.watch(notify=viewer.update)
    except KeyboardInterrupt:
        viewer.shutdown()
`;

async function run(){
  const child=spawn('python',['-u','-c',fixture],{cwd:path.resolve(__dirname,'../../experiments/python'),stdio:['pipe','pipe','inherit']});
  const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const done=new Promise(resolve=>child.once('exit',resolve));
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const url=new URL((await lines.next()).value);
    const next=async action=>{
      if(action)child.stdin.write(action+'\n');
      for(;;){
        const line=await lines.next();
        assert.ok(!line.done);
        if(line.value==='settled')return;
      }
    };
    await next();
    const page=await browser.newPage({viewport:{width:360,height:800}});
    page.setDefaultTimeout(10000);
    const errors=[];
    page.on('pageerror',err=>errors.push(err.message));
    page.on('request',req=>{if(new URL(req.url()).origin!==url.origin)errors.push('outside request');});
    const api=page.request;
    assert.equal((await api.get(url.origin+'/snapshot')).status(),401);
    assert.equal((await api.get(url.origin+'/history.json')).status(),404);
    assert.equal((await api.get(url.origin+'/snapshot',{headers:{Origin:'https://example.invalid'}})).status(),403);
    await page.goto(url.href);
    const view=page.frameLocator('iframe');
    const stamp=async sec=>view.locator('.export-status time[datetime^="2024-01-02T00:00:0'+sec+'"]').waitFor();
    const status=async s=>page.locator('header[data-status="'+s+'"]').waitFor();
    await stamp(0);
    assert.equal(page.url(),url.origin+'/');
    await next('1');
    await stamp(1);
    await next('partial');
    await status('stale');
    await stamp(1);
    await view.locator('.export-status summary').click();
    await view.locator('[data-k=directory]').first().click();
    await view.locator('#aliases input[name=name]').fill('Draft');
    await next('2');
    await status('ready');
    await page.locator('#apply:disabled').waitFor();
    await stamp(1);
    assert.equal(await view.locator('#aliases input[name=name]').inputValue(),'Draft');
    await page.keyboard.press('Escape');
    await page.locator('#apply:enabled').waitFor();
    await page.locator('#apply').click();
    await stamp(2);
    await next('foreign');
    await status('stale');
    await stamp(2);
    await next('3');
    await status('review');
    await view.locator('.export-changes.disputed').waitFor();
    await stamp(2);
    await next('expire');
    await status('stopped');
    assert.deepEqual(errors,[]);
    console.log('Viewer passed: loopback, access, refresh, stale, editing, review, expiry.');
  }finally{
    child.stdin.end();
    await browser.close();
    assert.equal(await done,0);
  }
}
run().catch(err=>{console.error(String(err).replace(/#[\w-]{32,}/g,'#hidden'));process.exitCode=1;});
