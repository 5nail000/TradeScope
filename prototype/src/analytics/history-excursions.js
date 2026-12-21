/* HISTORY-16. Each complete position contributes once to each histogram. */
const HistoryExcursions=(()=>{
  const edges=[0,10,25,50,100,200];
  function exitReason(path){
    const final=path.at(-1);
    // Ticket order alone cannot resolve different reasons at the same timestamp.
    for(let i=path.length-2;i>=0&&path[i].time===final.time;i--){
      if(path[i].entry&&path[i].reason!==final.reason)return 'ambiguous';
    }
    return String(final.reason);
  }
  function closedGroups(report,paths,reason){
    const reasons=new Map(report.closed.map(r=>[r.pid,exitReason(paths.get(r.pid))]));
    const matches=r=>!reason||reasons.get(r.pid)===reason;
    const closed=report.closed.filter(matches);
    return {reasons,closed,earlier:report.earlier.filter(matches),
      winners:closed.filter(r=>r.cash>0),losers:closed.filter(r=>r.cash<0),flatRows:closed.filter(r=>r.cash===0)};
  }
  const decimal=value=>typeof value==='string'&&/^\d+(?:\.\d+)?$/.test(value);
  function bucket(value){
    // Compare the integer part to integral edges before any display rounding.
    if(!decimal(value))return -1;
    const floor=Number(value.split('.')[0]);
    return edges.findLastIndex(edge=>floor>=edge);
  }
  function report(items,reports){
    const symbols=new Set(items.map(item=>item.entry.sym));
    const bins={mae:edges.map(()=>[]),mfe:edges.map(()=>[])};
    const excluded=new Map(),eligible=[],sources=new Set(),points=new Set();
    function omit(reason,item){
      if(!excluded.has(reason))excluded.set(reason,[]);
      excluded.get(reason).push(item);
    }
    for(const item of items){
      const r=reports[item.pid];
      if(!r||r.quality!=='complete'||r.reason){
        omit(r?.reason||'unavailable_stream',item);
        continue;
      }
      if(!decimal(r.point)||!/[1-9]/.test(r.point)){
        omit('no_point',item);
        continue;
      }
      if(!r.source||r.method!=='excursion-v2'||!r.price||
          bucket(r.points?.mae?.value)<0||bucket(r.points?.mfe?.value)<0){
        omit('invalid_pair',item);
        continue;
      }
      sources.add(r.source);
      points.add(r.point.replace(/(\.\d*?)0+$/,'$1').replace(/\.$/,''));
      eligible.push(item);
    }
    const blocked=symbols.size>1?'symbols':sources.size>1||points.size>1?'basis':null;
    if(!blocked){
      for(const item of eligible){
        const {mae,mfe}=reports[item.pid].points;
        bins.mae[bucket(mae.value)].push(item);
        bins.mfe[bucket(mfe.value)].push(item);
      }
    }
    return {total:items.length,count:eligible.length,excluded,blocked,
      symbol:[...symbols][0],source:[...sources][0],point:[...points][0],
      bins:blocked||!eligible.length?null:bins};
  }
  function winnerPaths(closed,paths,lossOrder,metric='amount'){
    const winners=new Map(closed.filter(x=>x.cash>0).map(x=>[x.pid,x]));
    // Keep the model's pre-rounding order. Never rank an unknown loss as zero.
    const ranked=[],remaining=new Set(winners.keys());
    for(const pid of lossOrder){
      if(!remaining.has(pid))continue;
      const path=paths[pid];
      if(!path?.summary||path.reason||path.final!==winners.get(pid).cash||
         !Number.isSafeInteger(path.loss)||path.loss<0)continue;
      remaining.delete(pid);
      ranked.push(pid);
    }
    if(metric==='loss'||metric==='longest'){
      // Stable ties retain the precise pre-rounding order supplied by the model.
      ranked.sort((a,b)=>paths[b].summary[metric]-paths[a].summary[metric]);
    }
    return {winners,ranked,omitted:Array.from(remaining,pid=>winners.get(pid))};
  }
  return {edges,bucket,report,exitReason,closedGroups,winnerPaths};
})();
if(typeof module!=='undefined')module.exports=HistoryExcursions;
