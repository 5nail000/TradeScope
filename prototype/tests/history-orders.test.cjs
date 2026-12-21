const {test}=require('node:test');
const assert=require('node:assert/strict');
const Orders=require('../src/analytics/history-orders.js');
test('Short MT5 intervals partition the first bar without including missing values',()=>{
  const values=[null,0,1,2,9,10,49,50,1000];
  const rows=values.map(first_ms=>({market:true,quality:'observed',fills:1,first_ms}));
  const report=Orders.report(rows,'first_ms');
  const groups=[...Orders.shortRanges.keys()].map(k=>Orders.filterItems(report.items,k).map(x=>x.value));
  assert.deepEqual(groups,[[0],[1],[9,2],[49,10]]);
  assert.equal(groups.flat().length,report.counts[0]);
  assert.equal(Orders.filterItems(report.items,'na').length,1);
});
const Tools=require('../src/analytics/history-tools.js');
test('Exact lookup preserves 64-bit strings, overlapping identifiers and all fills',()=>{
  const id='18446744073709551615',other='18446744073709551614';
  const rows=[{pid:id,id:other,order:id},{pid:id,id:'2',order:id},{pid:'3',id,order:'4'},
    {pid:'5',id:'6',order:id}];
  const positions=new Map([[id,rows.slice(0,2)]]);
  const r=Orders.ticketMatches(' # '+id+' ',rows,positions);
  assert.equal(r.position,rows[0]);
  assert.equal(r.deal,rows[2]);
  assert.deepEqual([...r.orderFills.values()],[rows.slice(0,2),[rows[3]]]);
  assert.equal(Orders.ticketMatches(other,rows,positions).deal,rows[0]);
  assert.equal(Orders.ticketMatches('7',rows,positions,{'7':{fills:0}}).record.fills,0);
  for(const input of ['0','00','01','1e1','-1','#','1.0',id+'0','18446744073709551616','<b>1','1 2'])
    assert.equal(Orders.ticketMatches(input,rows,positions),null);
});
test('Planned windows compare quantiles and cumulative shares, independently of inspected orders',()=>{
  const none={hits:[],denominator:20};
  const base={index:0,n:20,complete:true,orders:['1','2'],p50:45,p90:45,p95:45,p99:45,
    at_least_500:none,at_least_1000:none};
  const w={...base,index:1,orders:['21','22'],p99:1000,at_least_500:{hits:['22'],denominator:20},
    at_least_1000:{hits:['22'],denominator:20}};
  const r=Orders.windowComparison(base,w,'current.500');
  assert.deepEqual(r.ids,['22']);
  assert.deepEqual(r.delta,{p50:0,p90:0,p95:0,p99:955,at_least_500:5,at_least_1000:5});
  const previous=Orders.windowComparison(base,w,'base.all');
  assert.deepEqual(previous.delta,r.delta);
  assert.deepEqual(previous.ids,base.orders);
  assert.notEqual(previous.ids,base.orders);
  const ambiguous={...w,at_least_500:{hits:[],denominator:19}};
  const x=Orders.windowComparison(base,ambiguous,'current.all');
  assert.equal(x.delta.at_least_500,null);
  assert.equal(x.delta.at_least_1000,5);
});
test('Incomplete window or unavailable baseline never yields zero change',()=>{
  const valid={index:1,complete:true,n:20,p50:45,at_least_500:{hits:[],denominator:20},at_least_1000:{hits:[],denominator:20}};
  const gap={...valid,complete:false,n:19,excluded:[{ticket:'60'}]};
  const r=Orders.windowComparison(valid,gap,'current.excluded');
  assert.deepEqual(r.ids,['60']);
  assert.ok(Object.values(r.delta).every(v=>v===null));
  const s=Orders.windowComparison(gap,valid,'base.excluded');
  assert.ok(Object.values(s.delta).every(v=>v===null));
});

const state={scope:'ea',selected:[]};
const midnight=Date.parse('2024-01-01');
const order={setup:'2023-12-31 23:59:59.995',quality:'observed',status:'filled',side:'SELL',
  symbol:'T',origin:0,fills:2,first_ms:20,full_ms:1020,span_ms:1000,done_ms:1021};
const fills=[15,1015].map(ms=>({order:'21',time:midnight+ms,pid:'17',ea:'101',entry:1,magic:'0'}));
const index=Orders.index({'21':order,'22':{...order,setup:'2024-01-01 00:00:00.000',status:'cancelled',
  first_ms:null,full_ms:null,span_ms:null,fills:0},'23':{...order,setup:null}},fills);

