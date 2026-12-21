const assert=require('node:assert/strict');
const test=require('node:test');
const {period,select,key}=require('../src/analytics/history-tools.js');
const {dayView,restoreDayView}=require('../src/analytics/history-tools.js');
test('Open inventory separates BUY and SELL, owners and symbols without adding swap twice',()=>{
  const {inventoryGroups}=require('../src/analytics/history-tools.js');
  const p={pid:'1',side:0,sym:'A',ea:'8',lots:'0.1',profit:5,swap:-7,cash:-2};
  const items=[p,{...p,pid:'2',lots:'0.2'},{...p,pid:'3',side:1,cash:0,swap:-5},
    {...p,pid:'4',sym:'B'},{...p,pid:'5',ea:'manual'}];
  const groups=inventoryGroups(items);
  assert.equal(groups.length,4);
  assert.deepEqual(groups[0],{ea:'8',sym:'A',side:0,items:items.slice(0,2),profit:10,swap:-14,cash:-4,lots:0.3});
  assert.equal(groups.at(-1).side,1);
  assert.equal(groups.reduce((s,g)=>s+g.cash,0),-8);
  assert.throws(()=>inventoryGroups([...items,p]));
  assert.throws(()=>inventoryGroups([{...p,cash:0}]));
});
test('Account sample deltas include the end, exclude the start and preserve zero bookings',()=>{
  const points=[{at:'10',balance:500,equity:600,flow:0,gap:true},
    {at:'11',balance:490,equity:440,flow:0,gap:false},{at:'12',balance:490,equity:460,flow:0,gap:true}];
  const d={ts:'11',id:'a',cash:-10,gross:0,commission:-10,swap:0,fee:0};
  const rows=[{...d,ts:'10',id:'before'},d,{...d,id:'b',commission:0,cash:0},{...d,ts:'13',id:'later'}];
  const change=require('../src/analytics/history-tools.js').accountChange;
  const x=change(points,0,1,rows);
  assert.deepEqual(x.postings.map(p=>p.id),['a','b']);
  assert.deepEqual([x.balance,x.difference,x.equity,x.residual,x.matched,x.gap],[-10,-150,-160,0,true,false]);
  const y=change(points,1,2,rows);
  assert.deepEqual([y.postings.length,y.breakdown.net,y.equity,y.gap],[0,0,20,true]);
  assert.equal(change(points,0,2,rows).gap,true);
  assert.equal(change(points,0,1,[]).residual,-10);
  assert.equal(change(points,0,1,[d,d]).residual,null);
  assert.equal(change(points,0,1,[{...d,gross:1}]).matched,false);
  assert.equal(change(points,0,1,[{...d,swap:null}]).breakdown.status,'missing');
  assert.equal(change(points,1,1,rows),null);
  assert.equal(change([points[0],{...points[1],flow:10}],0,1,rows),null);
});

const source={ids:['101'],symbols:['LAB'],groups:[{id:'g1'}],directoryKey:'demo',first:'2024-01-01',last:'2024-01-03'};
const overview={scope:'ea',ea:'101',sym:'LAB',selected:[],mode:'fees',rank:'worst',compareMetric:'value',
  compareBy:'magic',period:'day',back:0,start:'2024-01-02',end:'2024-01-02',page:'home',postings:['PRIVATE']};

test('Overview follows source date for today and yesterday while custom dates remain fixed',()=>{
  const saved=dayView(overview,true,true,'demo');
  assert.doesNotMatch(JSON.stringify(saved),/PRIVATE|2024|page/);
  const restore=fields=>restoreDayView({...saved,...fields},source).state;
  assert.equal(restore({}).start,'2024-01-03');
  assert.equal(restore({back:1}).end,'2024-01-02');
  assert.equal(restore({period:'all'}).start,'2024-01-01');
  const custom=dayView({...overview,period:'custom'},true,false,'demo');
  assert.equal(restore(custom).start,'2024-01-02');
  assert.throws(()=>restore({...custom,end:'2024-01-04'}));
  assert.throws(()=>restore({...custom,start:'2024-02-31'}));
});

