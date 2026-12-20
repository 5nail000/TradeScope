/* HISTORY-08. Timing keys are unique within the validated snapshot. */
const HistoryOrders=(()=>{
  const stats=typeof module==='undefined'?Intervals:require('./intervals.js');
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
  return {index,select,report};
})();
if(typeof module!=='undefined')module.exports=HistoryOrders;
