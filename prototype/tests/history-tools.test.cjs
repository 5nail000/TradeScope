const assert=require('node:assert/strict');
const test=require('node:test');
const {period,select,key}=require('../src/analytics/history-tools.js');

test('Calendar to date, previous full periods and Monday weeks',()=>{
  const examples=[
    ['day','2026-12-20','2026-12-19'],
    ['week','2026-12-14','2026-12-07'],
    ['month','2026-12-01','2026-11-01'],
    ['quarter','2026-10-01','2026-07-01'],
    ['year','2026-01-01','2025-01-01']
  ];
  for(const [unit,start,prior] of examples){
    const current=period('2026-12-20',unit);
    assert.deepEqual(current,{start,end:'2026-12-20',until:'2026-12-21'});
    const previous=period('2026-12-20',unit,1);
    assert.equal(previous.start,prior);
    assert.equal(previous.until,start);
    assert.equal(period('2026-12-20',unit,2).until,prior);
  }
  assert.equal(period('2026-12-20','month',1).end,'2026-11-30');
  assert.equal(period('2026-12-14','week').start,'2026-12-14');
});
test('Leap February, quarter and year rollover, half-open boundary',()=>{
  assert.equal(period('2024-03-31','month',1).end,'2024-02-29');
  assert.equal(period('2025-03-31','month',1).end,'2025-02-28');
  assert.equal(period('2026-01-01','week').start,'2025-12-29');
  assert.equal(period('2026-01-01','quarter',1).start,'2025-10-01');
  assert.equal(period('2026-01-01','year',1).end,'2025-12-31');
  const until=Date.parse('2026-12-01');
  for(const back of [0,1]){
    const p=period('2026-12-20','month',back);
    assert.deepEqual([until-1,until].filter(t=>t>=Date.parse(p.start)&&t<Date.parse(p.until)),[until-back]);
  }
});
test('Entry day defines ownership across months, symbols and manual exits',()=>{
  const x={ea:'1',pid:'p',sym:'X',cash:-1},y={...x,sym:'Y',pid:'q',cash:9};
  const exit={...x,cash:20,magic:'0',date:'2026-12-01'};
  const dates=new Map([['p','2026-11-30'],['q','2026-12-01']]);
  const groups=[{id:'one',members:[key(x),key(y)],until:'2026-12-01'},
    {id:'two',members:[key(x)],from:'2026-11-30'}];
  const result=select([x,y,exit],groups,['two','one','two'],dates);
  assert.deepEqual(result.included,[x,exit]);
  assert.equal(result.overlap,2);
  assert.equal(result.totals.get('one'),19);
  assert.deepEqual(select([x,y],groups,['one','two'],dates).included,[x]);
  assert.deepEqual(select([y],groups,[],dates).included,[y]);
  assert.throws(()=>select([x],groups,['unknown'],dates));
});
const {daily}=require('../src/analytics/history-tools.js');
test('Daily results respect a clipped month, the archive and snapshot, empty and flat days',()=>{
  const args=['2024-02-01','2024-02-03','2024-02-25','2024-02-02','2024-02-27'];
  const list=[{ts:'2024-02-03 00:00:00',cash:13},{ts:'2024-02-03 18:00:00',cash:-13},
    {ts:'2024-02-25 23:59:59.999',cash:-61}];
  const {days,offset,cash}=daily(list,...args);
  assert.equal(offset,3);
  assert.equal(days.length,29);
  assert.equal(cash,-61);
  assert.deepEqual(days.slice(0,4).map(x=>x.status),['archive','excluded','active','empty']);
  assert.deepEqual(days.slice(-5).map(x=>x.status),['active','excluded','excluded','future','future']);
  assert.equal(days[2].count,2);
  assert.equal(days[2].cash,0);
  assert.equal(days[3].cash,null);
  assert.throws(()=>daily([{ts:'2024-02-26',cash:1}],...args));
  assert.throws(()=>daily([{ts:'2024-01-03',cash:1}],...args));
});
test('Monday and Sunday align correctly on an empty calendar',()=>{
  for(const [month,offset] of [['2026-06-01',0],['2026-11-01',6]]){
    const view=daily([],month,month,month,month,month);
    assert.deepEqual([view.offset,view.days.length,view.cash],[offset,30,null]);
    assert.equal(view.days[0].status,'empty');
  }
});
const {closedReport}=require('../src/analytics/history-tools.js');
test('Last exit selects one full result, with prior bookings and subsequent exits reconciled',()=>{
  const path=(pid,ts)=>ts.map(([time,cash],i)=>({pid,time,cash,entry:i?1:0}));
  const a=path('a',[[4,-7],[6,2],[10,10],[19,20]]);
  const b=path('b',[[10,-3],[15,11],[20,5]]);
  const c=path('c',[[12,-1]]);
  const d=path('d',[[12,-1],[13,1]]);
  const e=path('e',[[1,-7],[10,6]]);
  const paths=new Map([a,b,c,d,e].map(rows=>[rows[0].pid,rows]));
  const list=[...paths.values()].flat().filter(r=>r.time>=10&&r.time<20);
  const report=closedReport(list,paths,new Map([['c',{}]]),10,20);
  assert.deepEqual(report.closed.map(r=>r.cash),[25,0,-1]);
  assert.deepEqual(report.earlier.map(r=>r.pid),['a','e']);
  assert.deepEqual(report.pending.map(r=>r.pid),['b','c']);
  assert.deepEqual([report.wins,report.flat,report.prior,report.outside],[1,1,-12,7]);
  assert.deepEqual([report.net,report.postings,report.difference],[24,43,-19]);
  assert.throws(()=>closedReport(list.slice(1),paths,new Map([['c',{}]]),10,20));
});
test('No final exits leaves the closed result unavailable while retaining booked costs',()=>{
  const rows=[{pid:'p',time:4,cash:-1,entry:0}];
  const r=closedReport(rows,new Map([['p',rows]]),new Map([['p',{}]]),1,10);
  assert.deepEqual([r.net,r.difference,r.postings,r.outside],[null,null,-1,-1]);
});
const {lifecycle}=require('../src/analytics/history-tools.js');
test('Cross-month exit keeps the opening fee outside the new month and tracks every lot',()=>{
  const entry={pid:'p',time:99,entry:0,lots:'1.01',cash:-6,gross:0};
  const partial={...entry,time:100,entry:1,lots:'0.91',cash:24,gross:25};
  const final={...partial,time:104,lots:'0.10',cash:-3,gross:-2};
  const closed=lifecycle([entry,partial,final],null,100,104);
  assert.deepEqual(closed.steps.map(s=>[s.remaining,s.partial,s.inPeriod]),[
    [1.01,false,false],[0.1,true,true],[0,false,false]
  ]);
  assert.deepEqual([closed.initial,closed.closed,closed.remaining,closed.spanMs],[1.01,1.01,0,5]);
  assert.deepEqual([closed.gross,closed.costs,closed.booked,closed.periodCash,closed.floating],[23,-8,15,24,null]);
  const open=lifecycle([entry,partial],{pid:'p',lots:'0.10',cash:30},104,110);
  assert.deepEqual([open.closed,open.remaining,open.spanMs,open.periodCash,open.booked,open.floating],[0.91,0.1,null,null,18,30]);
});
test('Inventory must reconcile and an observed zero stays distinct from missing data',()=>{
  const row={pid:'x',time:5,entry:0,lots:'1.8900000000000001',cash:0,gross:0};
  const p={pid:'x',lots:'1.89',cash:0};
  const live=lifecycle([row],p,5,6);
  assert.equal(live.periodCash,0);
  assert.equal(live.floating,0);
  assert.throws(()=>lifecycle([row],null,5,6));
  assert.throws(()=>lifecycle([row],{...p,lots:'1.88'},5,6));
  assert.throws(()=>lifecycle([row,{...row,entry:1,lots:'2'}],null,5,6));
});
const {monthly}=require('../src/analytics/history-tools.js');
test('Calendar separates missing, inactive and break-even months across year boundary',()=>{
  const postings=[
    {ts:'2025-12-31 23:59:59.999',gross:100,cash:95},
    {ts:'2026-01-01 00:00:00',gross:30,cash:25},
    {ts:'2026-01-02 01:00:00',gross:-20,cash:-25},
    {ts:'2026-03-03 12:00:00',gross:-4,cash:-6}
  ];
  const result=monthly(postings,'2025-11-01','2026-03-31','2025-12-12','2026-03-31');
  assert.deepEqual(result.map(b=>[b.count,b.available,b.partial,b.cash,b.costs]),[
    [1,true,true,-6,-2],[0,true,false,null,null],[2,true,false,0,-10],
    [1,true,true,95,-5],[0,false,false,null,null]
  ]);
  assert.equal(result.reduce((s,b)=>s+(b.cash??0),0),89);
});
test('Custom interval clips first and last month without extending a leap February',()=>{
  const range=['2024-01-31','2024-03-02','2023-12-01','2024-04-04'];
  const b=monthly([], ...range);
  assert.deepEqual(b.map(x=>[x.from,x.through,x.partial]),[
    ['2024-03-01','2024-03-02',true],['2024-02-01','2024-02-29',false],['2024-01-31','2024-01-31',true]
  ]);
  assert.throws(()=>monthly([{ts:'2024-03-03'}],...range));
});
