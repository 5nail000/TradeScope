/* One witnessed deployment change per synthetic advisor and account.
   Raw ledger fields version/config refer to the close instant. */
const Versions=(()=>{
  function timeline(data,account,ea,revision) {
    if(!['initial','revised'].includes(revision)) throw Error('invalid_revision');
    const rows=data.deals.filter(d=>d.account===account&&d.ea===ea).sort((a,b)=>a.time-b.time);
    const switchRow=rows.find(d=>d.version===2),prev=rows.find(d=>d.version===1);
    if(!prev || !switchRow) throw Error('missing_assignment');
    const changed=revision==='initial'?Math.floor((switchRow.opened+switchRow.time)/2):switchRow.opened;
    const items=rows.map(d=>{
      const entry=d.opened>=changed?switchRow:prev;
      const exit=d.time>=changed?switchRow:prev;
      if(d.version!==exit.version||d.config!==exit.config) throw Error('out_of_sync');
      return {id:d.id,position:d.position,opened:d.opened,closed:d.time,cash:d.cash,
        entry:entry.version,exit:exit.version,before:entry.config,after:exit.config,
        mixed:entry.version!==exit.version||entry.config!==exit.config};
    });
    return {account,ea,revision,changed,items,switchId:switchRow.id,original:prev.config,current:switchRow.config};
  }
  function select(timeline,role,version) {
    if(!['entry','exit','whole','mixed'].includes(role)||![1,2].includes(version)) throw Error('invalid_filter');
    const rows=timeline.items.filter(r=>role==='mixed'?r.mixed:role==='whole'?
      !r.mixed&&r.entry===version:r[role]===version);
    return {rows,net:rows.reduce((s,d)=>s+d.cash,0)};
  }
  return {timeline,select};
})();
if(typeof module!=='undefined') module.exports=Versions;