test('Overview refuses stale magic, symbol, group, scope and invalid ordering',()=>{
  const saved=dayView({...overview,selected:['g1']},false,true,'demo');
  const restore=fields=>restoreDayView({...saved,...fields},source).state;
  assert.deepEqual(restore({}).selected,['g1']);
  for(const fields of [{ea:'102'},{sym:'removed'},{directoryKey:'other'},{selected:['g2']},
    {scope:'manual'},{rank:'invalid'},{back:-1},{period:'other'},{mode:'<script>'}]){
    assert.throws(()=>restore(fields));
  }
  assert.equal(restore({page:'orders'}).page,undefined);
});

test('Posted breakdown counts signed entry and exit costs once and excludes price estimates',()=>{
  const {postedBreakdown}=require('../src/analytics/history-tools.js');
  const entry={id:'a',gross:0,commission:-100,swap:0,fee:-5,cash:-105,spread:30};
  const exit={id:'b',gross:400,commission:-50,swap:25,fee:0,cash:375,slippage:200};
  assert.deepEqual(postedBreakdown([entry,exit],270),
    {gross:400,commission:-150,swap:25,fee:-5,net:270,status:'matched',issues:[]});
  assert.equal(postedBreakdown([exit,entry],270).net,270);
  assert.equal(postedBreakdown([],0).net,0);
  assert.equal(postedBreakdown([entry,entry],-210).net,null);
  assert.equal(postedBreakdown([entry],0).status,'conflict');
});

test('Missing charge leaves observed fields intact and compensating errors still conflict',()=>{
  const {postedBreakdown}=require('../src/analytics/history-tools.js');
  const entry={id:'a',gross:0,commission:null,swap:0,fee:0,cash:-100};
  const incomplete=postedBreakdown([entry],-100);
  assert.equal(incomplete.status,'missing');
  assert.equal(incomplete.commission,null);
  assert.equal(incomplete.gross,0);
  assert.equal(incomplete.net,null);
  assert.deepEqual(incomplete.issues[0].missing,['commission']);
  const conflict=postedBreakdown([{...entry,commission:-99},{...entry,id:'b',commission:-101}],-200);
  assert.equal(conflict.status,'conflict');
  assert.equal(conflict.net,null);
  assert.deepEqual(conflict.issues.map(r=>r.id),['a','b']);
});

test('Signed cost comparisons reconcile overlapping groups independently of floating marks',()=>{
  const {contributions,costSelection,compareContributions}=require('../src/analytics/history-tools.js');
  const entry={id:'1',pid:'p',ea:'101',sym:'T',cash:-105,gross:0,commission:-100,swap:0,fee:-5};
  const exit={...entry,id:'2',cash:375,gross:400,commission:-50,swap:25,fee:0};
  const credit={...entry,id:'3',pid:'q',ea:'102',cash:35,commission:35,fee:0};
  const carry={pid:'c',ea:'103',sym:'T',cash:-500};
  const selection=contributions([entry,exit,credit],null,[carry]);
  const view=costSelection(selection);
  assert.equal(selection.costs,undefined);
  assert.deepEqual([view.costs,view.booked,view.value],[-95,305,null]);
  const groups=[{id:'a',members:[key(entry),key(credit)]},{id:'b',members:[key(entry)]}];
  const dates=new Map([['p','2024-01-01'],['q','2024-01-02'],['c','2024-01-01']]);
  const compare=by=>compareContributions(view.items,groups,[],dates,by,'costs','worst');
  const grouped=compare('group');
  assert.deepEqual(grouped.rows.map(x=>x.amount),[-130,-95,0]);
  assert.deepEqual([grouped.barTotal,grouped.extra,grouped.barTotal-grouped.extra],[-225,-130,-95]);
  assert.deepEqual(compare('magic').rows.map(x=>x.amount),[-130,0,35]);
  assert.equal(restoreDayView({...dayView(overview,true,true,'demo'),compareMetric:'costs'},source).state.compareMetric,'costs');
});
test('Costs preserve unavailable data and reject repeated deal IDs across positions',()=>{
  const {contributions,costSelection}=require('../src/analytics/history-tools.js');
  const entry={id:'a',pid:'1',ea:'101',sym:'T',cash:-100,gross:0,commission:-100,swap:0,fee:0};
  const calc=rows=>costSelection(contributions(rows,[],[]));
  for(const bad of [{swap:null},{commission:-99},{cash:-101}]){
    const result=calc([{...entry,...bad},{...entry,id:'b',pid:'2'}]);
    assert.equal(result.costs,null);
    assert.deepEqual(result.items.map(p=>p.costs).sort((a,b)=>Number(a)-Number(b)),[-100,null]);
  }
  const duplicate=calc([entry,{...entry,pid:'2'},{...entry,id:'b',pid:'3'},{...entry,id:'b',pid:'4'}]);
  assert.equal(duplicate.costs,null);
  assert.deepEqual(duplicate.items.map(p=>p.costs),[null,null,null,null]);
});

