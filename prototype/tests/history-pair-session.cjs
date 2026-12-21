/* Replay the last published pair from a read-only v2 archive. No terminal, no file replacement. */
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const {chromium}=require('playwright');
const path=require('node:path');

const replay=String.raw`
import sys,sqlite3,json
from contextlib import closing
from threading import Thread
from tickmill_dashboard import PRIVATE, PROFILE, render, store
from tickmill_session import Viewer

with closing(sqlite3.connect((PRIVATE/"history-v2.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
    db.execute("BEGIN")
    key=store.newest(db,PROFILE)[0]
    previous,pending=db.execute("SELECT base,pending FROM comparisons WHERE snapshot=?",(key,)).fetchone()
    assert not pending
    base=store.read(db,previous)
    current=store.read(db,key)
    changes=store.compare(base,current)
    assert not changes["pending"]
    before=render(*store.display(db,base))
    after=render(current,changes)
with Viewer() as viewer:
    viewer.update((previous,before,False))
    Thread(target=viewer.serve_forever,daemon=True).start()
    try:
        print(json.dumps([viewer.url(),base["captured"],current["captured"]]),flush=True)
        if sys.stdin.readline().strip()=="publish":
            viewer.update((key,after,False))
            sys.stdin.readline()
    finally:
        viewer.shutdown()
`;

let stage='archive';
async function run(){
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const child=spawn('python',['-u','-c',replay],{cwd:path.resolve(__dirname,'../../experiments/python'),
    windowsHide:true,stdio:['pipe','pipe','ignore']});
  const done=new Promise(resolve=>child.once('exit',resolve));
  const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
  try{
    const [address,before,after]=JSON.parse((await lines.next()).value);
    const url=new URL(address);
    assert.equal(url.hostname,'127.0.0.1');
    const page=await browser.newPage();
    page.setDefaultTimeout(20000);
    let errors=0;
    page.on('pageerror',()=>errors++);
    await page.route('**/*',route=>new URL(route.request().url()).origin===url.origin?
      route.continue():(errors++,route.abort()));
    stage='first version';
    await page.goto(address);
    const view=page.frameLocator('iframe');
    const stamp=value=>view.locator('.export-status time[datetime="'+value+'"]').waitFor();
    const dates=()=>view.locator('.dates input').evaluateAll(inputs=>inputs.map(i=>i.value));
    await stamp(before);
    assert.equal(page.url(),url.origin+'/');
    await view.locator('[data-k=period][data-v=day]').click();
    await view.locator('[data-k=older]').click();
    const selected=await dates();
    assert.equal(selected.length,2);
    stage='position';
    await view.locator('nav [data-v=open]').click();
    await view.locator('tbody tr[data-k=position] button').first().click();
    const card=view.locator('#detail[open]');
    await card.waitFor();
    const text=await card.innerText();
    stage='pending';
    child.stdin.write('publish\n');
    await page.locator('#apply:disabled').waitFor();
    await stamp(before);
    assert.ok((await card.innerText())===text);
    await view.locator('[data-k=close]').click();
    await page.locator('#apply:enabled').click();
    stage='refresh';
    await stamp(after);
    await view.locator('.export-changes:not(.disputed)').waitFor();
    assert.deepEqual(await dates(),selected);
    assert.equal(errors,0);
    console.log('Archive v2: open card retained, new snapshot applied, selected day retained.');
  }finally{
    child.stdin.end();
    await browser.close();
    assert.equal(await done,0);
  }
}
run().catch(error=>{
  console.error('Archive session failed at',stage,error.name);
  process.exitCode=1;
});
