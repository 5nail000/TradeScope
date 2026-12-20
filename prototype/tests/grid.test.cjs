const {test}=require('node:test');
const assert=require('node:assert/strict');
const Grid=require('../src/generator/grid.json');
test('two directions, manager, partial exit and final burst',()=>{
  const {rows,exitSpan,gridLoss}=Grid.base;
  assert.equal(rows[3].ms,300);
  assert.deepEqual(rows[3].buy,{lots:260,depth:2,realized:2400,floating:35600,total:38000});
  assert.equal(rows[3].sell.lots,100);
  assert.equal(rows[3].fills[0].magic,77);
  assert.equal(gridLoss,40000);
  assert.equal(exitSpan,80);
  assert.deepEqual([rows[6].buy.depth,rows[6].sell.depth,rows[6].buy.total],[0,1,8400]);
  assert.equal(rows[8].gross,0);
});
test('all steps reconcile gross, net and realized money',()=>{
  for (const {rows} of Object.values(Grid)) {
    assert.equal(rows.length,9);
    for(const r of rows) {
      assert.equal(r.gross,r.buy.lots+r.sell.lots);
      assert.equal(r.net,r.buy.lots-r.sell.lots);
      assert.equal(r.grid,r.buy.total+r.sell.total);
      if(r.trend!==null) assert.equal(r.total,r.grid+r.trend);
    }
    assert.equal(rows.at(-1).total,rows.flatMap(r=>r.fills).reduce((s,f)=>s+f.cash,0));
  }
});
test('common interval and intra-frame correction',()=>{
  const {contributions,separate,dd,peak,trough}=Grid.base;
  assert.deepEqual([peak,trough,dd],[300,700,51600]);
  assert.equal(contributions.Grid+contributions.Trend,dd);
  assert.equal(separate.Grid+separate.Trend,63600);
  assert.equal(Grid.fee.dd,51900);
  assert.deepEqual(Grid.fee.rows[3].steps,[40000]);
  assert.equal(Grid.fee.rows[3].total-Grid.fee.rows[7].total,51600);
  assert.equal(Grid.gap.dd,null);
  assert.equal(Grid.gap.rows[3].grid,32000);
  assert.equal(Grid.gap.rows[3].total,null);
});
