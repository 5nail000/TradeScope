/* Synthetic quote paths. Indices in instrument points, money in account cents. */
const Risk = (() => {
  function summarize(d,ticks,pointCents,entry) {
    if (!['BUY','SELL'].includes(d.side)||!Number.isSafeInteger(entry)||!Number.isSafeInteger(pointCents)||pointCents<=0)
      throw Error('invalid_contract');
    let peak=0, drop=0, loss=0, mae=0, mfe=0, previous=d.opened, complete=!!ticks.length;
    const points=[];
    let low=null,high=null;
    const record=value=>{
      peak=Math.max(peak,value); drop=Math.max(drop,peak-value); loss=Math.max(loss,-value);
    };
    for (const tick of ticks) {
      if (tick.time<previous || tick.time>d.time) throw Error('tick_order');
      previous=tick.time;
      if (!Number.isFinite(tick.bid)||!Number.isFinite(tick.ask)||tick.bid<=0||tick.ask<tick.bid) {
        complete=false;
        points.push({...tick,net:null});
        continue;
      }
      // In this fixture, 60 subunits exactly represent every fill (5, 10, 20, 30).
      const units=Math.round((d.side==='BUY'?tick.bid-entry:entry-tick.ask)*60);
      const move=units/60;
      const net=Math.sign(units)*Math.round(Math.abs(units)*pointCents/60);
      const point={...tick,move,net};
      if(-move>mae) {mae=-move;low=point;}
      if(move>mfe) {mfe=move;high=point;}
      record(net);
      points.push(point);
    }
    const last=d.cash==null ? points.at(-1)?.net ?? null : d.cash;
    if (last!=null) record(last);
    return {deal:d.id,entry,pointCents,quote:d.side==='BUY'?'Bid':'Ask',points,complete,last,low,high,
      observed:points.some(p=>p.net!=null)?{mae,mfe}:null,
      mae:complete?mae:null,mfe:complete?mfe:null,loss:complete?loss:null,drop:complete?drop:null};
  }
  function example() {
    const ticks=[[1,10000,10002],[5000,9698,9700],[7250,9990,10010],[7250,9990,10050],[10000,9878,9880]]
      .map(([time,bid,ask])=>({time,bid,ask}));
    return summarize({side:'SELL',opened:0,time:10001,cash:12000},ticks,100,10000);
  }
  function samples(d) {
    const n=Number(d.id.slice(1));
    const scale=d.volume;
    const first=100000;
    const last=d.cash==null?-2400:Math.round(d.gross/scale);
    const depth=d.cash==null?3600:d.ea==='Range Trader'?1000+n%700:
      d.strategy==='grid'?650+n%480:d.ea==='Gold Scalper'?35+n%70:80+n%260;
    const moves=[-2,Math.round(last*.15),-depth,Math.round(-depth*.6),65+n%170,
                 Math.round(last*.9),last];
    const ticks=moves.map((move,i)=>{
      const time=d.opened+Math.round((d.time-d.opened)*(i+1)/(d.cash==null?7:8));
      const bid=d.side==='BUY'?first+move:first-move-2;
      if (d.kind==='gap' && i===2) return {time,bid:null,ask:null};
      return {time,bid,ask:bid+2};
    });
    return ticks.map((q,i)=>({...q,id:d.id+'·T'+(i+1),source:'demo'}));
  }
  // One synthetic feed per account and instrument, built before applying any UI filters.
  const indexes=new WeakMap();
  const key=d=>JSON.stringify([d.account,d.symbol]);
  const orderKey=(account,id)=>JSON.stringify([account,id]);
  const ordered=(a,b)=>a.time-b.time || (a.id<b.id?-1:a.id>b.id?1:0);
  function index(data) {
    if(indexes.has(data)) return indexes.get(data);
    const orders=new Map(data.orders.map(o=>[orderKey(o.account,o.id),o]));
    const streams=new Map(), paths=new WeakMap();
    const execution=typeof module==='undefined'?Execution:require('./execution.js');
    for(const d of data.deals) {
      const k=key(d);
      if(!streams.has(k)) streams.set(k,[]);
      const stream=streams.get(k);
      stream.push(...samples(d));
      const {quote}=execution.metrics(d,orders.get(orderKey(d.account,d.order)));
      if(quote) stream.push(quote);
    }
    for(const stream of streams.values()) stream.sort(ordered);
    const book={streams,paths};
    if(Object.isFrozen(data)) indexes.set(data,book);
    return book;
  }
  function path(data,d) {
    const {streams,paths}=index(data);
    if(paths.has(d)) return paths.get(d);
    const stream=streams.get(key(d))??[];
    let lo=0,hi=stream.length;
    while(lo<hi) {
      const mid=(lo+hi)>>1;
      if(stream[mid].time<=d.opened) lo=mid+1;
      else hi=mid;
    }
    // Same-ms fills have no witnessed ordering. An open mark includes its cutoff.
    const ticks=[];
    for(let i=lo;i<stream.length && (d.cash==null?stream[i].time<=d.time:stream[i].time<d.time);i++)
      ticks.push(stream[i]);
    if(d.cash==null) {
      ticks.push(...samples(d));
      ticks.sort(ordered);
    }
    const risk=summarize(d,ticks,d.volume,100000);
    if(Object.isFrozen(d)) paths.set(d,risk);
    return risk;
  }
  function active(data,filter,cut) {
    const out=[];
    for(const account of ['Lab A','Lab B']) {
      if(account!==filter.account) continue;
      const opened=cut-4*3600000;
      const pool=data.deals.filter(r=>r.time<opened && r.account===account &&
        r.ea==='Range Trader' && r.side==='BUY' && r.volume===10 && r.kind==='normal');
      // Prefer a fixed size and direction. Keep fallback comparisons within a witnessed stratum.
      const source=pool.at(-1) ?? data.deals.find(r=>r.time<opened && r.account===account && r.ea==='Range Trader');
      if(!source || (filter.groups.length && !source.groups.some(g=>filter.groups.includes(g))) ||
          ['ea','symbol','version','config','magic','strategy','side'].some(k=>filter[k]!=null && source[k]!==filter[k])) continue;
      const history=data.deals.filter(r=>r.time<opened && r.account===account && r.ea===source.ea &&
        r.side===source.side && r.volume===source.volume && r.version===source.version && r.config===source.config)
        .map(r=>path(data,r).mae).filter(x=>x!=null).sort((a,b)=>a-b);
      const current={account,id:'P0',ea:source.ea,symbol:source.symbol,side:source.side,volume:source.volume,
        opened,time:cut,cash:null};
      out.push({...current,risk:path(data,current),p95:history[Math.ceil(history.length*.95)-1]??null,n:history.length});
    }
    return out;
  }
  return {summarize,path,example,active};
})();
if(typeof module!=='undefined') module.exports=Risk;
