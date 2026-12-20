const {test}=require('node:test');
const assert=require('node:assert/strict');
const M=require('../src/generator/market.js'),E=require('../src/analytics/execution.js');
const fixture=M.generate(), rows=fixture.deals.filter(d=>d.kind==='shift');
const lookup=d=>fixture.orders.find(o=>o.account===d.account && o.id===d.order);

test('shift without crossing a second',()=>{
  const report=E.windows([...rows].reverse(),lookup);
  assert.equal(report.shift,true);
  assert.deepEqual(report.groups.map(w=>[w.p50,w.p95,w.p99,w.over500,w.over1000,w.ping,w.spread,w.slip]),
    [[45,45,45,0,0,32,12,1],[980,980,980,20,0,32,12,8],[980,980,980,20,0,32,18,11]]);
});
test('incomplete and heterogeneous series are not evidence of a shift',()=>{
  assert.equal(E.windows(rows.slice(1),lookup),null);
  for(const field of ['volume','config','version','symbol','account','side','ea']){
    assert.equal(E.windows([{...rows[0],[field]:null},...rows.slice(1)],lookup),null);
  }
  assert.equal(E.windows(rows,d=>d===rows[2]?null:lookup(d)),null);
  assert.equal(E.windows(rows,d=>({...lookup(d),registered:d.time-45})).shift,false);
});
test('side reversal at exit and quote validity',()=>{
  const q={time:9,bid:100,ask:102};
  assert.equal(E.compare('BUY',103,10,q,1).adverse,1);
  assert.equal(E.compare('SELL',101,10,q,1).adverse,-1);
  for(const [quote,why] of [[null,'missing'],[{...q,time:11},'future'],[{...q,time:8},'stale'],[{...q,bid:103},'invalid']]){
    const x=E.compare('SELL',100,10,quote,1);
    assert.deepEqual([x.reason,x.reference,x.adverse,x.spread],[why,null,null,null]);
  }
  for(const d of fixture.deals){
    const x=E.metrics(d,lookup(d));
    assert.notEqual(d.side,x.exit);
    assert.equal(x.basis,d.side==='BUY'?'Bid':'Ask');
    if(d.kind==='gap') assert.deepEqual([x.elapsed,x.spread,x.adverse],[null,null,null]);
  }
});
test('single outlier versus shift, even median, no invented zero',()=>{
  const s=E.summary([...Array(19).fill(45),1000,null]);
  assert.deepEqual([s.n,s.total,s.over1000,s.p50,s.p95,s.p99],[20,21,1,45,45,1000]);
  assert.equal(E.summary([1,4]).p50,2.5);
  assert.equal(E.summary([null]).p50,null);
});
