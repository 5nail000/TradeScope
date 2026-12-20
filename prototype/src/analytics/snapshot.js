/* End-of-day marks only. Before the final fixture day all positions are flat at midnight. */
const Snapshot=(()=>{
  function build(m,view,risk,day,end){
    const f=view.filter;
    if(f.end!==end || (f.end-f.start)%day) throw Error('unsupported_cut');
    const all=m.deals.filter(d=>d.account===f.account);
    if(all.some(d=>Math.floor((end-d.time-1)/day)!==Math.floor((end-d.opened-1)/day)))
      throw Error('missing_overnight_mark');
    const cash=rows=>rows.reduce((s,d)=>s+d.cash,0);
    const marks=open=>open.some(d=>d.risk.last==null)?null:open.reduce((s,d)=>s+d.risk.last,0);
    const active=risk.active(m,{account:f.account,groups:[]},end-1);
    const floating=marks(active),selected=marks(risk.active(m,f,end-1));
    let balance=1000000+cash(all.filter(d=>d.time<f.start));
    const start=balance,points=[{time:f.start,balance,equity:balance}];
    for(let ms=f.start+day;ms<=end;ms+=day){
      balance+=cash(all.filter(d=>ms-day<=d.time&&d.time<ms));
      const mark=ms===end?floating:0;
      points.push({time:ms-1,balance,equity:mark==null?null:balance+mark});
    }
    const equity=points.at(-1).equity;
    if(balance-start!==view.accountCash) throw Error('unreconciled_balance');
    return {start,balance,equity,floating,positions:active.length,points,
      change:equity==null?null:equity-start,selected,selectedChange:selected==null?null:view.cash+selected};
  }
  return {build};
})();
if(typeof module!=='undefined') module.exports=Snapshot;
