const test=require('node:test');
const assert=require('node:assert/strict');
const {report,bucket,exitReason,closedGroups,winnerPaths}=require('../src/analytics/history-excursions.js');

test('Closed results include the entry costs and only the final exit reason',()=>{
  const closed=[1,-2,0,3].map((cash,pid)=>({pid,cash,periodCash:20}));
  const base={closed,earlier:closed.slice(1)};
  const paths=new Map(closed.map(({pid})=>[pid,[
    {entry:0,time:0,reason:3},{entry:1,time:pid===3?2:1,reason:5},{entry:1,time:2,reason:4}]]));
  const groups=closedGroups(base,paths,'4');
  assert.deepEqual(groups.winners,[closed[0]]);
  assert.deepEqual(groups.losers,[closed[1]]);
  assert.deepEqual(groups.flatRows,[closed[2]]);
  assert.deepEqual(groups.earlier,closed.slice(1,3));
  assert.deepEqual(closedGroups(base,paths,'ambiguous').closed,[closed[3]]);
  assert.equal(closedGroups(base,paths,'').closed.length,4);
  assert.equal(closedGroups(base,paths,'5').closed.length,0);
});

test('Winner ranking follows full net, model order and complete paths only',()=>{
  const closed=[20,50,30,0,-5,15,25,35].map((cash,pid)=>({pid:String(pid),cash,periodCash:pid===0?-1:10}));
  const paths=closed.map(({cash})=>({final:cash,loss:25,summary:{}}));
  paths[2].loss=0;
  paths[5].reason='partial_group';
  paths[6].final=26;
  delete paths[7];
  const r=winnerPaths(closed,paths,['7','3','4','1','1','0','5','6','2']);
  assert.deepEqual(r.ranked,['1','0','2']);
  assert.deepEqual(r.omitted.map(x=>x.pid),['5','6','7']);
  assert.equal(r.winners.size,6);
  assert.equal(r.winners.get('0').periodCash,-1);
});

test('Duration totals and longest spells can rank winners differently, ties keep the amount order',()=>{
  const closed=['a','b','c','d'].map(pid=>({pid,cash:50}));
  const paths=Object.fromEntries(closed.map(({pid},i)=>[pid,{final:50,loss:10,
    summary:{loss:[10,8,8,0][i],longest:[5,8,8,0][i]}}]));
  const ranked=metric=>winnerPaths(closed,paths,['c','b','d','a'],metric).ranked;
  assert.deepEqual(ranked('loss'),['a','c','b','d']);
  assert.deepEqual(ranked('longest'),['c','b','a','d']);
  assert.deepEqual(ranked('amount'),['c','b','d','a']);
});

function pair(mae,mfe,extra={}){
  return {quality:'complete',source:'LAB-1',method:'excursion-v2',point:'0.01',price:{},
    points:{mae:{value:mae},mfe:{value:mfe}},...extra};
}
function sample(reports,symbols=[]){
  const items=reports.map((_,pid)=>({pid,entry:{sym:symbols[pid]||'LAB'}}));
  return report(items,reports);
}
test('only final exits determine the reason, ties require evidence',()=>{
  const first={time:1,entry:1,reason:3},last={time:2,entry:1,reason:5};
  assert.equal(exitReason([first,last]),'5');
  assert.equal(exitReason([first,last,last]),'5');
  assert.equal(exitReason([{...first,time:2},last]),'ambiguous');
  assert.equal(exitReason([{...first,time:2,entry:0},last]),'5');
});
test('integer boundaries preserve fractional points just below an edge',()=>{
  assert.deepEqual(['0','9.99999999999999999999','10.00','24.9999','25','49.99','50',
    '99.999','100','199.9','200','2000'].map(bucket),[0,0,1,1,2,2,3,3,4,4,5,5]);
  for(const x of [undefined,null,'','-1','1e2','NaN','Infinity',' 1'])assert.equal(bucket(x),-1);
});
test('both histograms partition the same complete rows without mutating input',()=>{
  const values=['200','100','50','25','10','0'];
  const reports=values.map((v,i)=>pair(v,values[5-i]));
  const rows=reports.map((_,pid)=>Object.freeze({pid,entry:{sym:'LAB'}}));
  const result=report(Object.freeze(rows),reports);
  assert.equal(result.count,6);
  assert.deepEqual(result.bins.mae.flat(),[...rows].reverse());
  assert.deepEqual(result.bins.mfe.flat(),rows);
  assert.equal(result.bins.mae[0][0],rows[5]);
  assert.equal(result.excluded.size,0);
});
test('partial, unavailable and malformed pairs cannot enter either histogram',()=>{
  const result=sample([pair('0','0'),pair('1','2',{quality:'partial',reason:'partial_group'}),
    pair('1','2',{point:null}),undefined,pair('50',null),pair('0','1',{method:'estimate'}),
    pair('1','2',{point:'0.00'}),pair('1','2',{source:''})]);
  assert.equal(result.total,8);
  assert.equal(result.count,1);
  assert.deepEqual([...result.excluded].map(([key,v])=>[key,v.length]),
    [['partial_group',1],['no_point',2],['unavailable_stream',1],['invalid_pair',3]]);
  for(const bins of Object.values(result.bins))assert.deepEqual(bins.flat().map(x=>x.pid),[0]);
});
test('no full members means no chart, measured zero has its own observation',()=>{
  assert.equal(sample([]).bins,null);
  assert.equal(sample([undefined]).bins,null);
  assert.equal(sample([pair('0','0')]).bins.mae[0].length,1);
});
test('do not pool symbols, point sizes or quote sources',()=>{
  const a=pair('20','30');
  assert.equal(sample([a,a],['X','Y']).blocked,'symbols');
  for(const change of [{point:'0.001'},{source:'LAB-2'}]){
    const result=sample([a,{...a,...change}]);
    assert.equal(result.blocked,'basis');
    assert.equal(result.bins,null);
  }
  assert.equal(sample([a,{...a,point:'0.0100'}]).bins.mfe[2].length,2);
});
