/* HISTORY-85. Compare the offline dashboard against raw MT5 rows, never the embedded timing model. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {execFileSync}=require('node:child_process');
const {chromium}=require('playwright');

const fixture=process.argv.includes('--fixture');
const folder=path.resolve(__dirname,'../../private/tickmill');
const python=source=>execFileSync('python',['-c',source],{
  cwd:path.resolve(__dirname,'../../experiments/python'),encoding:'utf8',windowsHide:true,
  stdio:['ignore','pipe','pipe']
});
const unique=rows=>[...new Map(rows.map(row=>[row.ticket,row])).values()];
const direct=o=>[0,1].includes(o.type)&&[0,1,2,3].includes(o.reason);
const units=v=>Math.round(Number(v)*1e8);
const numeric=s=>Number(s.replace(/\s|мс/g,'').replace('−','-').replace(',','.'));

function measure(o,fills){
  const start=o.time_setup_msc,end=o.time_done_msc;
  const left=units(o.volume_current),initial=units(o.volume_initial);
  const filled=fills.reduce((n,f)=>n+units(f.volume),0);
  if(!direct(o)||![2,4].includes(o.state)||!(start>0&&start<=end)||!o.symbol||
     o.position_by_id!=='0'||initial<=0||left<0||(left>0)!==(o.state===2)||filled+left>initial||
     new Set(fills.map(f=>f.entry)).size>1||
     fills.some(f=>f.symbol!==o.symbol||f.type!==o.type||f.position_id!==o.position_id||
       o.position_id==='0'||![0,1].includes(f.entry)||units(f.volume)<=0||
       f.time_msc<start||f.time_msc>end))return {};
  const result={done_ms:end-start};
  if(fills.length&&filled+left===initial){
    const times=fills.map(f=>f.time_msc).sort((a,b)=>a-b);
    result.first_ms=times[0]-start;
    if(!left)result.full_ms=times.at(-1)-start;
    if(times.length>1)result.span_ms=times.at(-1)-times[0];
  }
  return result;
}

function reference(data){
  const links=new Map();
  for(const f of unique(data.deals).filter(f=>[0,1].includes(f.type))){
    if(!links.has(f.order))links.set(f.order,[]);
    links.get(f.order).push(f);
  }
  const orders=unique(data.order_rows);
  assert.equal(orders.length,data.orders);
  const dated=orders.filter(o=>Number.isSafeInteger(o.time_setup_msc)&&o.time_setup_msc>0&&o.time_setup_msc<253402300800000);
  const measured=new Map(dated.map(o=>[o.ticket,measure(o,links.get(o.ticket)||[])]));
  const coverage={orders:data.orders,linked:links.size,difference:orders.length-links.size,
    multiple:[...links.values()].filter(x=>x.length>1).length,undated:orders.length-dated.length};
  const statuses={2:'cancelled',4:'filled',5:'rejected',6:'expired'};
  const unfilled=new Map();
  for(const o of orders.filter(o=>!links.has(o.ticket))){
    const key='unfilled-'+(statuses[o.state]||'other');
    unfilled.set(o.ticket,key);
    coverage[key]=(coverage[key]||0)+1;
  }
  return {links,measured,coverage,unfilled,dated:dated.length,total:dated.filter(direct).length};
}

function distribution(ref,field){
  const sorted=[...ref.measured.values()].map(r=>r[field]).filter(Number.isFinite).sort((a,b)=>a-b);
  const n=sorted.length,limits=[0,50,100,250,500,1000,Infinity];
  const counts=limits.slice(1).map((upper,i)=>sorted.filter(v=>v>=limits[i]&&v<upper).length);
  const median=(sorted[Math.floor((n-1)/2)]+sorted[Math.floor(n/2)])/2;
  const quantiles=n?[median,...[90,95,99].map(p=>sorted[Math.ceil(n*p/100)-1])]:Array(4).fill(null);
  const short=[0,0,0,0];
  for(const ms of sorted)if(ms<50)short[ms===0?0:ms===1?1:ms<10?2:3]++;
  return {n,counts:[...counts,ref.dated-n],short,quantiles};
}

let stage='input';
async function run(){
  const input=fixture?JSON.parse(python(`
import json, sys
from test_order_timing import distribution_sample
from tickmill_dashboard import imported_snapshot, render, store, archive_view, PROFILE
data = dict(distribution_sample(), source_ref='a'*64)
# Synthetic early archive with a later batch of 26 fills, then a deposit.
for i in range(4):
    pid, ticket = str(120+i//2), str(250+i)
    order = dict(data['order_rows'][2+i],ticket=ticket,position_id=pid)
    data['order_rows'].append(order)
    data['deals'].append(dict(data['deals'][4+i],ticket=str(330+i),order=ticket,position_id=pid))
data['orders'] += 4
initial = dict(data, captured='2024-01-01T23:59:00+00:00',
               deals=[d for d in data['deals'] if int(d['ticket'])<300],
               order_rows=data['order_rows'][:2], orders=2)
db=store.connect(':memory:')
store.publish(db,PROFILE,imported_snapshot(initial, orders=True))
store.publish(db,PROFILE,imported_snapshot(data, orders=True))
data['captured'] = "2024-01-02T00:01:00+00:00"
data['deals'].append(dict(data['deals'][0], ticket="500", profit=10))
for key in ("balance", "equity"):
    data[key] = str(round(float(data[key])+10,2))
model = imported_snapshot(data, orders=True)
# Exercise the import UI. Keep this test page in memory and label it explicitly.
store.publish(db,PROFILE,model)
html = render(*archive_view(db,model)).replace('<body>', '<body><aside>SYNTHETIC DATA</aside>')
sys.stdout.buffer.write(json.dumps(dict(data=data, html=html)).encode())
`)):null;
  const data=fixture?input.data:JSON.parse(fs.readFileSync(path.join(folder,'history-v2.json'),'utf8').replace(/^\uFEFF/,''));
  assert.equal(data.profile,'tickmill-demo-history-v2');
  const ref=reference(data);
  const delta=fixture?{balance:1000,equity:1000,external:1000,net:0,positions:{}}:JSON.parse(python(`
import sqlite3,json
from collections import defaultdict
from decimal import Decimal
from tickmill_dashboard import PRIVATE, PROFILE, store
db=sqlite3.connect((PRIVATE/"history-v2.sqlite").as_uri()+"?mode=ro",uri=True)
db.execute('BEGIN')
key=store.newest(db,PROFILE)[0]
link=db.execute("SELECT base,pending FROM comparisons WHERE snapshot=?",(key,)).fetchone()
if link is None:
    print('null')
else:
    assert not link[1]
    base,current=store.read(db,link[0]),store.read(db,key)
    assert base['sourceRef']==current['sourceRef']
    delta={k:current[k]-base[k] for k in ('equity','balance')}
    delta['external']=sum(r[-1] for r in current['funds'])-sum(r[-1] for r in base['funds'])
    delta['net']=delta['equity']-delta['external']
    # Reconstruct the lifetime total independently for every position at both endpoints.
    parts=defaultdict(lambda:[0,0,0,0])
    for model,sign in ((base,-1),(current,1)):
        volumes=defaultdict(Decimal)
        for r in model['rows']:
            volumes[r[3]]+=Decimal(r[10])*(-1 if r[7] else 1)
            parts[r[3]][0]+=sign*sum(r[12:16])
            parts[r[3]][1]+=sign*r[14]
        assert {k:v for k,v in volumes.items() if v}=={p[0]:Decimal(p[4]) for p in model['positions']}
        for p in model['positions']:
            parts[p[0]][2]+=sign*p[7]
            parts[p[0]][3]+=sign*p[8]
    delta['positions']={k:b+p+s for k,(b,bs,p,s) in parts.items() if b or bs or p or s}
    assert sum(delta['positions'].values())==delta['net']
    for i,field in enumerate(('booked','bookedSwap','profit','openSwap')):
        delta[field]=sum(v[i] for v in parts.values())
    print(json.dumps(delta))
`));
  const url=pathToFileURL(path.join(folder,'TradeScope-Tickmill-v2.html')).href;
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true,viewport:{width:1360,height:1000}});
    page.setDefaultTimeout(10000);
    let errors=0;
    page.on('pageerror',()=>errors++);
    page.on('request',r=>{if(fixture||r.url()!==url)errors++;});
    const click=(k,v)=>page.locator('[data-k="'+k+'"][data-v="'+v+'"]').first().click();
    const values=selector=>page.locator(selector).allTextContents();
    stage='coverage';
    if(fixture)await page.setContent(input.html);
    else await page.goto(url);
    assert.equal(await page.locator('.export-status time').getAttribute('datetime'),data.captured);
    stage='equity';
    if(delta){
      await page.locator('.export-changes > summary').click();
      const {positions,...totals}=delta;
      for(const [key,cents] of Object.entries(totals)){
        const text=await page.locator('[data-delta="'+key+'"] b').innerText();
        assert.equal(Math.round(numeric(text)*100),cents);
      }
      const contributions=await page.locator('.observed-positions .booking-change').evaluateAll(rows=>
        rows.map(row=>[row.querySelector('button').dataset.v,row.querySelector(':scope > b').textContent]));
      assert.equal(contributions.length,Object.keys(positions).length);
      assert.deepEqual(Object.fromEntries(contributions.map(([pid,value])=>[pid,Math.round(numeric(value)*100)])),positions);
    }else assert.equal(await page.locator('.export-changes').count(),0);
    stage='since first snapshot';
    const cumulative=fixture?{tickets:data.deals.filter(d=>+d.ticket>=300&&d.type!==2).map(d=>d.ticket),
      net:0,external:1000,equity:1000}:JSON.parse(python(`
import json,sqlite3
from tickmill_dashboard import PRIVATE,store,PROFILE
db=sqlite3.connect((PRIVATE/"history-v2.sqlite").as_uri()+"?mode=ro",uri=True)
db.execute("BEGIN")
if db.execute("SELECT count(*) FROM snapshots").fetchone()[0]<3:
    print("null")
else:
    first=store.read(db,db.execute("SELECT id FROM snapshots ORDER BY captured LIMIT 1").fetchone()[0])
    current=store.read(db,store.latest(db,PROFILE)[0])
    old={r[1] for r in first["rows"]}
    tickets=[r[1] for r in current["rows"] if r[1] not in old]
    equity=current["equity"]-first["equity"]
    cash=sum(r[-1] for r in current["funds"])-sum(r[-1] for r in first["funds"])
    print(json.dumps(dict(tickets=tickets,equity=equity,external=cash,net=equity-cash)))
`));
    const overview=page.locator('.observation-summary');
    assert.equal(await overview.count(),cumulative?1:0);
    if(cumulative){
      const {tickets,net,external,equity}=cumulative;
      const ids=new Set(tickets);
      const expected=unique(data.deals).filter(d=>ids.has(d.ticket))
        .sort((a,b)=>b.time_msc-a.time_msc||Number(BigInt(b.ticket)-BigInt(a.ticket))).map(d=>d.ticket);
      assert.equal(expected.length,tickets.length);
      if(fixture)assert.equal(tickets.length,26);
      await overview.locator('summary').click();
      assert.equal(numeric(await overview.locator('[data-count]').innerText()),tickets.length);
      assert.equal(Math.round(numeric(await overview.locator('summary b').last().innerText())*100),net);
      for(const [k,v] of Object.entries({external,equity})){
        assert.equal(Math.round(numeric(await overview.locator('[data-observed='+k+'] b').innerText())*100),v);
      }
      const links=overview.locator('[data-deal]');
      const pageIds=()=>links.evaluateAll(nodes=>nodes.map(n=>n.dataset.deal));
      for(let offset=0;offset<tickets.length;offset+=25){
        if(offset)await overview.locator('[data-step="1"]').click();
        await links.first().waitFor();
        assert.deepEqual(await pageIds(),expected.slice(offset,offset+25));
      }
      if(tickets.length){
        if(fixture){
          await overview.locator('[data-step="-1"]').click();
          assert.deepEqual(await pageIds(),expected.slice(0,25));
        }
        const id=await links.first().getAttribute('data-deal');
        await links.first().click();
        assert.equal(await page.locator('#detail[open] .execution:focus').getAttribute('data-deal'),id);
        await page.locator('[data-k=close]').click();
      }
      await page.setViewportSize({width:360,height:800});
      await page.locator('[data-k=lang]').first().click();
      await overview.locator('summary').click();
      assert.match(await overview.innerText(),/Since first snapshot/);
      if(tickets.length)await links.first().waitFor();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await page.locator('[data-k=lang]').first().click();
      await page.setViewportSize({width:1360,height:1000});
      console.log('Since first snapshot verified, fills',tickets.length);
    }
    if(!fixture){
      stage='recent archive';
      const recent=JSON.parse(python(`
import json,sqlite3
from tickmill_dashboard import PRIVATE,store
db=sqlite3.connect((PRIVATE/"history-v2.sqlite").as_uri()+"?mode=ro",uri=True)
db.execute("BEGIN")
versions=db.execute("SELECT id FROM snapshots ORDER BY captured DESC LIMIT 3").fetchall()
result=[]
for key, in versions:
    link=db.execute("SELECT base,pending FROM comparisons WHERE snapshot=?",(key,)).fetchone()
    if link is None: continue
    model=store.read(db,key)
    if link[1]:
        result.append([model["captured"],None])
        continue
    old={r[1] for r in store.read(db,link[0])["rows"]}
    result.append([model["captured"],[r[1] for r in reversed(model["rows"]) if r[1] not in old]])
print(json.dumps(result))
`));
      const panel=page.locator('.recent-updates');
      assert.equal(await panel.count(),recent.length>1?1:0);
      if(recent.length>1){
        await panel.locator('summary').click();
        const items=panel.locator('[data-update]');
        assert.equal(await items.count(),recent.length);
        for(const [i,[stamp,tickets]] of recent.entries()){
          const item=items.nth(i);
          assert.equal(await item.getAttribute('data-update'),stamp);
          const links=item.locator('[data-deal]');
          assert.deepEqual(await links.evaluateAll(nodes=>nodes.map(n=>n.dataset.deal)),tickets?.slice(0,25)||[]);
          if(!tickets)continue;
          assert.equal(numeric(await item.locator('b').innerText()),tickets.length);
          if(tickets.length){
            await links.first().click();
            const selected=await page.locator('#detail[open] .execution:focus').getAttribute('data-deal');
            assert.equal(selected,tickets[0]);
            const source=data.deals.find(d=>d.ticket===selected);
            assert.equal(await links.first().getAttribute('data-v'),source.position_id);
            await page.locator('[data-k=close]').click();
          }
        }
        await panel.locator('summary').click();
      }
      console.log('Archive transitions verified',recent.length,'added fills',recent.map(([,ids])=>ids?.length));
    }
    stage='coverage';
    await page.locator('.export-status > summary').click();
    const fields=['first_ms','full_ms','span_ms','done_ms'];
    for(const field of fields)ref.coverage[field.split('_')[0]]=distribution(ref,field).n;
    for(const [key,value] of Object.entries(ref.coverage)){
      const label=page.locator('[data-coverage="'+key+'"] b');
      assert.equal(numeric(await label.innerText()),value,key);
    }
    assert.equal(await page.locator('[data-coverage^="unfilled-"]').count(),
      Object.keys(ref.coverage).filter(k=>k.startsWith('unfilled-')).length);
    stage='unfilled orders';
    for(const key of new Set(ref.unfilled.values())){
      const group=page.locator('.unfilled-orders[data-status="'+key.slice(9)+'"]');
      await group.locator('summary').click();
      const rows=group.locator('[data-order]');
      await rows.first().waitFor();
      const tickets=()=>rows.evaluateAll(nodes=>nodes.map(row=>row.dataset.order));
      const ids=await tickets();
      assert.equal(ids.length,Math.min(25,ref.coverage[key]));
      assert.ok(ids.every(id=>ref.unfilled.get(id)===key));
      const buttons=group.locator('.unfilled-page button');
      if(ref.coverage[key]>25){
        await buttons.last().click();
        const next=await tickets();
        assert.equal(next.length,Math.min(25,ref.coverage[key]-25));
        assert.ok(next.every(id=>ref.unfilled.get(id)===key&&!ids.includes(id)));
        await buttons.first().click();
        assert.deepEqual(await tickets(),ids);
      }else assert.ok(await buttons.last().isDisabled());
      await group.locator('summary').click();
    }
    await click('page','orders');
    await click('scope','all');
    await click('period','all');
    for(const field of fields){
      stage=field;
      await click('interval',field);
      const expected=distribution(ref,field);
      const ratio=await page.locator('.order-stats p b').innerText();
      assert.deepEqual(ratio.split('/').map(numeric),[expected.n,ref.total]);
      assert.deepEqual((await values('.histogram b')).map(numeric),expected.counts);
      assert.deepEqual((await values('.short-breakdown b')).map(numeric),expected.counts[0]?expected.short:[]);
      assert.deepEqual((await values('.quantiles strong')).map(x=>x==='N/A'?null:numeric(x)),expected.quantiles);
    }
    stage='position';
    await click('interval','first_ms');
    if(ref.coverage.first){
      const button=page.locator('.rowOpen[data-order]').first();
      const id=await button.getAttribute('data-order');
      const ms=ref.measured.get(id).first_ms;
      assert.ok(Number.isFinite(ms));
      await button.click();
      const focused=page.locator('.focused-order');
      assert.equal(await focused.getAttribute('data-order'),id);
      assert.equal(numeric(await focused.locator('.pair b').nth(1).innerText()),ms);
      const deals=await page.locator('.execution').evaluateAll(rows=>rows.map(r=>r.dataset.deal));
      assert.ok(ref.links.get(id).every(f=>deals.includes(f.ticket)));
      await page.locator('[data-k=close]').click();
    }
    stage='short intervals';
    const first=distribution(ref,'first_ms');
    if(first.short[0]){
      await click('bin','ms0');
      const shown=await page.locator('.book tbody tr[data-order]').evaluateAll(rows=>rows.map(r=>r.dataset.order));
      assert.ok(shown.length&&shown.every(id=>ref.measured.get(id).first_ms===0));
      assert.deepEqual((await values('.histogram b')).map(numeric),first.counts);
      await page.setViewportSize({width:360,height:800});
      await page.locator('[data-k=lang]').first().click();
      assert.equal(await page.locator('[data-v=ms0]').getAttribute('aria-pressed'),'true');
      assert.match(await page.locator('.short-breakdown').innerText(),/timestamps match/);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    assert.equal(errors,0);
    console.log(fixture?'Synthetic v2':'Local v2',delta?'pair verified':'single verified',ref.coverage);
  }finally{await browser.close();}
}
run().catch(error=>{
  console.error('v2 verification failed at',stage,fixture?error:error.name);
  process.exitCode=1;
});
