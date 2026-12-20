/* SHARE-01. The report is built from a whitelist, never from dashboard markup. */
const Report=(()=>{
  function project(rows,profile,history=[],hasGap=d=>d.kind==='gap') {
    if (!['detail','broad'].includes(profile) || !rows.length || new Set(rows.map(r=>r.account)).size!==1 ||
        new Set(rows.map(r=>r.id)).size!==rows.length) throw Error('invalid_scope');
    const net=rows.reduce((s,d)=>s+d.cash,0);
    const keys=rows.map(d=>JSON.stringify([d.account,d.id]));
    const combinations=new Map();
    for(const d of rows){
      const k=JSON.stringify([Math.floor(d.time/60000),d.symbol,d.volume]);
      combinations.set(k,(combinations.get(k)||0)+1);
    }
    const previous=new Set(history);
    const overlap=keys.filter(k=>previous.has(k)).length;
    const risks={unique:[...combinations.values()].filter(n=>n===1).length,overlap};
    if(profile==='broad'){
      const low=Math.floor(net/50000)*50000, count=Math.floor(rows.length/5)*5;
      return {risks,keys,blocked:count<5||overlap>0,public:{profile,count,low}};
    }
    const names=new Map();
    const records=rows.map(d=>{
      if(!names.has(d.ea)) names.set(d.ea,'EA '+(names.size+1));
      return {alias:names.get(d.ea),time:d.time,symbol:d.symbol,side:d.side,
        size:d.volume,net:d.cash,partial:hasGap(d)};
    });
    return {risks,keys,blocked:false,public:{profile,net,records}};
  }
  function html(review,lang,start,end){
    if(review.blocked) throw Error('blocked');
    const d=review.public;
    const text=(ru,en)=>lang==='ru'?ru:en;
    const fmt=n=>(n/100).toFixed(2);
    const stamp=ms=>new Date(ms).toISOString().slice(0,16).replace('T',' ');
    const safe=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    let body;
    if(d.profile==='detail'){
      const path=[0];
      for (const r of d.records) path.push(path.at(-1)+r.net);
      const high=Math.max(...path),low=Math.min(...path);
      const y=v=>Math.round(10+130*(high-v)/Math.max(1,high-low));
      const line='M0 '+y(0)+path.slice(1).map((v,i)=>'H'+Math.round(780*(i+1)/d.records.length)+'V'+y(v)).join('');
      body=`<p>${stamp(start)} – ${stamp(end-1)} UTC · ${text('Закрытые выходы по выбранным фильтрам','Filtered closed exits')}</p>
      <h2>${fmt(d.net)} USD · ${d.records.length} ${text('операций','transactions')}</h2>
      <p>${text('Накопленный итог по номеру операции','Cumulative result by transaction number')} · USD · ${fmt(low)} … ${fmt(high)}</p>
      <svg viewBox="0 0 780 150" width="100%" role="img" aria-label="${text('Накопленный итог','Cumulative result')}">
        <path d="M0 ${y(0)}H780" stroke="#7186a1" stroke-dasharray="6 4"/>
        <path d="${line}" stroke="#55dbb6" fill="none" stroke-width="2"/>
      </svg>
      <p>${text('Итог включает комиссию. Звёздочка означает неполное покрытие. Время, объём и инструмент могут раскрыть сделку.','Net includes commission. An asterisk marks incomplete coverage. Time, size and asset may identify a trade.')}</p>
      <div><table><thead><tr><th>UTC</th><th>EA</th><th>${text('Символ','Symbol')}</th><th>${text('Позиция','Position')}</th><th>${text('Лоты','Lots')}</th><th>USD</th></tr></thead>
      <tbody>${d.records.map(r=>`<tr><td>${stamp(r.time)}</td><td>${r.alias}</td><td>${safe(r.symbol)}</td><td>${safe(r.side)}</td><td>${fmt(r.size)}</td><td>${fmt(r.net)}${r.partial?' *':''}</td></tr>`).join('')}</tbody></table></div>`;
    } else {
      body=`<h2>${d.count}–${d.count+4} ${text('операций','transactions')}</h2>
      <h2>[${fmt(d.low)}, ${fmt(d.low+50000)}) USD</h2>
      <p>${text('Итог закрытий с комиссией, верхняя граница суммы исключена. Обобщение не гарантирует анонимности.','Closed net including commission, upper amount excluded. Aggregation cannot guarantee anonymity.')}</p>`;
    }
    return `<!doctype html><html lang="${lang==='ru'?'ru':'en'}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
    <title>TradeScope · DEMO</title><style>body{background:#0d1421;color:#e6edf7;font:16px/1.6 system-ui;max-width:980px;margin:4vh auto;padding:16px}b,h2{color:#55dbb6}h1{font-size:26px}p{color:#afc0d8}div{overflow:auto}table{width:100%;border-spacing:0;font-variant-numeric:tabular-nums}td,th{padding:10px;text-align:right;border-bottom:1px solid #26354b;white-space:nowrap}td:first-child,th:first-child{text-align:left}</style>
    <b>TradeScope · DEMO / SYNTHETIC DATA</b><h1>${text('Снимок выбора','Selection snapshot')}</h1>${body}</html>`;
  }
  return {project,html};
})();
if(typeof module!=='undefined') module.exports=Report;
