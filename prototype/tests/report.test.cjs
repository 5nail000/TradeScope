const {test} = require('node:test');
const assert=require('node:assert/strict');
const Market=require('../src/generator/market.js');
const Report=require('../src/analytics/report.js');
const rows=Market.generate().deals.filter(r=>r.account==='Lab A'&&r.groups.includes('gold')&&r.time>=Market.end-30*Market.day);
const html=choice=>Report.html(choice,'ru',Market.end-30*Market.day,Market.end);
test('detailed export is a new bounded projection with no script or hidden ledger',()=>{
  const report=Report.project(rows,'detail');
  assert.equal(report.public.net,19080);
  const bytes=html(report);
  assert.match(bytes,/190\.80 USD/);
  assert.doesNotMatch(bytes,/Gold Grid|Lab A|Lab B|EURUSD|Magic|script|<!--|https?:|ev[0-9]/);
  assert.equal(report.public.records.length,rows.length);
  assert.ok(report.public.records.every(r=>r.symbol==='XAUUSD'));
});
test('broad summary never exports raw rows or exact selection',()=>{
  const broad=Report.project(rows,'broad');
  assert.doesNotMatch(html(broad),/XAUUSD|2026|190\.80|Gold|<td>/);
  assert.throws(()=>html(Report.project(rows.slice(1),'broad',broad.keys)),/blocked/);
  assert.throws(()=>html(Report.project(rows.slice(0,4),'broad')),/blocked/);
  assert.throws(()=>Report.project(rows.concat(rows),'broad'),/invalid_scope/);
});
test('negative bins floor toward minus infinity and note outside sum',()=>{
  const f=rows.slice(0,5).map(x=>({...x,cash:-1}));
  assert.equal(Report.project(f,'broad').public.low,-50000);
  assert.equal(Report.project(f,'detail').public.net,-5);
});
