/* Dates are calendar labels on the source scale. No host timezone conversion. */
const HistoryTools=(()=>{
  const unitDay=86400000;
  const compareId=new Intl.Collator('en',{numeric:true}).compare;
  const date=n=>new Date(n).toISOString().slice(0,10);
  function period(today,unit,back=0){
    const t=Date.parse(today);
    if(!Number.isFinite(t)||date(t)!==today||!Number.isSafeInteger(back)||back<0)
      throw Error('Invalid calendar input');
    const d=new Date(t), y=d.getUTCFullYear(),m=d.getUTCMonth();
    function boundary(n){
      if(unit==='day')return t-n*unitDay;
      if(unit==='week')return t-((d.getUTCDay()+6)%7+7*n)*unitDay;
      const months={month:1,quarter:3,year:12}[unit];
      if(!months)throw Error('Unknown period');
      return Date.UTC(y,Math.floor(m/months)*months-n*months,1);
    }
    const start=boundary(back),until=back?boundary(back-1):t+unitDay;
    return {start:date(start),end:date(until-unitDay),until:date(until)};
  }
  // Persist only overview preferences. Relative dates follow the next snapshot.
  function dayView(state,en,light,directoryKey){
    const {scope,ea,sym,selected,rank,mode,compareBy,compareMetric,period,back,start,end}=state;
    return {en,light,scope,ea,sym,selected:[...selected],rank,mode,compareBy,compareMetric,period,back,
      ...(selected.length?{directoryKey}:{}),...(period==='custom'?{start,end}:{})};
  }
  function restoreDayView(v,{ids,symbols,groups,directoryKey,first,last}){
    const valid=ok=>{if(!ok)throw Error('invalid');};
    valid(typeof v?.en==='boolean'&&typeof v.light==='boolean');
    valid(['ea','manual','all'].includes(v.scope)&&['best','worst'].includes(v.rank)&&
      ['cash','drawdown','fees'].includes(v.mode)&&['magic','group','symbol'].includes(v.compareBy)&&
      ['booked','value','costs'].includes(v.compareMetric));
    if(v.ea!==''&&(v.ea==='manual'||v.scope==='manual'||!ids.includes(v.ea)))throw Error('magic');
    if(v.sym!==''&&!symbols.includes(v.sym))throw Error('symbol');
    valid(Array.isArray(v.selected)&&new Set(v.selected).size===v.selected.length);
    if(v.selected.length&&(v.scope!=='ea'||v.directoryKey!==directoryKey||
      !v.selected.every(id=>groups.some(g=>g.id===id))))throw Error('group');
    const prefs=dayView(v,v.en,v.light,directoryKey);
    const {en,light,directoryKey:ignored,...state}=prefs;
    valid(Number.isSafeInteger(v.back)&&v.back>=0);
    if(v.period==='custom'){
      const iso=d=>typeof d==='string'&&/^\d{4}-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&date(Date.parse(d))===d;
      valid(!v.back&&iso(v.start)&&iso(v.end)&&v.start<=v.end&&v.end<=last&&v.start>=first.slice(0,4)+'-01-01');
    }else{
      valid(['day','week','month','quarter','year','all'].includes(v.period));
      valid(v.period!=='all'||v.back===0);
      const range=v.period==='all'?{start:first,end:last}:period(last,v.period,v.back);
      valid(range.end>=first);
      state.start=range.start;
      state.end=range.end;
    }
    return {state,en,light};
  }
  const key=r=>JSON.stringify([r.ea,r.sym]);
  function matcher(groups,chosen,openedOn){
    const rules=new Map();
    for(const id of new Set(chosen)){
      const g=groups.find(g=>g.id===id);
      if(!g)throw Error('Unknown group');
      for(const member of new Set(g.members)){
        if(!rules.has(member))rules.set(member,[]);
        rules.get(member).push(g);
      }
    }
    return row=>{
      const at=openedOn.get(row.pid);
      if(!at||row.ea==='manual')return [];
      return (rules.get(key(row))||[]).filter(g=>(!g.from||g.from<=at)&&(!g.until||at<g.until));
    };
  }
  function select(list,groups,chosen,openedOn){
    const match=matcher(groups,chosen,openedOn);
    let overlap=0;
    const totals=new Map(chosen.map(id=>[id,0]));
    const included=list.filter(row=>{
      if(!chosen.length)return true;
      const hits=match(row);
      if(hits.length>1)overlap++;
      for(const g of hits)totals.set(g.id,totals.get(g.id)+row.cash);
      return hits.length>0;
    });
    return {included,overlap,totals};
  }
  // Source dates are ISO calendar labels. Group only the filtered union of postings.
  function monthly(list,start,end,first,snapshot){
    const buckets=new Map();
    const monthStart=start.slice(0,7)+'-01';
    for(let date=monthStart;date<=end;){
      const d=new Date(date);
      d.setUTCMonth(d.getUTCMonth()+1);
      const next=d.toISOString().slice(0,10);
      const last=new Date(+d-unitDay).toISOString().slice(0,10);
      const from=date<start?start:date,through=last>end?end:last;
      const available=through>=first&&from<=snapshot;
      buckets.set(date.slice(0,7),{
        date,from,through,available,
        partial:available&&(from!==date||through!==last||date<first||last>=snapshot),
        count:0,cash:null,gross:null,costs:null
      });
      date=next;
    }
    for(const row of list){
      const at=row.ts.slice(0,10),b=buckets.get(at.slice(0,7));
      if(!b||at<b.from||at>b.through||at<first||at>snapshot)throw Error('Posting outside calendar range');
      b.count++;
      b.cash=(b.cash??0)+row.cash;
      b.gross=(b.gross??0)+row.gross;
      b.costs=b.cash-b.gross;
    }
    return [...buckets.values()].reverse();
  }
  // The importer has already reconciled Decimal volumes with the position inventory.
  // Use integer units for the visible path to avoid residues after partial fills.
  const lotScale=1e8;
  function units(value){
    const volume=Number(value)*lotScale,n=Math.round(volume);
    if(!Number.isSafeInteger(n)||n<=0||Math.abs(volume-n)>0.0001)
      throw Error('Unsupported lot precision');
    return n;
  }
  function inventoryGroups(positions){
    const seen=new Set(),groups=new Map();
    for(const p of positions){
      if(seen.has(p.pid)||![0,1].includes(p.side)||p.profit+p.swap!==p.cash)
        throw Error('Invalid open position');
      seen.add(p.pid);
      const key=JSON.stringify([p.ea,p.sym,p.side]);
      if(!groups.has(key))groups.set(key,{ea:p.ea,sym:p.sym,side:p.side,items:[],profit:0,swap:0,cash:0,lots:0});
      const g=groups.get(key);
      g.items.push(p);
      g.profit+=p.profit;
      g.swap+=p.swap;
      g.cash+=p.cash;
      g.lots+=units(p.lots);
      if(!Number.isSafeInteger(g.lots))throw Error('Unsupported total volume');
    }
    const result=[...groups.values()];
    for(const g of result){
      g.lots/=lotScale;
      g.items.sort((a,b)=>a.cash-b.cash);
    }
    return result.sort((a,b)=>a.cash-b.cash);
  }
  function lifecycle(items,active,from,until){
    const scale=lotScale;
    const first=items[0],last=items.at(-1);
    if(!first||first.entry!==0||(active&&active.pid!==first.pid))throw Error('Missing opening');
    let left=0,booked=0,gross=0,periodCash=null;
    const steps=items.map((row,i)=>{
      if(row.pid!==first.pid||(i&&(![1,3].includes(row.entry)||row.time<items[i-1].time)))
        throw Error('Inconsistent lifecycle');
      left+=(i?-1:1)*units(row.lots);
      if(left<0)throw Error('Overclosed position');
      const inPeriod=from<=row.time&&row.time<until;
      booked+=row.cash;
      gross+=row.gross;
      if(inPeriod)periodCash=(periodCash??0)+row.cash;
      return {row,inPeriod,remaining:left/scale,partial:i>0&&left>0};
    });
    if(left!==(active?units(active.lots):0))throw Error('Position inventory mismatch');
    return {steps,booked,gross,costs:booked-gross,periodCash,
      initial:steps[0].remaining,closed:(units(first.lots)-left)/scale,remaining:left/scale,
      floating:active?.cash??null,spanMs:active?null:last.time-first.time};
  }
  // The closing inventory belongs to the requested boundary, never a later observation.
  function positionAt(items,active,from,until,selected){
    if(!Number.isSafeInteger(from)||!Number.isSafeInteger(until)||until<=from)
      throw Error('Invalid position window');
    const visible=items.filter(row=>row.time<until);
    if(!visible.some(row=>row.id===selected&&row.time>=from))
      throw Error('Booking outside the selected period');
    const life=lifecycle(visible,active,from,until);
    if(postedBreakdown(visible,life.booked).status!=='matched'||
       (life.floating!=null&&!Number.isSafeInteger(life.floating)))
      throw Error('Unverified position amounts');
    const total=active?(life.floating==null?null:life.booked+life.floating):life.booked;
    return {...life,total};
  }
  // Input is the union of complete in-period postings for the chosen owners.
  // Exit-only filters belong to the executions tab and must not remove entry fees.
  function closedReport(list,paths,inventory,from,until){
    const closed=[],earlier=[],pending=[];
    let postings=0,net=0,prior=0,outside=0,wins=0,flat=0;
    const amounts=new Map();
    for(const row of list){
      postings+=row.cash;
      amounts.set(row.pid,(amounts.get(row.pid)??0)+row.cash);
    }
    for(const [pid,periodCash] of amounts){
      const path=paths.get(pid),entry=path[0],last=path.at(-1);
      const item={pid,entry,periodCash};
      if(inventory.has(pid)||last.time>=until){
        pending.push(item);
        outside+=periodCash;
        continue;
      }
      if(!last.entry||last.time<from)throw Error('Missing final exit in range');
      item.exit=last;
      item.cash=path.reduce((s,r)=>s+r.cash,0);
      item.prior=path.reduce((s,r)=>s+(r.time<from?r.cash:0),0);
      if(item.cash!==item.prior+periodCash)throw Error('Incomplete period for position');
      closed.push(item);
      if(entry.time<from)earlier.push(item);
      net+=item.cash;
      prior+=item.prior;
      wins+=Number(item.cash>0);
      flat+=Number(item.cash===0);
    }
    if(postings+prior-outside!==net)throw Error('Unreconciled period');
    return {closed,earlier,pending,postings,prior,outside,wins,flat,
      net:closed.length?net:null,difference:closed.length?net-postings:null};
  }
  // All timestamps are source-calendar labels. A day without postings has no result.
  function daily(list,month,start,end,first,snapshot){
    const t=Date.parse(month),d=new Date(t);
    if(!Number.isFinite(t)||date(t)!==month||d.getUTCDate()!==1)throw Error('Expected month start');
    const offset=(d.getUTCDay()+6)%7;
    d.setUTCMonth(d.getUTCMonth()+1);
    const days=[];
    for(let n=t;n<+d;n+=unitDay){
      const iso=date(n);
      const status=iso>snapshot?'future':iso<first?'archive':iso<start||iso>end?'excluded':'empty';
      days.push({date:iso,status,cash:null,count:0});
    }
    let cash=null;
    for(const row of list){
      const at=row.ts.slice(0,10),cell=days[Number(at.slice(8))-1];
      if(cell?.date!==at||!['empty','active'].includes(cell.status))
        throw Error('Posting outside calendar selection');
      cell.status='active';
      cell.cash=(cell.cash??0)+row.cash;
      cell.count++;
      cash=(cash??0)+row.cash;
    }
    return {days,offset,cash};
  }
  // Imported deals have millisecond precision. Ticket order within a timestamp
  // is useful for display, but does not establish intermediate account states.
  function bookingPath(rows){
    const points=[];
    let tied=0,mixed=0,net=0,peak=0,high=null,dd=0,episode=null;
    for(let first=0;first<rows.length;){
      const time=rows[first].time;
      if(!Number.isSafeInteger(time)||time<points.at(-1)?.time)throw Error('Invalid booking order');
      let after=first,cash=0,commission=0,positive=false,negative=false;
      while(after<rows.length&&rows[after].time===time){
        const d=rows[after++];
        if(!Number.isSafeInteger(d.cash)||!Number.isSafeInteger(d.commission))throw Error('Invalid booking amount');
        cash+=d.cash;
        commission+=d.commission;
        positive||=d.cash>0;
        negative||=d.cash<0;
      }
      if(after-first>1)tied++;
      if(positive&&negative)mixed++;
      net+=cash;
      if(!Number.isSafeInteger(net)||!Number.isSafeInteger(cash)||!Number.isSafeInteger(commission)||
        !Number.isSafeInteger(net-peak))throw Error('Unsafe booking sum');
      const point={time,cash,commission,net,first,after};
      points.push(point);
      if(net>=peak){
        if(episode&&!episode.recovery)episode.recovery=point;
        peak=net;
        high=point;
      }
      if(net-peak<dd){
        dd=net-peak;
        episode={high,low:point,recovery:null};
      }
      first=after;
    }
    return {points,tied,mixed,net,dd,episode};
  }
  // Monetary snapshots are independent of postings. A known empty snapshot totals zero.
  function floatingPeriod(bookings,start,end,accept=()=>true){
    const total=list=>list==null?null:list.reduce((sum,row)=>sum+(accept(row)?row.cash:0),0);
    const before=total(start),after=total(end);
    return {booked:total(bookings),before,after,change:before==null||after==null?null:after-before};
  }
  function periodValue(bookings,start,end){
    const totals=floatingPeriod(bookings,start,end);
    return {...totals,value:totals.change==null?null:totals.booked+totals.change};
  }
  // A reconciliation of already booked executions. No inferred charges or price effects.
  function postedBreakdown(postings,booked){
    const components=['gross','commission','swap','fee'];
    const totals={gross:0,commission:0,swap:0,fee:0};
    const seen=new Set(),issues=[];
    let cash=0,conflict=false;
    for(const d of postings){
      const missing=components.filter(k=>!Number.isSafeInteger(d[k]));
      const duplicate=!d.id||seen.has(d.id);
      seen.add(d.id);
      if(duplicate||!Number.isSafeInteger(d.cash)){
        issues.push({id:d.id,reason:'invalid'});
        return {gross:null,commission:null,swap:null,fee:null,net:null,status:'conflict',issues};
      }
      cash+=d.cash;
      for(const field of components){
        if(missing.includes(field))totals[field]=null;
        else if(totals[field]!==null)totals[field]+=d[field];
      }
      if(missing.length)issues.push({id:d.id,reason:'missing',missing});
      else if(components.reduce((s,k)=>s+d[k],0)!==d.cash){
        conflict=true;
        issues.push({id:d.id,reason:'mismatch'});
      }
    }
    const status=conflict||cash!==booked?'conflict':issues.length?'missing':'matched';
    return {...totals,net:status==='matched'?cash:null,status,issues};
  }
  // Carry-in and carry-out inventory may contain positions without any postings in the period.
  function contributions(bookings,start,end,accept=()=>true){
    const positions=new Map();
    function collect(rows,field){
      if(rows==null)return null;
      const selected=rows.filter(accept);
      for(const row of selected){
        const {pid,ea,sym}=row;
        if(!pid||!Number.isSafeInteger(row.cash))throw Error('Invalid period observation');
        if(!positions.has(pid))positions.set(pid,{pid,ea,sym,postings:[],start:[],end:[]});
        const item=positions.get(pid);
        if(ea!==item.ea||sym!==item.sym)throw Error('Conflicting position identity');
        if(field!=='postings'&&item[field].length)throw Error('Duplicate boundary position');
        item[field].push(row);
      }
      return selected;
    }
    const totals=periodValue(collect(bookings,'postings'),collect(start,'start'),collect(end,'end'));
    const items=[...positions.values()].map(({pid,ea,sym,postings,start:a,end:b})=>({
      pid,ea,sym,postings,...periodValue(postings,start==null?null:a,end==null?null:b)
    }));
    items.sort((a,b)=>(b.value??b.booked)-(a.value??a.booked)||compareId(a.pid,b.pid));
    return {...totals,items};
  }
  // Costs are signed components of posted deals, independent of boundary snapshots.
  function costSelection(selection){
    const postings=selection.items.flatMap(p=>p.postings);
    const all=postedBreakdown(postings,selection.booked);
    const invalid=new Set(),seen=new Set();
    // The first duplicate stops the overall reconciliation. Locate every affected bar too.
    if(all.status==='conflict')for(const {id} of postings){
      if(!id||seen.has(id))invalid.add(id);
      seen.add(id);
    }
    function signed(r){
      if(r.status!=='matched')return null;
      const amount=r.commission+r.swap+r.fee;
      return Number.isSafeInteger(amount)&&r.gross+amount===r.net?amount:null;
    }
    const items=selection.items.map(p=>{
      const components=postedBreakdown(p.postings,p.booked);
      const costs=p.postings.some(d=>invalid.has(d.id))?null:signed(components);
      return {...p,costs,components};
    });
    const costs=items.some(p=>p.costs==null)?null:signed(all);
    return {...selection,items,costs};
  }
  // Input is the already filtered union. A position may be shown in several groups.
  function compareContributions(items,groups,chosen,openedOn,by,metric,order){
    const active=chosen.length?chosen:groups.map(g=>g.id);
    const match=matcher(groups,active,openedOn),buckets=new Map();
    const shared=[];
    for(const item of items){
      const hits=by==='group'?match(item):[{id:by==='symbol'?item.sym:item.ea}];
      if(hits.length>1){
        const extra=item[metric]==null?null:item[metric]*(hits.length-1);
        shared.push({item,groups:hits.map(g=>({id:g.id,name:g.name})),extra});
      }
      if(!hits.length)hits.push({id:'ungrouped'});
      for(const {id,name} of hits){
        if(!buckets.has(id))buckets.set(id,{id,name,items:[],amount:0});
        const bucket=buckets.get(id);
        bucket.items.push(item);
        bucket.amount=bucket.amount==null||item[metric]==null?null:bucket.amount+item[metric];
      }
    }
    const rows=[...buckets.values()].sort((a,b)=>{
      if((a.amount==null)!==(b.amount==null))return a.amount==null?1:-1;
      return (order==='best'?b.amount-a.amount:a.amount-b.amount)||compareId(a.id,b.id);
    });
    const sum=(records,key)=>records.reduce((n,r)=>n==null||r[key]==null?null:n+r[key],0);
    return {rows,overlap:shared.length,shared,extra:sum(shared,'extra'),barTotal:sum(rows,'amount')};
  }
  // The account endpoints must come from observations independent of the period ledger.
  function reconcilePeriod(start,end,account,flows){
    const external=flows.reduce((sum,cash)=>sum+cash,0);
    const balanceChange=account.booked+external;
    function compare(key,expected){
      const before=start?.[key]??null,after=end?.[key]??null;
      const observed=before==null||after==null?null:after-before;
      return {before,after,observed,expected,
        residual:observed==null||expected==null?null:observed-expected};
    }
    return {external,balance:compare('balance',balanceChange),
      equity:compare('equity',account.change==null?null:balanceChange+account.change)};
  }
  function accountPeriod(snapshot,last,start,end,account,flows){
    const opening=date(Date.parse(start)-unitDay);
    const before=snapshot.accountSnapshots?.[opening];
    const after=end===last?snapshot:snapshot.accountSnapshots?.[end];
    const result=reconcilePeriod(before,after,account,flows);
    const residuals=[result.balance.residual,result.equity.residual];
    const status=residuals.some(x=>x!=null&&x!==0)?'mismatch':
      residuals.some(x=>x==null)?'missing':'matched';
    return {...result,status};
  }
  // Signed loss subtotal, including swap, independent of the ability to reprice the snapshot.
  // Samples include bookings at their timestamp. Only the part after the peak is new.
  function accountChange(points,start,end,rows){
    const a=points[start],b=points[end];
    if(!a||!b||start>=end)return null;
    const slice=points.slice(start,end+1);
    if(slice.some((p,i)=>!p.at||!Number.isSafeInteger(p.equity)||!Number.isSafeInteger(p.balance)||
        (i&&(p.at<=slice[i-1].at||p.flow!==0))))return null;
    const postings=rows.filter(d=>a.at<d.ts&&d.ts<=b.at);
    const balance=b.balance-a.balance,equity=b.equity-a.equity;
    const booked=postings.reduce((total,d)=>total+d.cash,0);
    const breakdown=postedBreakdown(postings,booked);
    const residual=breakdown.status==='matched'?balance-booked:null;
    return {balance,equity,difference:equity-balance,breakdown,postings,residual,
      gap:slice.slice(1).some(p=>p.gap),matched:residual===0};
  }
  function openRisk(inventory,reports){
    if(inventory==null)return null;
    let loss=0,losers=0,matched=0,mismatched=0,oldest=null;
    const items=inventory.map(p=>{
      if(!Number.isSafeInteger(p.cash))throw Error('Missing snapshot amount');
      if(p.cash<0){loss+=p.cash;losers++;}
      const report=reports?.[p.pid],age=report?.ageMs??null;
      const path=report?.moneyPath;
      // Historical inventory has an amount but no independent closing price.
      // Keep a full snapshot comparison authoritative when both are present.
      const difference=path?.preliminary&&!path.reason?path.difference:null;
      const status=report?.reconciliation?.state??(!reports?'historical':
        !Number.isSafeInteger(difference)?'unverified':difference===0?'amount_match':'amount_difference');
      if(status==='match'||status==='amount_match')matched++;
      if(status==='difference'||status==='amount_difference')mismatched++;
      if(age!=null)oldest=Math.max(oldest??0,age);
      const swapIssue=['swap_without_rollover','swap_schedule_missing','swap_schedule_conflict']
        .includes(path?.reason)?path.reason:null;
      return {p,age,status,swapIssue};
    }).sort((a,b)=>a.p.cash-b.p.cash);
    return {loss,losers,matched,mismatched,unverified:items.length-matched-mismatched,oldest,items};
  }
  function snapshotQuality(start,end,reports){
    const boundaries=Number(start!=null)+Number(end!=null);
    if(end==null||!end.length||!reports)return {boundaries,price:null,points:null,issues:[]};
    let price=0,points=0;
    const issues=[];
    for(const p of end){
      const r=reports[p.pid];
      if(!r?.price||r.quality!=='complete'||r.reason){
        issues.push({p,reason:r?.reason||'unavailable_stream'});
        continue;
      }
      price++;
      if(r.points)points++;
      else issues.push({p,reason:r.point?'invalid_pair':'no_point'});
    }
    return {boundaries,price,points,issues};
  }
  return {period,dayView,restoreDayView,key,select,matcher,monthly,inventoryGroups,lifecycle,positionAt,closedReport,daily,floatingPeriod,reconcilePeriod,openRisk,snapshotQuality,
    bookingPath,accountChange,periodValue,postedBreakdown,contributions,costSelection,compareContributions,accountPeriod};
})();
if(typeof module!=='undefined')module.exports=HistoryTools;