test('Symbol bars split entry owners without duplicating overlapping groups or losing inventory',()=>{
  const {contributions,costSelection,compareContributions}=require('../src/analytics/history-tools.js');
  const d={id:'1',pid:'p',ea:'101',sym:'LAB',cash:190,gross:200,commission:-10,swap:0,fee:0};
  const e={...d,id:'2',pid:'q',ea:'202',cash:-60,gross:-50};
  const manual={...d,id:'3',pid:'r',ea:'manual',sym:'X',cash:10,gross:20};
  const carry={pid:'s',ea:'101',sym:'Y',cash:40};
  const view=costSelection(contributions([d,e,manual],[],[carry]));
  const groups=['a','b'].map(id=>({id,members:[key(d)]}));
  for(const metric of ['booked','value','costs']){
    const report=compareContributions(view.items,groups,[],new Map([['p','2024-01-01']]),'symbol',metric,'best');
    assert.equal(report.overlap,0);
    assert.equal(report.barTotal,view[metric]);
    assert.equal(report.rows.length,3);
    for(const row of report.rows){
      const owners=compareContributions(row.items,[],[],new Map(),'magic',metric,'best');
      assert.equal(owners.barTotal,row.amount);
      if(row.id==='LAB')assert.deepEqual(owners.rows.map(x=>x.id),['101','202']);
    }
  }
  assert.equal(restoreDayView({...dayView(overview,true,true,'demo'),compareBy:'symbol'},source).state.compareBy,'symbol');
});

test('Account header follows the end date, never falls forward to the latest file',()=>{
  const {accountPeriod}=require('../src/analytics/history-tools.js');
  const last='2024-01-02',prior='2024-01-01',account={booked:1500,change:-750};
  const file={balance:33800,equity:33650,accountSnapshots:{[prior]:{balance:32300,equity:32900}}};
  const view=date=>accountPeriod(file,last,date,date,account,[]);
  assert.equal(view(last).status,'matched');
  assert.deepEqual([view(prior).balance.after,view(prior).equity.after,view(prior).status],[32300,32900,'missing']);
  file.accountSnapshots[prior].balance--;
  assert.equal(view(last).status,'mismatch');
  delete file.accountSnapshots[prior];
  assert.equal(view(prior).balance.after,null);
  assert.equal(view(prior).equity.after,null);
});

test('A measured zero and a partially missing account snapshot remain distinct',()=>{
  const {accountPeriod}=require('../src/analytics/history-tools.js');
  const file={balance:0,equity:0,accountSnapshots:{'2024-02-29':{balance:0}}};
  const check=accountPeriod(file,'2024-03-01','2024-03-01','2024-03-01',{booked:0,change:0},[]);
  assert.equal(check.balance.before,0);
  assert.equal(check.equity.before,null);
  assert.equal(check.status,'missing');
});

