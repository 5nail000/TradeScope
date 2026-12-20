/* Dialog 020. Synthetic single-fill exits. Use the actual execution side. */
const Execution = (() => {
  function compare(side,price,at,quote,maxAge) {
    if (!['SELL','BUY'].includes(side) || !Number.isFinite(price) || price<=0 || !Number.isFinite(maxAge) || maxAge<0)
      throw Error('invalid_fill');
    const basis=side==='BUY'?'Ask':'Bid';
    const reason=!quote || !Number.isSafeInteger(at) || !Number.isSafeInteger(quote.time)?'missing':
      quote.time>at?'future':at-quote.time>maxAge?'stale':
      !Number.isFinite(quote.bid)||!Number.isFinite(quote.ask)||quote.bid<=0||quote.ask<quote.bid?'invalid':null;
    const reference=reason?null:side==='BUY'?quote.ask:quote.bid;
    return {basis,reference,reason,spread:reason?null:quote.ask-quote.bid,
       adverse:reason?null:Math.round((side==='BUY'?price-reference:reference-price)*1000)/1000};
  }
  // Reuse the same reference event throughout a frozen snapshot.
  const cache=new WeakMap();
  function metrics(d,order) {
    const saved=cache.get(d);
    if(saved && saved.order===order) return saved.value;
    const exit=d.side==='BUY'?'SELL':'BUY';
    const seq=Number(d.id.slice(1));
    // Price indices, not market prices. One point costs volume hundredths in cents.
    const fill=100000+(d.side==='BUY'?1:-1)*d.gross/d.volume;
    const registered=order?.registered;
    const elapsed=Number.isSafeInteger(registered) && d.time>=registered ? d.time-registered : null;
    const spread=d.kind==='rollover'?86:d.kind==='shift' && d.window===2?18:12;
    const slip=d.kind==='shift'?[1,8,11][d.window]:d.ea==='Breakout Pro'?15:seq%9-3;
    const bid=exit==='BUY'?fill-slip-spread:fill+slip;
    const quote=elapsed==null?null:Object.freeze({time:registered-1,bid,ask:bid+spread,
      source:'demo',id:d.id+'·Q',referenceFor:d.id});
    const value={id:d.id,quote,exit,fill,elapsed,registered,ping:order?.ping??null,
      ...compare(exit,fill,registered,quote,250)};
    if(Object.isFrozen(d) && Object.isFrozen(order)) cache.set(d,{order,value:Object.freeze(value)});
    return value;
  }
  const {summary,bucket,distribution}=typeof module==='undefined'?Intervals:require('./intervals.js');
  function windows(rows,lookup) {
    const eligible=rows.filter(d=>d.kind==='shift').sort((a,b)=>a.time-b.time);
    const strata=new Set(eligible.map(d=>JSON.stringify([d.account,d.ea,d.symbol,d.side,d.volume,d.version,d.config])));
    if (strata.size!==1 || eligible.length!==60 || new Set(eligible.map(d=>d.order)).size!==60) return null;
    const measurements=eligible.map(d=>metrics(d,lookup(d)));
    if (measurements.some((x,i)=>x.elapsed==null || eligible[i].window!==Math.floor(i/20)
        || (i>0 && x.registered<=measurements[i-1].registered))) return null;
    const groups=[0,1,2].map(i=>{
      const part=measurements.slice(i*20,i*20+20);
      return {i,first:part[0].registered,last:part[19].registered,
        ...summary(part.map(r=>r.elapsed)),spread:summary(part.map(r=>r.spread)).p50,
        slip:summary(part.map(r=>r.adverse)).p50,ping:summary(part.map(r=>r.ping)).p50};
    });
    return {groups,shift:groups.slice(1).every(x=>x.p50-groups[0].p50>=500)};
  }
  return {compare,metrics,summary,windows,bucket,distribution};
})();
if(typeof module!=='undefined') module.exports=Execution;