test('Overview distinguishes non-market exclusions, missing first fills and zero',()=>{
  const rows=[...index,{...index[0],id:'24',market:false,quality:'protective'},
    {...index[0],id:'25',first_ms:0}];
  const all=Orders.overview(rows,midnight-5,midnight+1,{...state,scope:'all'});
  assert.deepEqual([all.registrations,all.total,all.n,all.undated],[4,3,2,1]);
  assert.deepEqual(Object.fromEntries(all.omissions),{no_fills:1,protective:1});
  const ea=Orders.overview(rows,midnight-5,midnight+1,state);
  assert.equal(ea.unassigned,1);
  assert.deepEqual(Object.fromEntries(ea.omissions),{protective:1});
});

test('An absent snapshot, an empty inventory and an unmeasured position differ',()=>{
  assert.deepEqual(Tools.snapshotQuality(null,[],{}),{boundaries:1,price:null,points:null,issues:[]});
  assert.equal(Tools.snapshotQuality(null,null,{}).boundaries,0);
  const p={pid:'1'};
  assert.equal(Tools.snapshotQuality([], [p],null).price,null);
  const missing=Tools.snapshotQuality([], [p],{});
  assert.deepEqual([missing.boundaries,missing.price,missing.points],[2,0,0]);
  assert.equal(missing.issues[0].reason,'unavailable_stream');
  const price=Tools.snapshotQuality([], [p],{1:{quality:'complete',price:{},point:null}});
  assert.deepEqual([price.price,price.points,price.issues[0].reason],[1,0,'no_point']);
});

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
  assert.equal(Orders.filterItems(r.items,'na').length,3);
  for(const [key,expected] of [['over500',[1020,1000,999,500]],['over1000',[1020,1000]],['4',[999,500]],['5',[1020,1000]]]){
    const rows=Orders.filterItems(r.items,key);
    assert.deepEqual(rows.map(x=>x.value),expected);
    if(Orders.thresholds.has(key))assert.equal(rows.length,r[key]);
  }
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

test('Overview reuses registration boundaries and ignores hidden distribution filters',()=>{
  const groups=['a','b'].map(id=>({id,members:[Tools.key({ea:'101',sym:'T'})]}));
  const match=Tools.matcher(groups,['a','b'],new Map([['17','2023-12-31']]));
  const selection={...state,selected:['a','b'],sym:'T',ea:'101'};
  const r=Orders.overview(index,midnight-5,midnight,{...selection,leg:'entry',outcome:'cancelled'},match);
  const reference=Orders.report(Orders.select(index,midnight-5,midnight,selection,match).included,'first_ms');
  for(const key of ['n','total','p50','p95','over500','over1000'])assert.equal(r[key],reference[key]);
  assert.equal(r.n,1);
  assert.equal(r.p50,20);
  assert.equal(Orders.overview(index,midnight,midnight+1,selection,match).registrations,0);
});
test('Overview distinguishes missing, zero, 1000 ms, and a complete synthetic shift plan',()=>{
  const all={scope:'all',selected:[]};
  const empty=Orders.overview(index,midnight,midnight+1,all);
  assert.deepEqual([empty.registrations,empty.total,empty.n,empty.p50],[1,1,0,null]);
  const data=[{...index[0],first_ms:0},{...index[1],first_ms:1000,fills:1}];
  const study={windows:[{orders:['21']},{orders:['22'],index:1,shift:true,delta:935}]};
  const report=Orders.overview(data,midnight-5,midnight+1,all,null,study);
  assert.deepEqual([report.n,report.p50,report.p95,report.over1000],[2,500,1000,1]);
  assert.equal(report.shift.count,2);
  assert.equal(Orders.overview(data,midnight-5,midnight+1,all).shift,null);
  assert.equal(Orders.overview(data,midnight-5,midnight,all,null,study).shift,null);
  assert.equal(Orders.overview(data,midnight-5,midnight+1,state,null,study).shift,null);
});

test('Cumulative links agree with each metric and ignore unavailable values even at the boundary',()=>{
  const rows=[{...index[0],first_ms:500},{...index[0],quality:'conflict',first_ms:1000},
    {...index[0],market:false,quality:'pending',first_ms:999},index[1]];
  for(const field of ['first_ms','full_ms','done_ms','span_ms']){
    const r=Orders.report(rows,field);
    for(const key of Orders.thresholds.keys()){
      const selected=Orders.filterItems(r.items,key);
      assert.equal(selected.length,r[key]);
      assert.ok(selected.every(x=>!x.reason&&x.row.market));
    }
  }
  const missing=Orders.report(rows.slice(1),'first_ms');
  assert.equal(missing.n,0);
  assert.deepEqual(Orders.filterItems(missing.items,'over500'),[]);
});

