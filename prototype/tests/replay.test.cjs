const {test}=require('node:test');
const assert=require('node:assert/strict');
const M=require('../src/generator/market.js'),Trace=require('../src/analytics/trace.js');
const Replay=require('../src/analytics/replay.js'),Risk=require('../src/analytics/risk.js');
const data=Trace.model(M.generate());
const view=Trace.select(data,{account:'Lab A',start:M.end-M.day,end:M.end,groups:[]});
function item(kind){return Trace.detail(data,view,view.rows.find(d=>d.kind===kind).id);}
test('receipt does not cause a second financial effect',()=>{
  const x=item('shift'),steps=Replay.sequence(x,Risk.path(data,x.deal));
  assert.deepEqual(steps.slice(-4).map(s=>s.kind),['register','fill','receipt','receipt']);
  assert.deepEqual(steps.slice(-4).map(s=>s.posted),[null,x.deal.cash,x.deal.cash,x.deal.cash]);
  assert.deepEqual(steps.slice(-3).map(s=>s.seen),[0,1,2]);
  assert.equal(steps.at(-3).time-steps.at(-4).time,45);
  assert.notEqual(steps.at(-1).key,steps.at(-2).key);
});
test('unseen registration and missing path remain unknown after recovery',()=>{
  const x=item('gap'),steps=Replay.sequence(x,Risk.path(data,x.deal));
  assert.equal(steps.some(s=>s.kind==='register'),false);
  assert.equal(steps.find(s=>s.kind==='gap').mark,null);
  assert.equal(steps.at(-1).complete,false);
  assert.equal(steps.at(-1).seen,1);
  assert.equal(steps.at(-1).posted,x.deal.cash);
});
test('cross-account and time mismatches rejected',()=>{
  const x=item('normal');
  for(const changes of [{account:'other'},{received:1},{deal:'other'}]){
    assert.throws(()=>Replay.sequence({...x,observations:[{...x.observations[0],...changes}]},
      Risk.path(data,x.deal)),/mismatched/);
  }
});
