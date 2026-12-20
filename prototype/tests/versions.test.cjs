const {test}=require('node:test');
const assert=require('node:assert/strict');
const M=require('../src/generator/market.js'),V=require('../src/analytics/versions.js');
const matches=require('../src/generator/match.json');
const data=M.generate();
test('a change at entry applies immediately, no mutation or cash movement',()=>{
  for(const account of ['Lab A','Lab B']) for(const ea of ['Trend Line','Gold Scalper']){
    const old=V.timeline(data,account,ea,'initial'),rev=V.timeline(data,account,ea,'revised');
    const changed=V.select(old,'mixed',1);
    assert.equal(changed.rows.length,1);
    const p=changed.rows[0];
    assert.equal(p.entry,1);
    assert.equal(p.exit,2);
    assert.notEqual(p.before,p.after);
    assert.ok(p.opened<old.changed && old.changed<p.closed);
    assert.equal(p.opened,rev.changed);
    assert.equal(V.select(rev,'mixed',1).rows.length,0);
    assert.equal(V.select(old,'entry',1).net-V.select(rev,'entry',1).net,p.cash);
    assert.equal(V.select(old,'whole',2).rows.length+1,V.select(old,'exit',2).rows.length);
    assert.deepEqual(old.items.map(r=>[r.id,r.cash]),rev.items.map(r=>[r.id,r.cash]));
    assert.deepEqual(V.timeline(data,account,ea,'initial'),old);
  }
});
test('guarded test comparison',()=>{
  assert.equal(matches[0].pairs.length,0);
  assert.deepEqual(matches[0].edges,['open_right']);
  assert.deepEqual(matches[1].pairs.map(p=>[p.a,p.b,p.ms,p.cash]),
     [['R1','T1',10,-200],['R2','T2',1,100]]);
  assert.notEqual(matches[0].cut,matches[1].cut);
});
