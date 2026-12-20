const {test}=require('node:test');
const assert=require('node:assert/strict');
const M=require('../src/generator/market.js'),T=require('../src/analytics/trace.js');
const R=require('../src/analytics/risk.js'),E=require('../src/analytics/execution.js');
const C=require('../src/analytics/cases.js'),S=require('../src/analytics/snapshot.js');
const data=T.model(M.generate());
const ea=name=>data.deals.filter(d=>d.account==='Lab A'&&d.ea===name);

test('Balance, Equity and selection use the same historical cut',()=>{
  for(const account of ['Lab A','Lab B']) for(const days of [1,7,30,120]){
    const f={account,start:M.end-M.day*days,end:M.end,groups:[]};
    const view=T.select(data,f);
    const x=S.build(data,view,R,M.day,M.end);
    assert.equal(x.points.length,days+1);
    assert.equal(x.balance,account==='Lab A'?1319950:1184054);
    assert.equal(x.equity,account==='Lab A'?1295950:1184054);
    assert.equal(x.selectedChange,x.change);
    assert.equal(x.change,view.cash+x.floating);
    const gold=T.select(data,{...f,groups:['gold']});
    const y=S.build(data,gold,R,M.day,M.end);
    assert.equal(y.equity,x.equity);
    assert.equal(y.selectedChange,gold.cash);
  }
});
test('a position carried through midnight needs a mark',()=>{
  const view=T.select(data,{account:'Lab A',start:M.end-M.day,end:M.end,groups:[]});
  const bad={deals:[{...view.rows[0],opened:M.end-2*M.day}]};
  assert.throws(()=>S.build(bad,view,R,M.day,M.end),/missing_overnight_mark/);
});
test('01–03: stable group, high hit rate with losses on the path, Grid drawdown',()=>{
  const gold=ea('Gold Scalper'),range=ea('Range Trader');
  assert.ok(Math.max(...gold.map(d=>R.path(data,d).mae))<=105);
  assert.ok(gold.reduce((s,d)=>s+d.cash,0)>0);
  assert.equal(range.filter(d=>d.cash>0).length,66);
  assert.equal(range.length,72);
  assert.ok(Math.max(...range.map(d=>R.path(data,d).loss))>40000);
  let balance=0,peak=0,dd=0,high=0,worst=0,last=0;
  for(const d of ea('Gold Grid')){
    assert.ok(last<d.opened);
    last=d.time;
    for(const mark of [...R.path(data,d).points.map(p=>p.net),d.cash]){
      high=Math.max(high,balance+mark); worst=Math.max(worst,high-balance-mark);
    }
    balance+=d.cash;peak=Math.max(peak,balance);dd=Math.max(dd,peak-balance);
  }
  assert.deepEqual([balance,dd,worst],[21689,1084,35547]);
});
test('04–06: rollover, breakout, update',()=>{
  const metrics=d=>E.metrics(d,data.orders.find(o=>o.id===d.order));
  const night=ea('Night Pulse').filter(d=>d.kind==='rollover').map(metrics);
  assert.ok(night.length>0 && night.every(r=>r.elapsed===443&&r.spread===86));
  assert.ok(ea('Breakout Pro').filter(d=>d.kind==='normal').every(d=>metrics(d).adverse===15));
  const group=v=>ea('Trend Line').filter(d=>d.version===v);
  const mean=rows=>rows.reduce((s,d)=>s+d.cash,0)/rows.length;
  assert.ok(mean(group(2))>mean(group(1)));
  assert.ok(Math.max(...group(2).map(d=>R.path(data,d).mae))>Math.max(...group(1).map(d=>R.path(data,d).mae)));
});
test('09–12: partial fills, cancellation and missing volume, stop and disconnection',()=>{
  const p=C.partial('filled');
  assert.deepEqual([p.vwap,p.full,p.first,p.span],[10006,80,20,60]);
  assert.equal(C.partial('gap').vwap,null);
  assert.equal(C.partial('cancel').vwap,10000);
  assert.equal(C.stop(true).bid,C.stop(false).bid);
  assert.equal(C.stop(true).eligible,true);
  assert.equal(C.stop(false).eligible,false);
  assert.equal(C.disconnected(false).unknown,3);
  assert.equal(C.disconnected(true).unknown,0);
});
test('18–21: later revision, inverse currency, DST, lost queue',()=>{
  assert.equal(C.ledger(false).net,1900);
  assert.equal(C.ledger(true).net,0);
  assert.equal(C.exchange(80),-6250);
  assert.equal(C.exchange(null),null);
  assert.equal(C.autumn(true),1000);
  assert.equal(C.autumn(false),null);
  assert.deepEqual(C.transfer('ok').waiting,[4,5,6]);
  assert.equal(C.transfer('lost').unresolved,3);
});
