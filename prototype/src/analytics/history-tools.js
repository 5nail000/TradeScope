/* Dates are calendar labels on the source scale. No host timezone conversion. */
const HistoryTools=(()=>{
  const unitDay=86400000;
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
  function lifecycle(items,active,from,until){
    const scale=1e8;
    function units(value){
      const volume=Number(value)*scale,n=Math.round(volume);
      if(!Number.isSafeInteger(n)||n<=0||Math.abs(volume-n)>0.0001)
        throw Error('Unsupported lot precision');
      return n;
    }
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
  return {period,key,select,matcher,monthly,lifecycle,closedReport,daily};
})();
if(typeof module!=='undefined')module.exports=HistoryTools;
