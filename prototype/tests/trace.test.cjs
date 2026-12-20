const {test} = require('node:test');
const assert = require('node:assert/strict');
const {model,select,detail,navigate} = require('../src/analytics/trace.js');
const start = Date.parse('2026-06-03T00:00:00+03:00');
const end = start+86400000;
const filter = {account:'Lab A',start,end,groups:['gold','scalp']};
const groups = [['gold','scalp'],['gold'],['scalp'],['trend'],['gold','scalp']];
const deals = [2000,-800,300,500,1200].map((cash,i)=>({
  account:'Lab A',id:'D'+(i+1),ea:'EA'+i,magic:101+i,symbol:'XAUUSD',position:'P'+i,
  order:'O'+i,groups:groups[i],time:i===4?end:start+(9+i)*3600000,cash
}));
const order = {id:'O0',account:'Lab A',registered:deals[0].time-5};
const observations = ['A','B'].map(source=>({account:'Lab A',deal:'D1',source,id:'e1',session:'s1'}));
const input = {revision:'demo-v1',deals:[...deals,deals[0],{...deals[0],account:'Lab B',cash:7000}],
               orders:[order],observations:[...observations,observations[0]]};
const m = model(input);
const view = select(m,filter);

test('TEST-DASH-001 • intersecting filters never add the same deal twice',()=>{
  assert.equal(view.accountCash,2000);
  assert.deepEqual(view.groups.map(g=>g.cash),[1200,2300]);
  assert.deepEqual(view.overlap,['D1']);
  assert.equal(view.cash,1500);
  assert.deepEqual(view.rows.map(x=>x.id),['D1','D2','D3']);
  assert.deepEqual(select(m,{...filter,groups:['scalp','gold','scalp']}),view);
  assert.equal(select(m,{...filter,account:'Lab B'}).cash,7000);
  assert.equal(select(m,{...filter,start:end,end:end+1}).cash,1200);
});
test('drill down and back restore the whole navigation context',()=>{
  const base = {stack:[],page:3,sort:'cash',scroll:202,focus:'gold'};
  let state = base;
  const item = detail(m,view,'D1');
  assert.equal(item.elapsed,5);
  assert.equal(item.response,null);
  assert.equal(item.observations.length,2);
  assert.notEqual(item.observations[0].key,item.observations[1].key);
  for (const a of [{kind:'list',group:'gold'},{kind:'position',id:'D1'},{kind:'order'},
                   {kind:'fill'},{kind:'source',source:item.observations[1].key}]) {
    state = navigate(m,view,state,a);
  }
  assert.equal(state.stack.length,5);
  for(let i=0;i<5;i++) state = navigate(m,view,state,{kind:'back'});
  assert.deepEqual(state,base);
  assert.equal(view.cash,1500);
});
test('another observer session is evidence and not a second payment',()=>{
  const n = model({...input,observations:[...observations,{...observations[0],session:'s2'}]});
  const v = select(n,filter);
  assert.equal(detail(n,v,'D1').observations.length,3);
  assert.equal(v.cash,1500);
});
test('missing evidence, empty result and no timestamp substitution',()=>{
  assert.deepEqual(detail(m,view,'D2').missing,['order','observations','interval']);
  assert.equal(detail(m,view,'D2').elapsed,null);
  assert.equal(select(m,{...filter,symbol:'none'}).rows.length,0);
  assert.throws(()=>navigate(m,view,{stack:[{kind:'position',id:'D2'}]},{kind:'order'}),/missing_order/);
});
test('do not cross scope, group, cut or source',()=>{
  assert.throws(()=>detail(m,view,'D4'),/outside_selection/);
  assert.throws(()=>detail({...m,revision:'demo-v2'},view,'D1'),/stale_cut/);
  assert.throws(()=>navigate(m,view,{stack:[{kind:'list',group:'gold'}]},
    {kind:'position',id:'D3'}),/outside_list/);
  assert.throws(()=>navigate(m,view,{stack:[{kind:'fill',id:'D1'}]},
    {kind:'source',source:'e1'}),/unknown_source/);
});
test('duplicates must be identical and timestamps cannot be inverted',()=>{
  assert.throws(()=>model({...input,deals:[...deals,{...deals[0],cash:2}]}),/conflict/);
  assert.throws(()=>model({...input,observations:[{...observations[1],deal:'missing'}]}),/unlinked/);
  const x = model({...input,orders:[{...order,registered:deals[0].time+1}]});
  assert.equal(detail(x,select(x,filter),'D1').elapsed,null);
  assert.throws(()=>select(m,{...filter,start:end}),/invalid_scope/);
});