test('Slow profiles split Magic, symbol, leg, side and volume, retaining coverage and exact drill-down',()=>{
  const base={...index[0],first_ms:500,volume:'0.1'};
  const rows=[{}, {first_ms:1000}, {first_ms:499}, {quality:'conflict'}, {market:false,quality:'pending'},
    {sym:'U'}, {ea:'202'}, {leg:'entry'}, {side:'BUY'}, {volume:'0.2'}, {ea:'manual'},
    {ea:undefined,leg:'unknown'}, {ea:'303',first_ms:0}, {time:midnight+1}].map((x,i)=>({...base,id:String(i),...x}));
  const all={scope:'all',selected:[]};
  const overview=Orders.overview(rows,midnight-5,midnight+1,all);
  assert.equal(overview.profiles.length,8);
  const top=overview.profiles[0];
  assert.deepEqual([top.ea,top.n,top.total,top.p50,top.p95,top.over500,top.over1000],['101',3,4,500,1000,2,1]);
  for(const key of Orders.thresholds.keys()){
    const ids=[];
    for(const p of overview.profiles){
      const s={...all,...Orders.profileFilters(p)};
      const detail=Orders.report(Orders.select(rows,midnight-5,midnight+1,s).included,'first_ms');
      for(const field of ['n','total','p50','p95',key])assert.equal(detail[field],p[field]);
      ids.push(...Orders.filterItems(detail.items,key).map(x=>x.row.id));
    }
    assert.equal(ids.length,overview[key]);
    assert.equal(new Set(ids).size,ids.length);
  }
  const overlap=Orders.overview(rows,midnight-5,midnight+1,{...state,selected:['a','b'],ea:'101',sym:'T'},()=>['a','b']);
  assert.equal(overlap.profiles.length,4);
  assert.equal(overlap.over500,5);
  assert.deepEqual(Orders.overview(rows,midnight,midnight+1,all).profiles,[]);
});

test('Scenario quotes require a unique planned window, matching order, position, timestamps and side',()=>{
  const orders=new Map([['21',index[0]]]),plan=[{orders:[]},{orders:['21']}];
  const quote={pid:'17',side:'SELL',symbol:'T',events:[{event:order.setup,state:'ok'},
    {event:'2024-01-01 00:00:00.015',state:'gap'}]};
  const row={setup:'10',first:null,reasons:['ok','gap']};
  const scenario={quotes:{21:quote},windows:[{rows:{}},{rows:{21:row}}]};
  const join=(input,windows=plan)=>Orders.quoteIndex(orders,windows,input);
  assert.equal(join(scenario).get('21'),row);
  assert.equal(join(scenario,[...plan,plan[1]]).size,0);
  assert.equal(join(scenario,[plan[1]]).size,0);
  for(const change of [{pid:'2'},{side:'BUY'},{symbol:'U'},{events:quote.events.slice(0,1)},
      {events:[quote.events[0],{event:'2024-01-01 00:00:00.016',state:'gap'}]},
      {events:[quote.events[0],{...quote.events[1],state:'ok'}]}]){
    assert.equal(join({...scenario,quotes:{21:{...quote,...change}}}).size,0);
  }
});

test('Overview legs reconcile with filtered distributions, including unlinked orders',()=>{
  const data=[...index,{...index[0],id:'24',leg:'entry',first_ms:980},{...index[0],id:'25',market:false}];
  const all={scope:'all',selected:[]};
  const overview=Orders.overview(data,midnight-5,midnight+1,all);
  assert.deepEqual(overview.legs.map(r=>[r.leg,r.n,r.total,r.p50]),
    [['entry',1,1,980],['exit',1,1,20],['unknown',0,1,null]]);
  for(const field of ['n','total','over500','over1000'])
    assert.equal(overview.legs.reduce((sum,r)=>sum+r[field],0),overview[field]);
  for(const leg of overview.legs){
    const detail=Orders.report(Orders.select(data,midnight-5,midnight+1,{...all,leg:leg.leg}).included,'first_ms');
    for(const field of ['n','total','p50','p95'])assert.equal(detail[field],leg[field]);
  }
  assert.equal(Orders.overview(data,midnight-5,midnight+1,state).legs.length,2);
});
