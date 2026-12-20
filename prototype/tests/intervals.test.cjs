const {test}=require('node:test');
const assert=require('node:assert/strict');
const Market=require('../src/generator/market.js');
const Trace=require('../src/analytics/trace.js');
const Execution=require('../src/analytics/execution.js');
const {curvePoints}=require('../src/charts/curve.js');
const m=Trace.model(Market.generate());
const filter={account:'Lab A',start:Market.end-30*Market.day,end:Market.end,groups:[]};

test('fees are signed components already present in net',()=>{
  const v=Trace.select(m,filter);
  const fees=curvePoints(v.rows,filter.start,filter.end,'fees');
  assert.equal(fees[0].value,0);
  assert.equal(fees.at(-1).value,-33268);
  assert.equal(v.rows.reduce((s,d)=>s+d.gross,0)+fees.at(-1).value,v.cash);
  assert.equal(v.cash,82494);
  assert.deepEqual(curvePoints([{time:1,commission:-200},{time:2,commission:80}],0,5,'fees')
    .map(x=>x.value),[0,-200,-120,-120]);
  assert.throws(()=>curvePoints([{time:1}],0,5,'fees'),/missing_commission/);
});
test('boundaries are disjoint, unknown never means zero',()=>{
  assert.deepEqual(Execution.distribution([0,49,50,99,100,249,250,499,500,999,1000,4000,null]),
    [2,2,2,2,2,2,1]);
  assert.throws(()=>Execution.bucket(-1),/invalid_interval/);
});
test('histogram counts reconcile with 30-day account and threshold totals',()=>{
  const orders=new Map(m.orders.map(o=>[o.id,o]));
  const values=Trace.select(m,filter).rows.map(d=>{
    const time=orders.get(d.order).registered;
    return time==null?null:d.time-time;
  });
  const counts=Execution.distribution(values),summary=Execution.summary(values);
  assert.deepEqual(counts,[113,119,0,5,40,0,2]);
  assert.equal(counts.reduce((s,n)=>s+n,0),summary.total);
  assert.equal(counts[4]+counts[5],summary.over500);
  assert.equal(counts[5],summary.over1000);
  assert.equal(counts[6],summary.total-summary.n);
});
