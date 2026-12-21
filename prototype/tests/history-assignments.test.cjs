const test=require('node:test');
const assert=require('node:assert/strict');
const A=require('../src/analytics/history-assignments.js');
const at=s=>Date.parse('2024-01-02T'+s+'Z');
const initial={until:at('10:00'),from:at('10:00'),confirmed:true};

test('TEST-VER-001: actual activation determines mixed periods without changing the position',()=>{
  const first=A.attribute(initial,at('09:00'),at('10:30'));
  assert.deepEqual([first.entry,first.exit,first.status],['v1','v2','mixed']);
  assert.deepEqual(first.periods.map(x=>x.status),['v1','v2']);
  const corrected=A.attribute({...initial,until:at('11:00'),from:at('11:00')},at('09:00'),at('10:30'));
  assert.equal(corrected.status,'v1');
  assert.ok(A.matches(first,'entry','v1')&&A.matches(first,'exit','v2')&&A.matches(first,'mixed'));
  assert.ok(A.matches(corrected,'whole','v1'));
  assert.equal(A.attribute(initial,at('09:30'),at('10:00')).status,'mixed');
  assert.equal(A.attribute(initial,at('10:00'),at('10:00')).status,'v2');
});
test('Conflicting, unconfirmed or missing intermediate assignments prevent full attribution',()=>{
  for(const [change,status] of [[{from:at('09:30')},'conflict'],[{from:at('10:01')},'gap'],[{confirmed:false},'unknown']]){
    const r=A.attribute({...initial,...change},at('09:00'),at('10:30'));
    assert.equal(r.status,status);
    assert.equal(A.matches(r,'mixed'),false);
    assert.ok(A.matches(r,'unclear'));
  }
});
test('Explicit training UTC only, no timezone guesses or malformed audit records',()=>{
  assert.equal(A.input('2024-01-02T10:00'),at('10:00'));
  assert.equal(A.input('2024-01-02T10:00:01'),at('10:00:01'));
  for(const text of ['','2024-01-02T24:00','2024-01-02T10:00+01:00','2024-10-27T02:00'])assert.equal(A.input(text),null);
  assert.throws(()=>A.parseLog('[{}]'));
  assert.throws(()=>A.parseLog('{"reason":"applied"}'));
  assert.deepEqual(A.parseLog(null),[]);
});
