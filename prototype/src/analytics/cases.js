/* Small independent teaching controls for mechanisms outside the main ledger. */
const Cases=(()=>{
  function partial(mode) {
    const rows=[{size:40,price:10000,ms:20}];
    if(mode==='filled') rows.push({size:60,price:10010,ms:80});
    const filled=rows.reduce((s,x)=>s+x.size,0);
    const cancelled=mode==='cancel'?60:0;
    return {rows,filled,cancelled,missing:100-filled-cancelled,first:mode==='gap'?null:20,
      full:filled===100?80:null,span:filled===100?60:null,
      vwap:filled+cancelled===100?rows.reduce((s,x)=>s+x.size*x.price,0)/filled:null};
  }
  function stop(wide) {
    const bid=9990,ask=wide?10050:10002,sl=10040;
    return {bid,ask,sl,spread:ask-bid,eligible:ask>=sl};
  }
  function transfer(step) {
    const sent=new Set([1,2,3]);
    const queue=step==='lost'?[]:[1,2,3,4,5,6];
    return {loaded:queue.length,known:sent.size,waiting:queue.filter(x=>!sent.has(x)),
      unresolved:queue.length?0:3};
  }
  function ledger(revised){
    const days=revised?[-100,100]:[1900,0];
    return {days,net:days[0]+days[1]};
  }
  function exchange(rate){
    if(rate==null || rate<=0) return null;
    return Math.round(-5000*100/rate);
  }
  function autumn(withOffset) {
    return withOffset?(2*3600000+510-2*3600000)-(3*3600000-490-3*3600000):null;
  }
  function disconnected(online) {
    return {attempted:6,observed:online?6:3,history:6,unknown:online?0:3};
  }
  return {partial,stop,transfer,ledger,exchange,autumn,disconnected};
})();
if(typeof module!=='undefined') module.exports=Cases;
