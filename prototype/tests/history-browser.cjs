/* Run explicitly against the local, ignored investor snapshot. No external requests. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
async function run(){
 const folder=path.resolve(__dirname,'../../private/tickmill');
 const url=pathToFileURL(path.join(folder,'TradeScope-Tickmill.html')).href;
 const browser=await chromium.launch({channel:'msedge',headless:true});
 const issues=[];
 try{
  const page=await browser.newPage({offline:true,viewport:{width:1440,height:940}});
  page.on('pageerror',err=>issues.push(err.message));
  page.on('request',req=>{if(req.url()!==url)issues.push('External request');});
  page.setDefaultTimeout(15000);
  const click=async(key,v)=>{
    const target=page.locator('[data-k="'+key+'"]'+(v?'[data-v="'+v+'"]':'')).first();
    if(key==='inspect'&&!await target.isVisible())await page.locator('.compare-row > summary').first().click();
    await target.click();
  };
  const source=JSON.parse(require('node:fs').readFileSync(path.join(folder,'history.json'),'utf8').replace(/^\uFEFF/,''));
  const captured=Date.parse(source.captured);
  await page.clock.setFixedTime(captured+2*86400000);
  await page.goto(url);
  assert.deepEqual(issues,[]);
  await page.waitForSelector('.track');
  const fit=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
  assert.ok(await fit());
  const net=()=>page.locator('.metric strong').first().textContent();
  const status=page.locator('.export-status');
  assert.equal(await page.locator('.topline .positive').count(),0);
  assert.match(await status.locator('time').innerText(),/2 дня назад/);
  await status.locator('summary').click();
  assert.match(await status.innerText(),/v1[\s\S]+v2/);
  const coverage=async key=>Number((await status.locator('[data-coverage="'+key+'"] b').innerText()).replace(/\D/g,''));
  const linked=new Set(source.deals.filter(d=>[0,1].includes(d.type)&&d.order!=='0').map(d=>d.order));
  assert.equal(await coverage('orders'),source.orders);
  assert.equal(await coverage('linked'),linked.size);
  assert.equal(await coverage('difference'),source.orders-linked.size);
  assert.equal(await status.locator('[data-coverage=first]').count(),0);
  assert.match(await status.innerText(),/MAE\/MFE · N\/A/);
  await status.locator('summary').click();
  const iso=n=>new Date(n).toISOString().slice(0,10);
  const cents=text=>Number(text.replace('−','-').replace(/[^0-9-]/g,''));
  const trades=source.deals.filter(d=>[0,1].includes(d.type));
  const cash=d=>['profit','commission','swap','fee'].reduce((s,k)=>s+Math.round(d[k]*100),0);
  const anchor=iso(Math.max(...source.deals.map(d=>d.time_msc))),start=anchor.slice(0,7)+'-01';
  const lastTrade=iso(Math.max(...trades.map(d=>d.time_msc)));
  const latest=trades.filter(d=>iso(d.time_msc)===lastTrade);
  const lookup=page.locator('.ticket-lookup');
  const query=lookup.locator('input');
  const search=async id=>{await query.fill(id);await query.press('Enter');};
  const early=trades.find(d=>iso(d.time_msc)<lastTrade&&d.entry===0&&d.position_id===d.order);
  assert.ok(early);
  await lookup.locator('summary').click();
  await search('#'+early.ticket);
  await lookup.locator('[data-match=deal]').click();
  assert.ok(await page.locator('.execution:focus').getAttribute('data-deal')===early.ticket);
  await click('close');
  await search(early.order);
  for(const kind of ['position','order']){
    const result=lookup.locator('[data-match='+kind+']');
    assert.ok(await result.getAttribute('data-v')===early.position_id);
    await result.click();
    assert.ok((await page.locator('dialog[open] .execution').first().getAttribute('data-deal'))===early.ticket);
    await click('close');
  }
  await page.setViewportSize({width:360,height:844});
  await click('lang');
  assert.ok(await query.inputValue()===early.order);
  assert.equal(await lookup.locator('[data-match=position]').count(),1);
  assert.ok(await fit());
  await search('18446744073709551615');
  assert.match(await lookup.innerText(),/No matches/);
  await search('1e5');
  assert.match(await lookup.innerText(),/digits/);
  await lookup.locator('summary').click();
  await click('lang');
  await page.setViewportSize({width:1440,height:940});
  assert.equal(await query.inputValue(),'');
  const account=async key=>cents(await page.locator('[data-value="'+key+'"] b').last().innerText());
  assert.equal(await page.inputValue('[data-filter=start]'),lastTrade);
  assert.equal(await page.inputValue('[data-filter=end]'),lastTrade);
  assert.equal(await account('booked'),latest.reduce((s,d)=>s+cash(d),0));
  assert.equal(await account('snapshot'),Math.round(+source.equity*100)-Math.round(+source.balance*100));
  const costs=d=>['commission','swap','fee'].reduce((s,k)=>s+Math.round(d[k]*100),0);
  const comparisonTotal=async()=>cents(await page.locator('.compare-total b').innerText());
  const owners=new Map(trades.filter(d=>d.entry===0).map(d=>[d.position_id,d.reason===3?d.magic:'manual']));
  async function checkBars(items,by,value){
    const expected=new Map();
    for(const d of items)expected.set(by(d),(expected.get(by(d))??0)+value(d));
    const actual=await page.locator('.compare-row').evaluateAll(nodes=>nodes.map(n=>[
      n.dataset.key,n.querySelector('summary b').textContent]));
    assert.equal(actual.length,expected.size);
    for(const [id,amount] of actual)assert.equal(cents(amount),expected.get(id));
    assert.equal(await comparisonTotal(),items.reduce((s,d)=>s+value(d),0));
  }
  const magicKey=d=>owners.get(d.position_id),symKey=d=>d.symbol;
  // Independent grouping from original source columns, including equal-time deals.
  function decline(items){
    const buckets=new Map();
    for(const d of items)buckets.set(d.time_msc,(buckets.get(d.time_msc)??0)+cash(d));
    let net=0,peak=0,dd=0;
    for(const [,value] of [...buckets].sort((a,b)=>a[0]-b[0])){
      net+=value;peak=Math.max(net,peak);dd=Math.min(dd,net-peak);
    }
    return {dd,points:buckets.size};
  }
  const {bookingPath}=require('../src/analytics/history-tools.js');
  const days=new Map();
  for(const d of trades){
    const key=iso(d.time_msc);
    if(!days.has(key))days.set(key,[]);
    days.get(key).push(d);
  }
  let changed=0;
  for(const fills of days.values()){
    const ordered=fills.slice().sort((a,b)=>a.time_msc-b.time_msc||Number(BigInt(a.ticket)-BigInt(b.ticket)));
    const rows=ordered.map(d=>({time:d.time_msc,cash:cash(d),commission:Math.round(d.commission*100)}));
    const {dd,points}=decline(fills),actual=bookingPath(rows);
    assert.equal(actual.dd,dd);
    assert.equal(actual.points.length,points);
    if(bookingPath(rows.map((d,i)=>({...d,time:i}))).dd!==dd)changed++;
  }
  console.log('Trading days checked',days.size,'changed drawdowns',changed);
  async function checkDecline(items){
    await click('mode','drawdown');
    const {dd,points}=decline(items);
    assert.equal(cents(await page.locator('.curve .caption b').innerText()),dd);
    assert.equal(Number(await page.locator('.track').getAttribute('aria-valuemax')),points+1);
    if(dd){
      await page.locator('.booked-decline > summary').click();
      const sums=await page.locator('.decline-owner > summary b').allTextContents();
      assert.equal(sums.reduce((n,text)=>n+cents(text),0),dd);
      const first=page.locator('.decline-owner').first();
      const curve=await page.locator('.track').elementHandle();
      await click('compareBy','symbol');
      await click('compareBy','magic');
      assert.ok(await curve.evaluate(el=>el.isConnected));
      assert.ok(await page.locator('.booked-decline').evaluate(el=>el.open));
      await first.locator(':scope > summary').click();
      const sample=first.locator('[data-k=bookingFill]').first();
      await sample.click();
      assert.equal(await page.locator('.execution:focus').getAttribute('data-deal'),await sample.getAttribute('data-deal'));
      await click('close');
      assert.ok(await fit());
    }
    await click('mode','cash');
  }
  await checkDecline(latest);
  await checkBars(latest,magicKey,cash);
  await click('compareMetric','costs');
  await checkBars(latest,magicKey,costs);
  await click('compareBy','symbol');
  await checkBars(latest,symKey,costs);
  const firstBar=page.locator('.compare-row').first();
  await firstBar.locator(':scope > summary').click();
  await firstBar.locator('.symbol-owners > details > summary').first().click();
  await firstBar.locator('[data-pid] > summary').first().click();
  const jump=firstBar.locator('[data-k=bookingFill]').first();
  await jump.click();
  assert.equal(await page.locator('.execution:focus').getAttribute('data-deal'),await jump.getAttribute('data-deal'));
  await click('close');
  await click('compareBy','magic');
  await click('compareMetric','booked');
  assert.equal(await page.locator('.archive-day,.review-report,.source-monitor,.risk-minimum').count(),0);
  await page.locator('.imported-period .posted-details:not(.imported-funds) > summary').click();
  await page.locator('.cost-selected > summary').click();
  while(await page.locator('.cost-selected [data-k=moreBookings]').count())await click('moreBookings');
  const sources=page.locator('.cost-selected .cost-source');
  assert.equal(await sources.count(),latest.length);
  const tickets=new Set(latest.map(d=>d.ticket));
  for(const id of await sources.evaluateAll(nodes=>nodes.map(n=>n.dataset.booking)))assert.ok(tickets.delete(id));
  assert.equal(tickets.size,0);
  const selectedFill=sources.last();
  await selectedFill.locator('summary').click();
  await click('compareMetric','costs');
  await click('compareMetric','booked');
  assert.ok(await selectedFill.evaluate(el=>el.open));
  assert.equal(await sources.count(),latest.length);
  await selectedFill.locator('[data-k=bookingFill]').click();
  assert.ok(await page.locator('.execution:focus').getAttribute('data-deal')===await selectedFill.getAttribute('data-booking'));
  await click('close');
  await click('lang');await page.setViewportSize({width:360,height:844});
  await status.locator('summary').click();
  assert.match(await status.innerText(),/2 days ago/);
  assert.match(await status.innerText(),/A v2 export is required/);
  assert.match(await page.locator('.imported-period').innerText(),/Checked against export/);
  assert.ok(await fit());
  await page.clock.setFixedTime(captured-60000);
  await click('lang');await page.setViewportSize({width:1440,height:940});
  assert.match(await status.locator('time').innerText(),/Проверьте часы/);
  await page.clock.setFixedTime(Date.now());
  await click('reset');
  const ea=await net();
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'desktop.png')});
  await click('scope','all');assert.notEqual(await net(),ea);
  await checkBars(trades,magicKey,cash);
  await checkDecline(trades);
  await click('compareMetric','costs');
  await checkBars(trades,magicKey,costs);
  assert.equal(await page.locator('[data-breakdown] [data-pid]').count(),0);
  const counts=new Map();
  for(const key of owners.values())counts.set(key,(counts.get(key)??0)+1);
  const largest=[...counts].sort((a,b)=>b[1]-a[1])[0][0];
  const biggest=page.locator('.compare-row[data-key="'+largest+'"]');
  await biggest.locator(':scope > summary').click();
  await biggest.locator('[data-k=morePositions]').click();
  assert.equal(await biggest.locator('[data-pid]').count(),50);
  await click('compareBy','symbol');
  await checkBars(trades,symKey,costs);
  await click('compareBy','magic');
  await click('compareMetric','booked');
  await click('scope','ea');assert.equal(await net(),ea);
  await click('rank','worst');
  const eaFilter=()=>page.inputValue('[data-filter=ea]');
  const picks=()=>page.locator('.contribution [data-k=inspect]').evaluateAll(nodes=>nodes.map(x=>x.dataset.v));
  const allPicks=await picks();
  assert.ok(allPicks.length>1);
  await click('inspect');
  assert.equal(await eaFilter(),allPicks[0]);
  await click('page','home');
  assert.equal(await eaFilter(),'');
  assert.deepEqual(await picks(),allPicks);
  await page.selectOption('[data-filter=ea]',allPicks[0]);
  assert.deepEqual(await picks(),[allPicks[0]]);
  await click('inspect');await click('returnView');
  assert.equal(await eaFilter(),allPicks[0]);
  await click('allMagic');
  assert.deepEqual(await picks(),allPicks);
  assert.equal(await net(),ea);
  await click('inspect');
  await click('position');
  assert.ok(await page.locator('dialog[open] .execution').count()>0);
  await click('close');
  await click('reset');
  await page.selectOption('[data-filter=exit]','6');
  assert.match(await page.locator('.book').innerText(),/Stop Out/);
  await page.selectOption('[data-filter=exit]','manual');
  assert.ok(await page.locator('.book tbody tr').count()>0);
  await click('page','home');await click('reset');
  const previousEnd=iso(Date.parse(start)-86400000),previousStart=previousEnd.slice(0,7)+'-01';
  const dates=()=>page.locator('.calendar input').evaluateAll(nodes=>nodes.map(i=>i.value));
  const entries=new Map(trades.filter(d=>d.entry===0&&d.reason===3).map(d=>[d.position_id,d]));
  const earnings=(from,until)=>trades.filter(d=>entries.has(d.position_id)&&from<=iso(+d.time_msc)&&iso(+d.time_msc)<until)
    .reduce((sum,d)=>sum+['profit','commission','swap','fee'].reduce((v,k)=>v+Math.round(d[k]*100),0),0);
  const toCents=async()=>Number((await net()).replace('−','-').replace(/[^0-9-]/g,''));
  const {lifecycle}=require('../src/analytics/history-tools.js');
  const inventory=new Map(source.positions.map(p=>[p.identifier,{pid:p.identifier,lots:p.volume,
    cash:Math.round(p.profit*100)+Math.round(p.swap*100)}]));
  const paths=new Map();
  for(const d of trades){
    const pid=d.position_id;
    if(!paths.has(pid))paths.set(pid,[]);
    paths.get(pid).push({pid,time:+d.time_msc,entry:d.entry,reason:d.reason,lots:d.volume,gross:Math.round(d.profit*100),cash:cash(d)});
  }
  let allBooked=0,allPeriod=0,partials=0;
  for(const [pid,path] of paths){
    path.sort((a,b)=>a.time-b.time);
    const life=lifecycle(path,inventory.get(pid),Date.parse(start),Date.parse(anchor)+86400000);
    allBooked+=life.booked;
    if(entries.has(pid))allPeriod+=life.periodCash??0;
    partials+=life.steps.filter(s=>s.partial).length;
  }
  assert.equal(allBooked,trades.reduce((s,d)=>s+cash(d),0));
  assert.equal(allPeriod,earnings(start,iso(Date.parse(anchor)+86400000)));
  const figure=async cls=>cents(await page.locator('.life-money .'+cls+' b').innerText());
  await click('page','deals');await click('scope','all');
  await page.selectOption('[data-filter=exit]','partial');
  assert.equal(await page.locator('tbody tr').count(),partials);
  const partialPid=await page.locator('tbody tr').first().getAttribute('data-v');
  await click('position');
  const example=paths.get(partialPid);
  assert.equal(await figure('booked'),example.reduce((s,r)=>s+r.cash,0));
  assert.equal(await figure('exit-net'),example[1].cash);
  assert.equal(await page.locator('.execution .matched').count(),1);
  assert.equal(await page.locator('.execution').count(),example.length);
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'partial.png')});
  await click('close');await click('reset');
  const cross=[...paths.values()].filter(path=>entries.has(path[0].pid)&&path.length===2&&path[0].cash&&
    iso(path[0].time).slice(0,7)!==iso(path[1].time).slice(0,7)).sort((a,b)=>b[1].time-a[1].time)[0];
  const [entry,exit]=cross;
  await page.selectOption('[data-filter=ea]',entries.get(entry.pid).magic);
  await page.fill('[data-filter=start]',iso(exit.time));
  await page.fill('[data-filter=end]',iso(exit.time));
  while(!await page.locator('tbody tr[data-v="'+entry.pid+'"]').count()){
    assert.ok(await page.locator('[data-k=next]').isEnabled());
    await click('next');
  }
  await click('position',entry.pid);
  assert.equal(await figure('booked'),entry.cash+exit.cash);
  assert.equal(await figure('period-net'),exit.cash);
  assert.equal(await page.locator('.execution .matched').count(),1);
  await click('close');await click('reset');
  const resultCents=async name=>cents(await page.locator('[data-result="'+name+'"] strong').innerText());
  async function checkClosed(a,b){
    const closed=[...paths].filter(([pid,v])=>entries.has(pid)&&!inventory.has(pid)&&
      iso(v.at(-1).time)>=a&&iso(v.at(-1).time)<b);
    const total=closed.flatMap(([,v])=>v).reduce((s,r)=>s+r.cash,0);
    const postings=earnings(a,b);
    assert.equal(await resultCents('closed'),total);
    assert.equal(await resultCents('postings'),postings);
    assert.equal(await resultCents('difference'),total-postings);
    const bridge=(await page.locator('.settlement .pair b').allTextContents()).map(cents);
    assert.deepEqual([bridge[0],bridge[0]+bridge[1]+bridge[2],bridge[3]],[postings,total,total]);
    assert.equal(await page.locator('.book h2 small').innerText().then(s=>Number(s.replace(/\D/g,''))),closed.length);
  }
  await click('period','month');
  await page.selectOption('[data-filter=exit]','manual');
  await click('ledger','closed');
  assert.equal(await page.locator('[data-filter=exit]').count(),0);
  await checkClosed(start,iso(Date.parse(anchor)+86400000));
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'closed.png')});
  await click('positionSort','cash');
  const firstCash=async()=>cents(await page.locator('.book tbody tr').first().locator('td').last().innerText());
  const bestCash=await firstCash();
  await click('positionSort','cash');
  assert.ok(await firstCash()<bestCash);
  await click('next');await click('prev');
  await click('bucket','earlier');
  const priorPid=await page.locator('.book tbody tr').first().getAttribute('data-v');
  assert.ok(iso(paths.get(priorPid)[0].time)<start);
  await click('position');
  assert.equal(await figure('booked'),await firstCash());
  assert.equal(await page.locator('.exit-net').count(),0);
  await click('close');
  await click('older');await checkClosed(previousStart,start);
  await click('bucket','pending');
  const outstanding=await page.locator('tbody tr').evaluateAll(rows=>rows.map(r=>r.dataset.v));
  assert.ok(outstanding.length>0&&outstanding.every(pid=>inventory.has(pid)||iso(paths.get(pid).at(-1).time)>=start));
  await click('lang');
  assert.match(await page.locator('.settlement').innerText(),/Reverse in-period postings/);
  await click('lang');await click('ledger','fills');
  assert.equal(await page.inputValue('[data-filter=exit]'),'manual');
  await click('reset');await click('page','home');
  await click('page','months');
  const monthRows=page.locator('.monthly tbody tr');
  const monthlyResults=()=>monthRows.evaluateAll(rows=>rows.map(r=>[r.dataset.v,r.cells[1].innerText]));
  const results=await monthlyResults();
  assert.ok(results.length>=12);
  for(const [date,value] of results){
    if(!date)continue;
    const d=new Date(date);
    d.setUTCMonth(d.getUTCMonth()+1);
    assert.equal(cents(value),earnings(date,iso(d)));
  }
  assert.equal(results.reduce((sum,[,value])=>sum+cents(value),0),await toCents());
  assert.equal(await page.locator('.monthly tbody tr:first-child .warn').count(),1);
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'months.png')});
  const sourceDays=new Map();
  for(const d of trades){
    if(!entries.has(d.position_id))continue;
    const day=iso(+d.time_msc);
    sourceDays.set(day,(sourceDays.get(day)??0)+cash(d));
  }
  await click('monthView','days');
  const focus='[data-filter=focusMonth]';
  const dayTotal=async()=>cents(await page.locator('.day-total b').innerText());
  const gridDays=()=>page.locator('.day-cell').evaluateAll(cells=>cells.map(c=>
    [c.dataset.date,c.dataset.status,c.querySelector('b')?.innerText]));
  for(const [date,value] of results){
    if(!date)continue;
    await page.selectOption(focus,date);
    const cells=await gridDays();
    assert.equal(await dayTotal(),cents(value));
    assert.equal(cells.reduce((s,[,,v])=>s+(v?cents(v):0),0),cents(value));
    assert.equal(cells.filter(([,status])=>status==='active').length,
      [...sourceDays.keys()].filter(x=>x.startsWith(date.slice(0,7))).length);
    for(const [day,status,v] of cells){
      if(day>anchor)assert.equal(status,'future');
      if(sourceDays.has(day))assert.equal(cents(v),sourceDays.get(day));
      else assert.notEqual(status,'active');
    }
  }
  await page.selectOption(focus,start);
  assert.ok(await fit());
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'calendar.png')});
  const worst=(await gridDays()).filter(([,s])=>s==='active').sort((a,b)=>cents(a[2])-cents(b[2]))[0];
  await click('dayDeals',worst[0]);
  assert.deepEqual(await dates(),[worst[0],worst[0]]);
  assert.equal(cents(await page.locator('.book .heading b').innerText()),cents(worst[2]));
  await click('position');await click('close');
  await click('returnView');
  assert.equal(await page.inputValue(focus),start);
  await click('focusMonth',previousStart);
  assert.equal(await dayTotal(),cents(results[1][1]));
  await click('lang');await click('theme');
  assert.match(await page.locator('.day-sheet').innerText(),/Active days/);
  assert.equal(await dayTotal(),cents(results[1][1]));
  await click('lang');await click('theme');
  await click('monthView','summary');
  await click('monthRank',start);
  assert.deepEqual(await dates(),[start,anchor]);
  assert.equal(await toCents(),cents(results[0][1]));
  await click('inspect');await click('returnView');
  assert.deepEqual(await dates(),[start,anchor]);
  await click('returnView');
  assert.deepEqual(await monthlyResults(),results);
  await click('monthDeals',previousStart);
  assert.deepEqual(await dates(),[previousStart,previousEnd]);
  assert.equal(cents(await page.locator('.book .heading b').innerText()),cents(results[1][1]));
  await click('page','months');
  await page.fill('[data-filter=start]',previousEnd);
  await click('focusMonth',previousStart);
  assert.equal((await gridDays()).filter(([,status])=>status==='excluded').length,29);
  await click('monthView','summary');
  await click('monthDeals',previousStart);
  assert.deepEqual(await dates(),[previousEnd,previousEnd]);
  await click('returnView');
  await click('page','home');await click('reset');
  await click('period','month');
  assert.deepEqual(await dates(),[start,anchor]);
  assert.equal(await toCents(),earnings(start,iso(Date.parse(anchor)+86400000)));
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'month.png')});
  await click('older');
  assert.deepEqual(await dates(),[previousStart,previousEnd]);
  assert.equal(await toCents(),earnings(previousStart,start));
  await click('newer');assert.deepEqual(await dates(),[start,anchor]);
  for(const unit of ['quarter','year','week','day']){
    await click('period',unit);
    const [from,end]=await dates();
    assert.equal(end,anchor);
    await click('older');assert.equal((await dates())[1],iso(Date.parse(from)-86400000));
    await click('current');assert.deepEqual(await dates(),[from,end]);
  }
  await click('period','month');await click('mode','drawdown');
  await click('page','rank');await click('sort','cash');
  await click('reset');await click('next');await click('prev');
  await click('page','open');
  assert.ok(await page.locator('.book tbody tr').count()>0);
  async function checkOpen(selected){
    const net=p=>Math.round(p.profit*100)+Math.round(p.swap*100);
    const total=(list,fn)=>list.reduce((s,p)=>s+fn(p),0);
    const expected=new Map();
    for(const p of selected){
      const key=JSON.stringify([owners.get(p.identifier),p.symbol,p.type?'SELL':'BUY']);
      if(!expected.has(key))expected.set(key,[]);
      expected.get(key).push(p);
    }
    for(const [key,fn] of [['profit',p=>Math.round(p.profit*100)],['swap',p=>Math.round(p.swap*100)],['cash',net]]){
      const values=(await page.locator('[data-open-total='+key+'] b').allTextContents()).map(cents);
      assert.ok(values[0]===total(selected,fn)&&values[1]===total(source.positions,fn));
    }
    assert.ok(total(source.positions,net)===Math.round(+source.equity*100)-Math.round(+source.balance*100));
    await page.locator('.inventory-groups > summary').click();
    const groups=await page.locator('.inventory-group').evaluateAll(nodes=>nodes.map(el=>({
      key:JSON.stringify([el.dataset.owner,el.dataset.symbol,el.dataset.side]),
      result:el.querySelector('.inventory-value b').textContent,
      lots:el.querySelector('.inventory-label small').textContent.split(' · ')[1].split(' ')[0],
      ids:[...el.querySelectorAll('[data-k=costPosition]')].map(x=>x.dataset.v)
    })));
    let previous=-Infinity;
    for(const g of groups){
      const rows=expected.get(g.key);
      assert.ok(rows&&rows.length===g.ids.length&&rows.every(p=>g.ids.includes(p.identifier)));
      assert.ok(cents(g.result)===total(rows,net)&&cents(g.result)>=previous);
      assert.ok(Math.round(Number(g.lots.replace(',','.'))*1e8)===total(rows,p=>Math.round(p.volume*1e8)));
      previous=cents(g.result);
      expected.delete(g.key);
    }
    assert.equal(expected.size,0);
    const group=page.locator('.inventory-group').first();
    await group.locator('summary').click();
    assert.ok(await fit());
    const sample=group.locator('[data-k=costPosition]').first();
    const pid=await sample.getAttribute('data-v');
    await sample.click();
    assert.ok(await figure('floating')===inventory.get(pid).cash);
    await click('close');
  }
  await click('scope','all');
  await checkOpen(source.positions);
  await click('scope','ea');
  await click('page','audit');await click('lang');await click('theme');
  assert.match(await page.locator('main').innerText(),/Balance difference/);
  await click('lang');await click('theme');await click('page','home');
  await page.setViewportSize({width:390,height:844});
  assert.ok(await fit());
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'mobile.png')});
  await page.setViewportSize({width:360,height:800});
  assert.ok(await fit());
  await click('page','deals');await click('position');await page.keyboard.press('Escape');
  assert.deepEqual(issues,[]);
  await page.setViewportSize({width:1280,height:900});
  await click('page','home');await click('reset');
  const p=source.positions.find(p=>entries.has(p.identifier)),magic=entries.get(p.identifier).magic;
  const pair=JSON.stringify([magic,p.symbol]);
  await click('directory');
  await page.selectOption('#aliases select',magic);
  await page.fill('#aliases input[name=name]','<i>Label</i>');
  await page.click('#aliases .primary');
  for(const name of ['Author','Strategy']){
    if(name==='Strategy')await click('directory');
    await page.click('#create-group');
    await page.fill('#edit-group input[name=name]',name);
    const members=page.locator('#edit-group input[name=members]');
    const index=await members.evaluateAll((cs,s)=>cs.findIndex(c=>c.value===s),pair);
    assert.ok(index>=0);
    await members.nth(index).check();
    await page.click('#edit-group .primary');
  }
  await page.reload();
  await click('reset');
  const chips=page.locator('[data-k=group]');
  assert.equal(await chips.count(),2);
  assert.match(await page.locator('[data-filter=ea]').innerText(),/<i>Label<\/i>/);
  await chips.first().click();
  const subset=await net();
  await chips.last().click();
  assert.equal(await net(),subset);
  assert.equal(await page.locator('.group-tags .warn').count(),1);
  await click('compareBy','group');
  await click('compareMetric','costs');
  const matching=trades.filter(d=>magicKey(d)===magic&&d.symbol===p.symbol);
  const signed=matching.reduce((s,d)=>s+costs(d),0);
  assert.equal(await comparisonTotal(),signed);
  const repeated=await page.locator('.compare-row > summary b').allTextContents();
  assert.deepEqual(repeated.map(cents),[signed,signed]);
  await page.locator('.overlap-details > summary').click();
  assert.equal(cents(await page.locator('.overlap-details .pair b').nth(1).innerText()),signed);
  await page.setViewportSize({width:360,height:800});
  assert.ok(await fit());
  await page.setViewportSize({width:1280,height:900});
  await click('compareBy','magic');
  await click('compareMetric','booked');
  assert.equal(await page.locator('i').filter({hasText:'Label'}).count(),0);
  await page.selectOption('[data-filter=sym]',p.symbol);
  await click('page','months');
  const active=page.locator('.monthly tr[data-k=monthDeals]').first();
  const amount=await active.locator('td').nth(1).innerText();
  await page.setViewportSize({width:360,height:800});
  await active.locator('[data-k=focusMonth]').click();
  assert.ok(await fit());
  assert.equal(await dayTotal(),cents(amount));
  if(process.argv.includes('--preview'))await page.screenshot({path:path.join(folder,'calendar-mobile.png')});
  await click('dayDeals');
  assert.equal(await page.locator('[data-k=group][aria-pressed=true]').count(),2);
  assert.equal(await page.inputValue('[data-filter=sym]'),p.symbol);
  await click('page','months');
  assert.equal(await dayTotal(),cents(amount));
  await click('monthView','summary');
  await active.click();
  assert.equal(cents(await page.locator('.book .heading b').innerText()),cents(amount));
  await click('ledger','closed');
  assert.equal(await resultCents('postings'),cents(amount));
  assert.equal(await page.locator('[data-k=group][aria-pressed=true]').count(),2);
  assert.equal(await page.inputValue('[data-filter=sym]'),p.symbol);
  await page.setViewportSize({width:360,height:800});
  assert.ok(await fit());
  await click('returnView');
  assert.equal(await net(),subset);
  await page.setViewportSize({width:360,height:800});
  assert.ok(await fit());
  await click('page','home');
  await page.selectOption('[data-filter=ea]',magic);
  await click('inspect');await click('page','home');
  await click('allMagic');
  assert.equal(await eaFilter(),'');
  assert.equal(await page.inputValue('[data-filter=sym]'),p.symbol);
  assert.equal(await page.locator('[data-k=group][aria-pressed=true]').count(),2);
  assert.equal(await net(),subset);
  await page.setViewportSize({width:1280,height:900});
  await click('page','open');
  assert.equal(await page.locator('.book tbody tr').count(),source.positions.filter(q=>
    entries.get(q.identifier)?.magic===magic&&q.symbol===p.symbol).length);
  await page.setViewportSize({width:360,height:800});
  const openPid=await page.locator('tbody tr').first().getAttribute('data-v');
  await checkOpen(source.positions.filter(q=>entries.get(q.identifier)?.magic===magic&&q.symbol===p.symbol));
  await click('lang');await click('position');
  assert.equal(await figure('floating'),inventory.get(openPid).cash);
  assert.equal(await page.locator('.life .period-net').count(),0);
  assert.match(await page.locator('.life').innerText(),/MAE\/MFE unavailable/);
  assert.ok(await page.locator('#detail').evaluate(d=>d.scrollWidth<=d.clientWidth));
  await click('close');await click('lang');
  await click('page','home');await click('period','month');
  assert.ok(await fit());
  await click('lang');await click('theme');
  const savedDates=await dates();
  await page.reload();
  assert.deepEqual(await dates(),savedDates);
  assert.equal(await page.locator('html').getAttribute('lang'),'en');
  assert.equal(await page.locator('html').getAttribute('data-theme'),'light');
  assert.equal(await page.locator('[data-k=group][aria-pressed=true]').count(),2);
  assert.equal(await page.inputValue('[data-filter=sym]'),p.symbol);
  await status.locator('summary').click();
  await click('resetOverview');
  assert.deepEqual(await dates(),[lastTrade,lastTrade]);
  assert.equal(await chips.count(),2);
  assert.equal(await page.inputValue('[data-filter=sym]'),'');
  assert.equal(await page.locator('[data-k=group][aria-pressed=true]').count(),0);
  assert.equal(await account('booked'),latest.reduce((s,d)=>s+cash(d),0));
  await click('page','deals');await click('scope','all');await click('period','all');await click('ledger','closed');
  const settled=[];
  for(const [pid,path] of paths){
    if(inventory.has(pid))continue;
    const end=Math.max(...path.filter(d=>d.entry).map(d=>d.time));
    const reasons=new Set(path.filter(d=>d.entry&&d.time===end).map(d=>String(d.reason)));
    settled.push({pid,reason:reasons.size===1?[...reasons][0]:'ambiguous',net:path.reduce((s,r)=>s+r.cash,0)});
  }
  const total=items=>items.reduce((s,r)=>s+r.net,0);
  async function checkSubset(items){
    const label=await page.locator('.closed-subtotal b').innerText();
    if(!items.length){assert.equal(label,'N/A');return;}
    assert.equal(cents(label),total(items));
    assert.equal(await resultCents('closed'),total(settled));
    assert.equal(Number((await page.locator('.book h2 small').innerText()).replace(/\D/g,'')),items.length);
    const ids=new Set(items.map(x=>x.pid));
    for(const id of await page.locator('.book tbody tr').evaluateAll(nodes=>nodes.map(n=>n.dataset.v)))assert.ok(ids.has(id));
    assert.ok(await fit());
  }
  await checkSubset(settled);
  for(const [bucket,sign] of [['winners',1],['losers',-1],['flatRows',0]]){
    await click('bucket',bucket);
    await checkSubset(settled.filter(r=>Math.sign(r.net)===sign));
  }
  await click('bucket','closed');
  const reasons=[...new Set(settled.map(x=>x.reason))];
  assert.equal(await page.locator('[data-filter=finalExit] option').count(),reasons.length+1);
  for(const reason of reasons){
    await page.selectOption('[data-filter=finalExit]',reason);
    await checkSubset(settled.filter(r=>r.reason===reason));
  }
  await page.setViewportSize({width:360,height:800});
  await click('lang');await click('bucket','losers');
  await checkSubset(settled.filter(r=>r.reason===reasons.at(-1)&&r.net<0));
  assert.ok(await fit());
  console.log('Closed positions checked',settled.length,'exit reasons',reasons.length);
  assert.deepEqual(issues,[]);
  console.log("Tickmill snapshot passed: offline, daily calendar and return, closed positions and reconciliation, lifecycle, partial and cross-month exits, monthly totals, navigation, all Magic, calendar totals, group overlap, names, charts, ranking, deals, open, audit, RU/EN, desktop and mobile");
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
