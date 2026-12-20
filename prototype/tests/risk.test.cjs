const {test} = require('node:test');
const assert = require('node:assert/strict');
const Risk = require('../src/analytics/risk.js');
const Market = require('../src/generator/market.js');
const raw = require('../src/analytics/trace.js').model(Market.generate());
test('TEST-MAE-001 • SELL uses Ask and keeps two distinct marks at the same ms',()=>{
  const r=Risk.example();
  assert.equal(r.quote,'Ask');
  assert.deepEqual(r.points.map(p=>p.net),[-200,30000,-1000,-5000,12000]);
  assert.equal(r.points[2].time,r.points[3].time);
  assert.deepEqual([r.mae,r.mfe,r.loss,r.drop,r.last],[50,300,5000,35000,12000]);
});
test('BUY uses Bid, bad quote makes full risk unknown without losing final cash',()=>{
  const d={opened:0,time:10,side:'BUY',cash:1500};
  const ticks=[{time:1,bid:900,ask:1000},{time:2,bid:1300,ask:1400}];
  const r=Risk.summarize(d,ticks,5,1000);
  assert.deepEqual([r.mae,r.mfe,r.loss,r.last],[100,300,500,1500]);
  const gap=Risk.summarize(d,[...ticks,{time:3,bid:0,ask:0}],5,1000);
  assert.deepEqual([gap.mae,gap.mfe,gap.drop,gap.loss,gap.last],[null,null,null,null,1500]);
  assert.throws(()=>Risk.summarize(d,ticks.reverse(),5,1000),/tick_order/);
});
test('open risk is outside realized totals and respects source filters',()=>{
  const [a]=Risk.active(raw,{account:'Lab A',groups:[]},Market.end-1);
  assert.deepEqual([a.risk.mae,a.risk.last,a.n,a.p95],[3600,-24000,9,1681]);
  assert.ok(raw.deals.every(d=>d.position!==a.id));
  for (const f of [{groups:['gold']},{symbol:'XAUUSD'},{side:'SELL'},{account:'Lab B'}]) {
    assert.equal(Risk.active(raw,{account:'Lab A',groups:[],...f},Market.end-1).length,0);
  }
  const after={...raw,deals:raw.deals.concat({...raw.deals.find(r=>r.ea===a.ea),time:a.time})};
  assert.deepEqual(Risk.active(after,{account:'Lab A',groups:[]},Market.end-1),[a]);
});
test('each closed result agrees with its ledger, all missing paths visible',()=>{
  let incomplete=0;
  for(const d of raw.deals){
    const r=Risk.path(raw,d);
    assert.equal(r.last,d.cash);
    if(!r.complete){incomplete++; assert.equal(r.mae,null);}
    else assert.ok(r.drop>=r.loss && r.loss>=Math.max(0,-d.cash));
  }
  // Three explicit gaps. D1581's gap is also inside 19 other live intervals.
  assert.equal(incomplete,22);
});
