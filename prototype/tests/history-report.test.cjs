const test=require('node:test');
const assert=require('node:assert/strict');
const Tools=require('../src/analytics/history-tools.js');
const Report=require('../src/analytics/history-report.js');

function sample(){
  const p={pid:'PRIVATE_POSITION',ea:'PRIVATE_MAGIC',sym:'<script>PRIVATE_SYMBOL</script>'};
  const d={...p,id:'PRIVATE_TICKET',cash:300,ts:'2024-01-02 11:59:53.000',note:'PRIVATE_TEXT'};
  const selection=Tools.contributions([d,{...d,pid:'OTHER',id:'OUTSIDE',cash:123456}],[],[{...p,cash:-650}],
    x=>x.pid===p.pid);
  return {selection,start:'2024-01-02',end:'2024-01-02',cutoff:'2024-01-02 12:00:00.000',
    scope:'ea',magic:true,symbol:true,groups:1,quotes:{n:1,total:1},timing:{n:1,total:1,registrations:1}};
}

function aggregateSample(n,cash){
  const d=sample(),item=d.selection.items[0].postings[0];
  d.selection=Tools.contributions(Array.from({length:n},(_,i)=>({...item,id:'PRIVATE_'+i,cash:i?0:cash})),[],[]);
  return d;
}

test('Summary counts distinct bookings, refuses small or known overlapping selections without output',()=>{
  const preview=(n,prior=[])=>Report.aggregate(aggregateSample(n,100),true,new Set(prior));
  assert.deepEqual(preview(4),{blocked:'small'});
  assert.deepEqual(preview(5,['PRIVATE_POSITION']),{blocked:'overlap'});
  assert.match(preview(5,['OTHER']).html,/5–9/);
  assert.match(preview(10).body,/10–14/);
  const invalid=aggregateSample(5,100);
  invalid.selection.items[0].postings[1].id='PRIVATE_0';
  assert.throws(()=>Report.aggregate(invalid,true,new Set()));
});

test('Summary floors signed cents into half-open 500 USD bands',()=>{
  for(const [cash,low] of [[-50001,-1000],[-50000,-500],[-1,-500],[0,0],[49999,0],[50000,500]]){
    const result=Report.aggregate(aggregateSample(5,cash),true,new Set());
    assert.ok(result.body.includes(`[${low}, ${low+500}) USD`));
  }
});

test('Summary bytes depend only on language and the two public bands',()=>{
  const a=aggregateSample(5,12345),b=aggregateSample(9,49999);
  b.quoteStatus=new Map([['PRIVATE_POSITION','match']]);
  b.swapIssues=new Map([['PRIVATE_POSITION','swap_without_rollover']]);
  b.selection.items[0].postings[0].ts='2024-01-02 09:00:00.010';
  b.groups=3;
  b.quotes=null;
  const html=Report.aggregate(a,false,new Set()).html;
  assert.equal(Report.aggregate(b,false,new Set()).html,html);
  assert.doesNotMatch(html,/PRIVATE|2024|11:59|123[.,]45|12345|<details|<script|https?:|localStorage/i);
});

test('Swap timeline warning is separate from tick match and limited to selected aliases',()=>{
  const input=sample();
  input.quoteStatus=new Map([['PRIVATE_POSITION','match'],['OTHER','match']]);
  input.swapIssues=new Map([['OTHER','swap_without_rollover']]);
  const clean=Report.render(input,true).html;
  assert.doesNotMatch(clean,/Check swap/);
  input.swapIssues.set('PRIVATE_POSITION','PRIVATE<script>');
  assert.equal(Report.render(input,true).html,clean);
  for(const [reason,label] of [['swap_without_rollover','Swap recorded before'],
    ['swap_schedule_missing','Missing daily breakdown'],['swap_schedule_conflict','Accrual amounts do not reconcile']]){
    input.swapIssues.set('PRIVATE_POSITION',reason);
    const {html}=Report.render(input,true);
    assert.match(html,/Check swap · P1\.[\s\S]*Tick comparison[\s\S]*Matched/);
    assert.ok(html.includes(label));
    assert.doesNotMatch(html,/P2|OTHER|PRIVATE|swap_schedule|swap_without/);
  }
});

test('Detailed snapshot allows only selected sums, scoped aliases and dates',()=>{
  const input=sample();
  const result=Report.render(input,true);
  assert.match(result.html,/P1 · EA 1 · S1/);
  assert.match(result.html,/−3\.50/);
  assert.doesNotMatch(result.html,/PRIVATE|OTHER|OUTSIDE|1,234|<script|https?:|localStorage/i);
  input.selection.items[0].postings[0].note='CHANGED';
  assert.equal(Report.render(input,true).html,result.html);
  assert.doesNotMatch(JSON.stringify(Report.project(input)),/PRIVATE|CHANGED/);
});

test('Detailed preview distinguishes amount-only checks and never exports arbitrary status text',()=>{
  for(const [status,label] of [['amount_match','Floating amount matched'],
    ['amount_difference','Floating amount mismatch'],['PRIVATE_STATUS','Unverified']]){
    const input={...sample(),quoteStatus:new Map([['PRIVATE_POSITION',status]])};
    const {html}=Report.render(input,true);
    assert.ok(html.includes(label));
    assert.doesNotMatch(html,/PRIVATE|>Matched</);
  }
});

test('Reject empty, duplicate, inconsistent or out-of-period inputs',()=>{
  for(const mutate of [
    d=>d.selection.items.splice(0),
    d=>d.selection.items.push(d.selection.items[0]),
    d=>d.selection.items[0].postings[0].ts='2024-01-02 12:00:00.001',
    d=>d.selection.items[0].postings[0].cash++,
    d=>d.selection.value++,
    d=>d.start='<script>',
    d=>d.quotes.n=2,
    d=>d.timing.n='external'
  ]){
    const d=sample();
    mutate(d);
    assert.throws(()=>Report.render(d,false));
  }
});

test('Unknown opening stays unknown and a carry with no bookings survives',()=>{
  const d=sample(),p={pid:'1',ea:'manual',sym:'A',cash:-100};
  d.selection=Tools.contributions([],null,[p]);
  d.scope='manual';
  d.quotes=null;
  const result=Report.render(d,false);
  assert.match(result.body,/Вручную · S1/);
  assert.match(result.body,/N\/A/);
  assert.match(result.body,/Проводки · 0/);
  assert.equal(Report.project(d).total.value,null);
});
