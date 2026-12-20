const {test}=require('node:test');
const assert=require('node:assert/strict');
const Market=require('../src/generator/market.js');
const Trace=require('../src/analytics/trace.js');
const Execution=require('../src/analytics/execution.js');
const Risk=require('../src/analytics/risk.js');
const Replay=require('../src/analytics/replay.js');
const data=Trace.model(Market.generate());
const paths=new Map(data.deals.map(d=>[d.id,Risk.path(data,d)]));
const orders=new Map(data.orders.map(o=>[o.id,o]));

test('UIA-001: every position sees exactly the marks in its account, instrument and open interval',()=>{
  const events=[];
  for(const d of data.deals){
    const own=paths.get(d.id).points.filter(p=>p.id.startsWith(d.id+'·T'));
    assert.equal(own.length,7);
    for(const q of own) events.push({d,q});
    const {quote}=Execution.metrics(d,orders.get(d.order));
    if(quote) events.push({d,q:quote});
  }
  assert.equal(events.length,1581*7+1578);
  events.sort((a,b)=>a.q.time-b.q.time || (a.q.id<b.q.id?-1:1));
  for(const d of data.deals){
    const marks=events.filter(e=>e.d.account===d.account && e.d.symbol===d.symbol &&
      e.q.time>d.opened && e.q.time<d.time).map(e=>e.q);
    const p=paths.get(d.id);
    assert.deepEqual(p.points.map(q=>q.id),marks.map(q=>q.id),d.id);
    const moves=marks.filter(q=>q.bid!=null).map(q=>d.side==='BUY'?q.bid-100000:100000-q.ask);
    assert.ok(Math.abs(p.observed.mae-Math.max(0,-Math.min(...moves)))<1e-8,d.id);
    assert.ok(Math.abs(p.observed.mfe-Math.max(0,...moves))<1e-8,d.id);
    assert.equal(p.complete,marks.length===moves.length);
  }
  const shift=data.deals.filter(d=>d.kind==='shift').map(d=>paths.get(d.id));
  assert.equal(shift.filter(p=>!p.complete).length,19);
  for(const p of shift){
    assert.ok(p.observed.mae>=339 && p.observed.mfe>=234);
    assert.equal(p.low.time,p.high.time);
    assert.equal(p.low.id,'D1559·T3');
    assert.equal(p.high.id,'D1529·T5');
  }
  assert.equal(paths.get('D1580').mae,null);
  assert.equal(paths.get('D1561').complete,true); // gap exactly at exit
  assert.equal(paths.get('D1562').complete,false);
});

test('UIA-002: one executable reference, same price, side, time and cash in Replay for both sides',()=>{
  let found=0;
  for(const d of data.deals){
    const order=orders.get(d.order),x=Execution.metrics(d,order),p=paths.get(d.id);
    const steps=Replay.sequence({deal:d,order,elapsed:x.elapsed,observations:[]},p);
    const refs=steps.filter(s=>s.referenceFor===d.id);
    assert.equal(refs.length,order.registered==null?0:1);
    assert.equal(steps.at(-1).posted,d.cash);
    if(!refs.length) continue;
    const q=refs[0];
    found++;
    assert.equal(q.time,order.registered-1);
    assert.equal(q.price,x.reference);
    assert.equal(q.id,x.quote.id);
    assert.equal(q.mark,d.gross+Math.round(d.volume*x.adverse));
    assert.equal(q.posted,null);
    assert.equal(p.quote,x.basis);
  }
  assert.equal(found,1578);
  assert.equal(paths.get('D0300').mfe,624);
  assert.equal(paths.get('D0850').mfe,213.7);
  assert.equal(paths.get('D0848').mae,384.2);
  assert.equal(paths.get('D1071').drop,4967);
  assert.equal(paths.get('D1107').drop,4715);
});

test('UIA-001: 256 group selections preserve closed totals and shared gaps in detailed reports',()=>{
  const Report=require('../src/analytics/report.js');
  const groups=['gold','scalp','grid','trend','author'];
  const end=Market.end;
  for(const account of ['Lab A','Lab B']){
    const gaps=data.deals.filter(d=>d.account===account&&d.kind==='gap');
    for(const days of [1,7,30,120]){
      const start=end-days*Market.day;
      for(let mask=0;mask<32;mask++){
        const selected=groups.filter((g,i)=>mask&(1<<i));
        const view=Trace.select(data,{account,start,end,groups:selected});
        const expected=data.deals.filter(d=>d.account===account && d.time>=start && d.time<end &&
          (!mask || d.groups.some(g=>selected.includes(g))));
        assert.deepEqual(view.rows.map(d=>d.id),expected.map(d=>d.id));
        const report=Report.project(view.rows,'detail',[],d=>!Risk.path(data,d).complete).public;
        assert.equal(report.net,expected.reduce((sum,d)=>sum+d.gross+d.commission,0));
        assert.deepEqual(report.records.map(r=>r.partial),expected.map(d=>gaps.some(g=>{
          const time=g.opened+(g.time-g.opened)*3/8;
          return d.symbol===g.symbol && d.opened<time && time<d.time;
        })));
      }
    }
  }
});
