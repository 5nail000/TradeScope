/* HISTORY-08. Timing keys are unique within the validated snapshot. */
const HistoryOrders=(()=>{
  const stats=typeof module==='undefined'?Intervals:require('./intervals.js');
  const thresholds=new Map([['over500',500],['over1000',1000]]);
  // Subdivide only the first histogram bar. Keep the published bins intact.
  const shortRanges=new Map([['ms0',[0,0]],['ms1',[1,1]],['ms2',[2,9]],['ms10',[10,49]]]);
  // MT5 identifiers are strings. One number can belong to several object types.
  function ticketMatches(input,rows,positions,timing){
    const id=input.trim().replace(/^#\s*/,'');
    if(!/^[1-9][0-9]{0,19}$/.test(id)||(id.length===20&&id>'18446744073709551615'))return null;
    const orderFills=new Map();
    let deal=null;
    for(const row of rows){
      if(row.id===id)deal=row;
      if(row.order!==id)continue;
      if(!orderFills.has(row.pid))orderFills.set(row.pid,[]);
      orderFills.get(row.pid).push(row);
    }
    return {id,position:positions.get(id)?.[0],deal,orderFills,record:timing?.[id]};
  }
  function filterItems(items,key){
    if(key==='all')return items;
    if(shortRanges.has(key)){
      const [min,max]=shortRanges.get(key);
      return items.filter(x=>x.value!=null&&x.value>=min&&x.value<=max);
    }
    const limit=thresholds.get(key);
    if(limit!=null)return items.filter(x=>x.value!=null&&x.value>=limit);
    return items.filter(x=>x.bin===key||x.reason&&key==='reason-'+x.reason);
  }
  function index(timing,rows){
    const links=new Map();
    for(const d of rows){
      if(!links.has(d.order))links.set(d.order,d);
      else if(links.get(d.order)?.pid!==d.pid)links.set(d.order,null);
    }
    return Object.entries(timing).map(([id,r])=>{
      const d=links.get(id);
      // Ownership follows the opening deal, even for a manual exit.
      return {...r,id,sym:r.symbol,pid:d?.pid,ea:d?.ea,
        leg:d?(d.entry?'exit':'entry'):'unknown',
        market:!!r.side&&[0,1,2,3].includes(r.origin),
        time:r.setup?Date.parse(r.setup.replace(' ','T')+'Z'):null};
    });
  }
  function select(orders,from,until,state,match){
    const included=[];
    let undated=0,unassigned=0,overlap=0;
    for(const r of orders){
      if(!Number.isFinite(r.time)){undated++;continue;}
      if(r.time<from||r.time>=until||state.sym&&r.sym!==state.sym)continue;
      if(state.leg&&r.leg!==state.leg||state.direction&&r.side!==state.direction||
         state.volume&&r.volume!==state.volume||state.outcome&&r.status!==state.outcome)continue;
      if(!r.ea&&(state.scope!=='all'||state.ea||state.selected.length)){unassigned++;continue;}
      if(state.ea&&r.ea!==state.ea||state.scope==='manual'&&r.ea!=='manual'||
         state.scope==='ea'&&r.ea==='manual')continue;
      if(state.selected.length){
        const hits=match(r);
        if(!hits.length)continue;
        if(hits.length>1)overlap++;
      }
      included.push(r);
    }
    return {included,undated,unassigned,overlap};
  }
  // Join only a planned order in its own window and its own synthetic quote stream.
  function quoteIndex(orders,windows,scenario){
    const result=new Map(),seen=new Set();
    for(const [index,window] of windows.entries()){
      for(const id of window.orders){
        if(seen.has(id)){result.delete(id);continue;}
        seen.add(id);
        const order=orders.get(id),report=scenario.quotes[id],row=scenario.windows[index]?.rows[id];
        if(!row||!report||!order||exclusion(order,'first_ms')||!order.pid||
           report.pid!==order.pid||report.symbol!==order.sym||report.side!==order.side)continue;
        const [setup,first]=report.events;
        if(setup?.event!==order.setup||!first||Date.parse(first.event.replace(' ','T')+'Z')-order.time!==order.first_ms||
           row.reasons[0]!==setup.state||row.reasons[1]!==first.state)continue;
        result.set(id,row);
      }
    }
    return result;
  }
  function exclusion(r,field){
    if(!r.market)return r.quality;
    if(r.quality!=='observed'&&!(field==='done_ms'&&r.quality==='missing_volume'))return r.quality;
    if(Number.isSafeInteger(r[field])&&r[field]>=0)return null;
    if(!r.fills)return 'no_fills';
    if(field==='span_ms'&&r.fills===1)return 'single';
    if(field==='full_ms'&&r.status==='cancelled')return 'cancelled';
    return 'conflict';
  }
  function report(orders,field){
    const reasons=new Map(),values=[],items=[];
    for(const row of orders){
      const reason=exclusion(row,field);
      if(reason)reasons.set(reason,(reasons.get(reason)||0)+1);
      const value=reason?null:row[field];
      if(row.market)values.push(value);
      items.push({row,reason,value,bin:reason?'na':String(stats.bucket(value))});
    }
    items.sort((a,b)=>(b.value??-1)-(a.value??-1)||b.row.time-a.row.time);
    return {items,reasons,counts:stats.distribution(values).slice(0,6),...stats.summary(values)};
  }
  // Each order belongs to one profile, even when the selected EA groups overlap.
  function slowProfiles(rows){
    const groups=new Map();
    for(const row of rows){
      if(!row.market)continue;
      const {ea,sym,leg,side,volume}=row;
      const key=JSON.stringify([ea,sym,leg,side,volume]);
      if(!groups.has(key))groups.set(key,{ea,sym,leg,side,volume,values:[]});
      groups.get(key).values.push(exclusion(row,'first_ms')?null:row.first_ms);
    }
    return Array.from(groups.values(),({values,...profile})=>({...profile,...stats.summary(values)}))
      .filter(p=>p.over500)
      .sort((a,b)=>b.over500-a.over500||b.over1000-a.over1000||b.p95-a.p95);
  }
  function profileFilters({ea,sym,leg,side,volume}){
    return {ea:ea==='manual'?'':ea||'',sym,leg,direction:side,volume,
      scope:ea==='manual'?'manual':ea?'ea':'all'};
  }
  // Only the filters visible in the overview belong to the drill-down.
  function overview(orders,from,until,state,match,study){
    const {scope,ea,sym,selected}=state;
    const cohort=select(orders,from,until,{scope,ea,sym,selected},match);
    const parts={entry:[],exit:[],unknown:[]},omissions=new Map();
    for(const row of cohort.included){
      const reason=exclusion(row,'first_ms');
      if(reason)omissions.set(reason,(omissions.get(reason)||0)+1);
      if(row.market)parts[row.leg].push(reason?null:row.first_ms);
    }
    const summary=stats.summary(Object.values(parts).flat());
    const legs=Object.entries(parts).filter(([,values])=>values.length)
      .map(([leg,values])=>({leg,...stats.summary(values)}));
    let shift=null;
    if(study?.windows.at(-1)?.shift){
      const ids=new Set(cohort.included.map(r=>r.id));
      const planned=study.windows.flatMap(w=>w.orders);
      if(planned.length&&planned.every(id=>ids.has(id)))shift={
        count:planned.length,delta:study.windows.at(-1).delta,block:study.windows.at(-1).index
      };
    }
    return {...summary,legs,profiles:summary.over500?slowProfiles(cohort.included):[],registrations:cohort.included.length,shift,omissions,
      undated:cohort.undated,unassigned:cohort.unassigned};
  }
  // The study has already validated identity, registration order and cohort membership.
  function windowComparison(base,window,selection){
    const comparable=window.index>0&&base.complete&&window.complete;
    const delta={};
    for(const p of ['p50','p90','p95','p99']){
      delta[p]=comparable&&Number.isFinite(window[p])&&Number.isFinite(base[p])?window[p]-base[p]:null;
    }
    for(const limit of thresholds.values()){
      const key='at_least_'+limit,a=base[key],b=window[key];
      delta[key]=comparable&&a.denominator===base.n&&b.denominator===window.n&&a.denominator&&b.denominator?
        100*(b.hits.length*a.denominator-a.hits.length*b.denominator)/(a.denominator*b.denominator):null;
    }
    const [source,filter]=selection.split('.');
    const period=source==='base'?base:window;
    const ids=filter==='excluded'?period.excluded.map(x=>x.ticket):
      filter==='500'||filter==='1000'?period['at_least_'+filter].hits:period.orders;
    return {delta,period,ids:ids.slice(),filter};
  }
  return {ticketMatches,windowComparison,index,select,report,overview,thresholds,shortRanges,filterItems,profileFilters,quoteIndex};
})();
if(typeof module!=='undefined')module.exports=HistoryOrders;