test('Overlapping groups reproduce the overview control, regardless of order',()=>{
  const {contributions,compareContributions,matcher}=require('../src/analytics/history-tools.js');
  const [shared,one,two,carry,outside]=[2000,-800,300,0,500].map((cash,i)=>
    ({pid:String(i+1),ea:String(i+1),sym:'LAB',cash}));
  const opened=new Map(['1','2','3','4','5'].map(pid=>[pid,'2026-06-02']));
  const groups=[{id:'g1',members:[shared,one,carry].map(key)},{id:'g2',members:[shared,two,carry].map(key)}];
  for(const order of [['g1','g2'],['g2','g1']]){
    const lookup=matcher(groups,order,opened);
    const chosen=contributions([shared,one,two,outside],[{...carry,cash:-10000}],[{...carry,cash:-3000}],
      row=>lookup(row).length>0);
    assert.equal(chosen.value,8500);
    const report=compareContributions(chosen.items,groups,order,opened,'group','value','best');
    assert.equal(report.overlap,2);
    assert.equal(report.barTotal,17500);
    assert.equal(report.extra,9000);
    assert.equal(report.barTotal-report.extra,chosen.value);
    assert.deepEqual(report.shared.map(r=>r.extra),[7000,2000]);
    assert.deepEqual(report.rows.map(g=>[g.id,g.amount]),[['g2',9300],['g1',8200]]);
    const booked=compareContributions(chosen.items,groups,order,opened,'group','booked','worst');
    assert.deepEqual(booked.rows.map(g=>g.amount),[1200,2300]);
    assert.equal(booked.barTotal-booked.extra,chosen.booked);
    assert.equal(booked.shared.find(r=>r.item===chosen.items[0]).extra,0);
  }
});

test('Triple membership repeats a loss twice and never turns missing contributions into zero',()=>{
  const {compareContributions}=require('../src/analytics/history-tools.js');
  const item={pid:'p',ea:'101',sym:'LAB',value:-250,booked:100};
  const groups=['a','b','c'].map(id=>({id,name:id,members:[key(item)]}));
  const compare=(v,chosen=[],by='group')=>compareContributions([{...item,value:v}],groups,chosen,
    new Map([['p','2024-01-02']]),by,'value','best');
  const r=compare(-250);
  assert.equal(r.overlap,1);
  assert.equal(r.barTotal,-750);
  assert.equal(r.extra,-500);
  assert.equal(r.barTotal-r.extra,-250);
  assert.deepEqual(r.shared[0].groups.map(g=>g.id),['a','b','c']);
  assert.equal(compare(-250,['a','b']).extra,-250);
  assert.equal(compare(-250,['a']).overlap,0);
  assert.equal(compare(-250,[],'magic').overlap,0);
  assert.equal(compare(null).extra,null);
  assert.equal(compare(null).barTotal,null);
  assert.equal(compare(0).extra,0);
});

test('Comparison respects entry dates, unknown values and manual positions',()=>{
  const {compareContributions}=require('../src/analytics/history-tools.js');
  const items=[{pid:'1',ea:'101',sym:'LAB',value:100},{pid:'2',ea:'101',sym:'LAB',value:null},
    {pid:'3',ea:'manual',sym:'LAB',value:-50}];
  const opened=new Map([['1','2024-01-01'],['2','2024-01-02'],['3','2024-01-01']]);
  const groups=[{id:'g1',members:[key(items[0])],until:'2024-01-02'}];
  const by=dimension=>compareContributions(items,groups,[],opened,dimension,'value','best').rows;
  assert.deepEqual(by('group').map(g=>[g.id,g.amount]),[['g1',100],['ungrouped',null]]);
  assert.deepEqual(by('magic').map(g=>[g.id,g.amount]),[['manual',-50],['101',null]]);
});

test('Trading contribution matches the daily control and excludes funding',()=>{
  const {contributions,periodValue}=require('../src/analytics/history-tools.js');
  const postings=[{pid:'1',cash:1500},{pid:'2',cash:500}],start=[{pid:'3',cash:-10000}],end=[{pid:'3',cash:-3000}];
  const account=periodValue(postings,start,end);
  const chosen=contributions(postings,start,end,p=>p.pid!=='2');
  assert.equal(account.value,9000);
  assert.equal(chosen.value,8500);
  assert.deepEqual(chosen.items.map(p=>[p.pid,p.booked,p.value]),[['3',0,7000],['1',1500,1500]]);
  assert.equal(chosen.items.reduce((s,p)=>s+p.value,0),chosen.value);
});

test('Partial close, residual swap and prior floating amounts enter exactly once',()=>{
  const {contributions}=require('../src/analytics/history-tools.js');
  const postings=[{pid:'302',cash:-100},{pid:'302',cash:400},{pid:'103',cash:1200}];
  const report=contributions(postings,[{pid:'103',cash:600}],[{pid:'302',cash:-650}]);
  assert.deepEqual(report.items.map(p=>[p.pid,p.postings.length,p.value]),[['103',1,600],['302',2,-350]]);
  assert.equal(report.value,250);
  assert.equal(contributions([],[],[]).value,0);
});

