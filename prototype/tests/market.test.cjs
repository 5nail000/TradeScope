const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const Market = require('../src/generator/market.js');
const Trace = require('../src/analytics/trace.js');
const raw = Market.generate();
const m = Trace.model(raw);
const view = (account,days,groups=[])=>Trace.select(m,{account,start:Market.end-days*Market.day,end:Market.end,groups});

test('one reproducible synthetic history',()=>{
  assert.equal(createHash('sha256').update(JSON.stringify(raw)).digest('hex'),
    'fe250fce73b7be5707a830c5bbb5131a9e81dcbb687aebca7db68fa5d4f5570b');
  assert.deepEqual(raw,Market.generate());
  assert.equal(new Set(raw.deals.map(d=>d.ea)).size,12);
  assert.equal(new Set(raw.deals.map(d=>d.symbol)).size,7);
  assert.equal(m.deals.length,1581);
  assert.equal(m.observations.length,3159);
  assert.equal(m.orders.length,m.deals.length);
  assert.ok(m.deals.every(r=>r.time>=Market.end-120*Market.day && r.time<Market.end &&
     r.cash===r.gross+r.commission && r.opened<r.time));
});
test('all supported account periods in cents',()=>{
  for (const [a,values] of [['Lab A',[16645,54987,82494,319950]],['Lab B',[8302,12361,71873,184054]]]) {
    assert.deepEqual([1,7,30,120].map(days=>view(a,days).cash),values);
  }
  const both=view('Lab A',30,['gold','scalp']);
  assert.deepEqual(both.groups.map(g=>g.cash),[19080,30861]);
  assert.equal(both.cash,38526);
  assert.equal(both.rows.length,96);
  assert.equal(both.overlap.length,19);
});
test('TEST-LAT-002 and missing times do not imply response times',()=>{
  const v=view('Lab A',30);
  const items=v.rows.map(d=>Trace.detail(m,v,d.id));
  const shift=items.filter(x=>x.deal.kind==='shift');
  assert.equal(shift.length,60);
  assert.ok(shift.every((x,i)=>x.elapsed===(i<20?45:980)&&x.order.ping===32&&x.response===null));
  assert.equal(items.filter(x=>x.elapsed===null).length,2);
  assert.ok(items.every(x=>x.observations.length===(x.elapsed===null?1:2)));
});
