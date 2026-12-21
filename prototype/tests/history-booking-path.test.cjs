/* Synthetic amounts in USD cents, millisecond labels on the MT5 clock. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {bookingPath}=require('../src/analytics/history-tools.js');
const {curvePoints}=require('../src/charts/curve.js');
const fill=(time,cash,commission=0)=>({time,cash,commission});

test('a tied pair cannot create a temporary peak or trough',()=>{
  const a=fill(3,800,-11),b=fill(3,-750,2);
  const path=bookingPath([a,b]);
  assert.deepEqual(path,bookingPath([b,a]));
  assert.deepEqual([path.tied,path.mixed,path.dd,path.net,path.episode],[1,1,0,50,null]);
  assert.deepEqual(curvePoints(path.points,1,6,'fees').map(p=>p.value),[0,-9,-9]);
});
test('last matching peak, first worst fall and first recovery are selected',()=>{
  const rows=[fill(1,12),fill(2,-2),fill(3,2),fill(4,-7),fill(4,1),fill(5,1),fill(6,-1),fill(7,6),fill(8,1)];
  const {episode:e,points,dd}=bookingPath(rows);
  assert.deepEqual([e.high.time,e.low.time,e.recovery.time,dd],[3,4,7,-6]);
  assert.equal(rows.slice(e.high.after,e.low.after).reduce((s,d)=>s+d.cash,0),dd);
  assert.equal(Math.min(...curvePoints(points,0,10,'drawdown').map(p=>p.value)),dd);
});
test('period start and missing recovery remain distinct from observed zero',()=>{
  const {episode}=bookingPath([fill(1,-12),fill(2,6)]);
  assert.equal(episode.high,null);
  assert.equal(episode.recovery,null);
  assert.equal(bookingPath([]).episode,null);
  assert.throws(()=>bookingPath([fill(2,1),fill(1,-3)]),/order/);
  assert.throws(()=>bookingPath([fill(1,0.1)]),/amount/);
});