test('Missing boundaries preserve known bookings, conflicting or duplicate inventory fails',()=>{
  const {contributions}=require('../src/analytics/history-tools.js');
  const p={pid:'1',sym:'LAB',cash:200};
  for(const [a,b] of [[null,[]],[[],null]]){
    const result=contributions([p],a,b);
    assert.equal(result.value,null);
    assert.equal(result.items[0].value,null);
    assert.equal(result.items[0].booked,200);
  }
  assert.throws(()=>contributions([],[],[p,p]),/Duplicate/);
  assert.throws(()=>contributions([p],[{...p,sym:'OTHER'}],[]),/Conflicting/);
});

test('Open loss is signed, before offsets, with independent quote quality',()=>{
  const {openRisk}=require('../src/analytics/history-tools.js');
  const rows=[{pid:'1',cash:500},{pid:'2',cash:-230},{pid:'3',cash:-510},{pid:'4',cash:0}];
  const report=openRisk(rows,{
    1:{ageMs:2000,reconciliation:{state:'difference'}},
    2:{ageMs:0,reconciliation:{state:'match'}},
    3:{ageMs:100,reconciliation:{state:'missing_rate'}}
  });
  assert.deepEqual([report.loss,report.losers,report.oldest],[-740,2,2000]);
  assert.deepEqual([report.matched,report.mismatched,report.unverified],[1,1,2]);
  assert.deepEqual(report.items.map(r=>r.p.pid),['3','2','4','1']);
  assert.equal(rows[0].pid,'1');
  assert.equal(openRisk([rows[1]],{2:{ageMs:0}}).oldest,0);
});

test('Prior amounts never attest a price or turn a missing valuation into a match',()=>{
  const {openRisk}=require('../src/analytics/history-tools.js');
  const rows=['1','2','3','4','5'].map(pid=>({pid,cash:600}));
  const mark=difference=>({moneyPath:{preliminary:true,difference}});
  const reports={1:mark(0),2:mark(300),3:mark(null),4:{...mark(0),reconciliation:{state:'difference'}},
    5:{moneyPath:{preliminary:true,reason:'missing_rate',difference:0}}};
  const r=openRisk(rows,reports);
  assert.deepEqual(r.items.map(x=>x.status),['amount_match','amount_difference','unverified','difference','unverified']);
  assert.deepEqual([r.loss,r.losers,r.matched,r.mismatched,r.unverified],[0,0,1,2,2]);
  assert.equal(openRisk(rows.slice(1,2),reports).matched,0);
  assert.equal(openRisk(rows).items[0].status,'historical');
});

test('Historical or empty inventory never substitutes a current quote',()=>{
  const {openRisk}=require('../src/analytics/history-tools.js');
  assert.equal(openRisk(null),null);
  assert.equal(openRisk([]).loss,0);
  const prior=openRisk([{pid:'1',cash:600}]);
  assert.equal(prior.oldest,null);
  assert.equal(prior.loss,0);
  assert.equal(prior.unverified,1);
  assert.throws(()=>openRisk([{pid:'1',cash:null}]),/snapshot/);
});

test('Period reconciliation separates signed funding, bookings and revaluation',()=>{
  const {reconcilePeriod}=require('../src/analytics/history-tools.js');
  const opening={balance:10000,equity:9500},closing={balance:17800,equity:17600};
  const account={booked:300,change:300};
  const check=reconcilePeriod(opening,closing,account,[10000,-2500]);
  assert.equal(check.external,7500);
  assert.deepEqual(check.balance,{before:10000,after:17800,observed:7800,expected:7800,residual:0});
  assert.deepEqual(check.equity,{before:9500,after:17600,observed:8100,expected:8100,residual:0});
  assert.equal(account.booked,300);
  const drift=reconcilePeriod(opening,{balance:17801,equity:17599},account,[7500]);
  assert.equal(drift.balance.residual,1);
  assert.equal(drift.equity.residual,-1);
});

