const {test}=require('node:test');
const assert=require('node:assert/strict');
const Orders=require('../src/analytics/history-orders.js');
const Tools=require('../src/analytics/history-tools.js');
const state={scope:'ea',selected:[]};
const midnight=Date.parse('2024-01-01');
const order={setup:'2023-12-31 23:59:59.995',quality:'observed',status:'filled',side:'SELL',
  symbol:'T',origin:0,fills:2,first_ms:20,full_ms:1020,span_ms:1000,done_ms:1021};
const fills=[15,1015].map(ms=>({order:'21',time:midnight+ms,pid:'17',ea:'101',entry:1,magic:'0'}));
const index=Orders.index({'21':order,'22':{...order,setup:'2024-01-01 00:00:00.000',status:'cancelled',
  first_ms:null,full_ms:null,span_ms:null,fills:0},'23':{...order,setup:null}},fills);

test('Order time selects the whole order across midnight, keeping owner and overlapping groups once',()=>{
  const groups=['a','b'].map(id=>({id,members:[Tools.key({ea:'101',sym:'T'})]}));
  const match=Tools.matcher(groups,['a','b'],new Map([['17','2023-12-31']]));
  const s=Orders.select(index,midnight-5,midnight,{...state,selected:['a','b'],ea:'101',leg:'exit',direction:'SELL'},match);
  assert.equal(s.included.length,1);
  assert.equal(s.included[0].pid,'17');
  assert.equal(s.undated,1);
  assert.equal(s.overlap,1);
  assert.equal(Orders.report(s.included,'full_ms').p50,1020);
  for(const filter of [{scope:'manual'},{leg:'entry'},{ea:'0'},{direction:'BUY'},{sym:'X'},{outcome:'cancelled'}])
    assert.equal(Orders.select(index,midnight-5,midnight,{...state,...filter}).included.length,0);
});
test('Unlinked cancellations stay at account level, never attributed to a manual or EA entry',()=>{
  const s=Orders.select(index,midnight,midnight+1,state);
  assert.equal(s.unassigned,1);
  assert.equal(s.included.length,0);
  const a=Orders.select(index,midnight,midnight+1,{...state,scope:'all'}).included;
  assert.equal(a.length,1);
  assert.equal(Orders.report(a,'done_ms').p50,1021);
  assert.equal(Orders.report(a,'first_ms').reasons.get('no_fills'),1);
  assert.equal(Orders.report(a,'first_ms').p95,null);
});
test('Percentiles and shares use only measured market intervals, exact boundaries included',()=>{
  const values=[0,49,50,99,100,249,250,499,500,999,1000,1020];
  const items=values.map(first_ms=>({...index[0],first_ms}));
  const r=Orders.report([...items,{...index[0],market:false,quality:'pending'},
    {...index[0],quality:'conflict'},{...index[0],quality:'missing_volume'}],'first_ms');
  assert.deepEqual(r.counts,[2,2,2,2,2,2]);
  assert.deepEqual([r.total,r.n,r.p50,r.p90,r.p95,r.p99,r.over500,r.over1000],[14,12,249.5,1000,1020,1020,4,2]);
  assert.equal(r.items.filter(x=>x.bin==='na').length,3);
  assert.deepEqual([...r.reasons],[['pending',1],['conflict',1],['missing_volume',1]]);
});
test('Each metric has its own coverage and exclusions',()=>{
  const items=[{...index[0],status:'cancelled',full_ms:null},{...index[0],fills:1,span_ms:null},
    {...index[0],quality:'missing_volume',first_ms:null,full_ms:null,span_ms:null}];
  const reports=['first_ms','full_ms','span_ms','done_ms'].map(k=>Orders.report(items,k));
  assert.deepEqual(reports.map(r=>r.n),[2,1,1,3]);
  assert.equal(reports[1].reasons.get('cancelled'),1);
  assert.equal(reports[2].reasons.get('single'),1);
  for(const r of reports)assert.equal(r.n+[...r.reasons.values()].reduce((a,b)=>a+b,0),3);
});