test('Missing boundaries cannot report a successful reconciliation',()=>{
  const {reconcilePeriod}=require('../src/analytics/history-tools.js');
  const end={balance:0,equity:0},account={booked:0,change:null};
  for(const [a,b] of [[null,end],[end,null]]){
    const check=reconcilePeriod(a,b,account,[]);
    assert.equal(check.balance.residual,null);
    assert.equal(check.equity.residual,null);
    assert.equal(check.balance.expected,0);
  }
  const check=reconcilePeriod(end,end,account,[]);
  assert.equal(check.balance.residual,0);
  assert.equal(check.equity.observed,0);
  assert.equal(check.equity.expected,null);
  assert.equal(check.equity.residual,null);
});

test('Floating period separates bookings, inventory, and unobserved boundaries',()=>{
  const {floatingPeriod}=require('../src/analytics/history-tools.js');
  const held=[{cash:-10000}],current=[{cash:-3000}],bookings=[{cash:300}];
  assert.deepEqual(floatingPeriod(bookings,held,current),{booked:300,before:-10000,after:-3000,change:7000});
  assert.deepEqual(floatingPeriod(bookings,null,current),{booked:300,before:null,after:-3000,change:null});
  assert.equal(floatingPeriod(bookings,held,null).change,null);
  assert.equal(floatingPeriod([],held,[]).change,10000);
  assert.equal(floatingPeriod([],[],current).change,-3000);
});

test('Selection includes carried positions even with no postings and overlapping groups',()=>{
  const {floatingPeriod,matcher}=require('../src/analytics/history-tools.js');
  const carry={pid:'103',ea:'101',sym:'LAB-BUY',cash:600};
  const now={pid:'301',ea:'101',sym:'OPEN-SELL',cash:-3000};
  const groups=['a','b'].map(id=>({id,members:[key(carry)]}));
  const match=matcher(groups,['a','b'],new Map([['103','2024-01-01'],['301','2024-01-02']]));
  assert.deepEqual(floatingPeriod([], [carry], [now],row=>match(row).length>0),
    {booked:0,before:600,after:0,change:-600});
});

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
const {positionAt}=require('../src/analytics/history-tools.js');
const cutoffEntry={pid:'p',time:97,id:'a',lots:'1',entry:0,gross:0,commission:-25,swap:0,fee:0,cash:-25};
const cutoffPartial={...cutoffEntry,time:99,id:'b',lots:'0.4',entry:1,gross:400,commission:0,cash:400};
const cutoffFinal={...cutoffPartial,time:100,id:'c',lots:'0.6',gross:1200,cash:1200};
const cutoffRows=[cutoffEntry,cutoffPartial,cutoffFinal];
const cutoffInventory={pid:'p',lots:'0.6',cash:600};
test('Position cutoff excludes the next midnight and separates bookings since entry from the period',()=>{
  const live=positionAt(cutoffRows,cutoffInventory,98,100,'b');
  assert.deepEqual(live.steps.map(s=>s.row.id),['a','b']);
  assert.deepEqual([live.booked,live.periodCash,live.remaining,live.floating,live.total],[375,400,0.6,600,975]);
  assert.deepEqual(positionAt(cutoffRows.slice(0,2),cutoffInventory,98,100,'b'),live);
  const closed=positionAt(cutoffRows,null,100,101,'c');
  assert.deepEqual([closed.booked,closed.periodCash,closed.remaining,closed.total],[1575,1200,0,1575]);
});
test('A missing mark preserves costs and volume, distinct from an observed zero',()=>{
  const at=cash=>positionAt(cutoffRows,{...cutoffInventory,cash},97,100,'a');
  assert.equal(at(0).total,375);
  assert.equal(at(null).total,null);
  assert.equal(at(null).booked,375);
  assert.equal(at(null).remaining,0.6);
});
test('Reject a missing booking, contradictory inventory or incomplete posting components',()=>{
  assert.throws(()=>positionAt(cutoffRows,cutoffInventory,97,100,'c'));
  assert.throws(()=>positionAt(cutoffRows,cutoffInventory,98,100,'a'));
  assert.throws(()=>positionAt(cutoffRows,null,97,100,'b'));
  assert.throws(()=>positionAt(cutoffRows,{...cutoffInventory,lots:'1'},97,100,'b'));
  assert.throws(()=>positionAt([{...cutoffEntry,fee:null},cutoffPartial],cutoffInventory,97,100,'b'));
});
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
