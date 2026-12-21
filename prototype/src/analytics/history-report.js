/* HISTORY-31. Only the filtered synthetic view crosses this boundary. No dashboard HTML. */
const HistoryReport=(()=>{
  function project({selection,start,end,cutoff,scope,magic,symbol,groups,quotes,timing,quoteStatus,swapIssues}){
    const money=v=>v===null||Number.isSafeInteger(v);
    const date=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\d$/.test(v)&&new Date(v).toISOString().slice(0,10)===v;
    const time=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}$/.test(v)&&date(v.slice(0,10))&&
      new Date(v.replace(' ','T')+'Z').toISOString()===v.replace(' ','T')+'Z';
    const require=ok=>{if(!ok)throw Error('Invalid report selection');};
    require(date(start)&&date(end)&&start<=end&&time(cutoff)&&end<=cutoff.slice(0,10));
    require(['ea','manual','all'].includes(scope)&&Number.isSafeInteger(groups)&&groups>=0&&selection.items.length);
    const positions=new Set(),deals=new Set(),owners=new Map(),assets=new Map();
    function alias(map,key){
      require(typeof key==='string'&&key.length>0);
      if(!map.has(key))map.set(key,map.size+1);
      return map.get(key);
    }
    const fields=['booked','before','after','change','value'];
    function totals(r){
      require(fields.every(k=>money(r[k]))&&Number.isSafeInteger(r.booked));
      const change=r.before==null||r.after==null?null:r.after-r.before;
      require(change===r.change&&r.value===(change==null?null:r.booked+change));
      return Object.fromEntries(fields.map(k=>[k,r[k]]));
    }
    const total=totals(selection);
    const rows=selection.items.map((p,i)=>{
      require(typeof p.pid==='string'&&p.pid.length&&!positions.has(p.pid));
      positions.add(p.pid);
      const entries=p.postings.map(d=>{
        require(typeof d.id==='string'&&d.id.length&&!deals.has(d.id)&&d.pid===p.pid&&d.sym===p.sym&&d.ea===p.ea);
        require(time(d.ts)&&d.ts.slice(0,10)>=start&&d.ts.slice(0,10)<=end&&d.ts<=cutoff&&Number.isSafeInteger(d.cash));
        deals.add(d.id);
        return {at:d.ts,cash:d.cash};
      });
      require(entries.reduce((s,d)=>s+d.cash,0)===p.booked);
      const status=quoteStatus?.get(p.pid);
      const check=!quoteStatus?.has(p.pid)?null:
        ['match','difference','historical','amount_match','amount_difference'].includes(status)?status:'unverified';
      const issue=swapIssues?.get(p.pid);
      const swap=check&&['swap_without_rollover','swap_schedule_missing','swap_schedule_conflict'].includes(issue)?issue:null;
      return {id:i+1,owner:p.ea==='manual'?null:alias(owners,p.ea),asset:alias(assets,p.sym),entries,check,swap,...totals(p)};
    });
    for(const k of fields){
      require(rows.every(p=>(p[k]===null)===(total[k]===null)));
      if(total[k]!==null)require(rows.reduce((s,p)=>s+p[k],0)===total[k]);
    }
    const count=x=>Number.isSafeInteger(x)&&x>=0;
    require(count(timing.n)&&count(timing.total)&&count(timing.registrations)&&
      timing.n<=timing.total&&timing.total<=timing.registrations);
    require(quotes===null||count(quotes.total)&&count(quotes.n)&&quotes.n<=quotes.total&&quotes.total<=rows.length);
    return {start,end,cutoff,scope,magic:!!magic,symbol:!!symbol,groups,total,rows,
      timing:{n:timing.n,total:timing.total,registrations:timing.registrations},
      quotes:quotes===null?null:{n:quotes.n,total:quotes.total}};
  }
  function render(input,en){
    const d=project(input),t=(ru,eng)=>en?eng:ru;
    const amount=x=>x==null?'N/A':(x>0?'+':x<0?'−':'')+(Math.abs(x)/100).toLocaleString(en?'en-US':'ru-RU',
      {minimumFractionDigits:2,maximumFractionDigits:2});
    const number=x=>`<b class="${x<0?'loss':x>0?'gain':''}">${amount(x)}</b>`;
    const scope={ea:t('Советники','Advisors'),manual:t('Вручную','Manual'),all:t('Весь счёт','Account')}[d.scope];
    const filters=[scope,d.magic?'Magic':null,d.symbol?t('Символ','Symbol'):null,
      d.groups?t('Группы','Groups')+' · '+d.groups:null].filter(Boolean).join(' / ');
    const labels=[['booked',t('Проведено','Booked')],['before',t('Плавающий на начало','Opening floating P/L')],
      ['after',t('Плавающий на конец','Closing floating P/L')],['change',t('Переоценка','Change')],
      ['value',t('Вклад от торговли','Trading contribution')]];
    const pair=(a,b)=>`<div class="line"><span>${a}</span>${b}</div>`;
    const ratio=r=>r?.total?String(r.n)+' / '+r.total:'N/A';
    const checks={match:t('Совпало','Matched'),difference:t('Расхождение','Mismatch'),
      amount_match:t('Сумма остатка совпала','Floating amount matched'),
      amount_difference:t('Сумма остатка отличается','Floating amount mismatch'),
      historical:t('Нет исторических котировок','No historical quotes'),unverified:t('Не сверено','Unverified')};
    const swapLabels={
      swap_without_rollover:t('Своп до смены отчётных суток','Swap recorded before the reporting day changed'),
      swap_schedule_missing:t('Нет разбивки по дням','Missing daily breakdown'),
      swap_schedule_conflict:t('Суммы начислений не сходятся','Accrual amounts do not reconcile')
    };
    const flagged=d.rows.filter(p=>p.swap);
    const scale=d.rows.reduce((max,p)=>Math.max(max,Math.abs(p.value??0)),1);
    const body=`<main class="report">
      <small>TradeScope · DEMO / SYNTHETIC DATA · USD</small>
      <h1>${t('Вклад от торговли','Trading contribution')}</h1>
      <p>${d.start} — ${d.end} · MT5<br>${t('Срез файла','File cutoff')} · ${d.cutoff} · LAB-UTC<br>
      ${t('Отбор','Filters')} · ${filters}</p>
      <section>${labels.map(([k,label])=>pair(label,number(d.total[k]))).join('')}</section>
      <p>${t('Вклад равен проводкам плюс изменение плавающего итога. Ввод и вывод исключены.',
        'Contribution equals bookings plus the change in floating P/L. Cash flows excluded.')} · period-value-v1</p>
      ${d.total.value==null?`<p>${t('N/A · Для вклада нужны обе границы периода.','N/A · Both boundary snapshots required.')}</p>`:''}
      <section><h2>${t('Качество данных','Data quality')}</h2>
      ${flagged.length?`<p class="swap-notice">${t('Проверьте своп','Check swap')} · ${flagged.map(p=>'P'+p.id).join(', ')}.
        ${t('Суммы снимка сохранены. Минимум по этим позициям недоступен.','Snapshot amounts retained. Position lows unavailable for these rows.')}</p>`:''}
      ${pair(t('MAE / MFE в пунктах · открытые','MAE / MFE in points · open'),ratio(d.quotes))}
      ${pair(t('Первое исполнение · рыночные','First fill · market'),ratio(d.timing))}
      ${pair(t('Вне прямых рыночных','Not direct market orders'),d.timing.registrations-d.timing.total)}
      <small>excursion-v2 · setup-fill-v1 · ${t('Без описи, котировок или подходящих объектов доля недоступна.',
        'No ratio without inventory, quotes or eligible observations.')}</small></section>
      <h2>${t('Позиции','Positions')} · ${d.rows.length}</h2>
      ${d.rows.map(p=>`<details><summary>P${p.id} · ${p.owner?'EA '+p.owner:t('Вручную','Manual')} · S${p.asset} ${number(p.value)}</summary>
        ${p.value==null?'':`<div class="bar"><i class="${p.value<0?'loss':'gain'}" style="width:${Math.abs(p.value)/scale*100}%"></i></div>`}
        ${p.check?pair(t('Сверка с тиком','Tick comparison'),checks[p.check]):''}
        ${p.swap?pair(t('Своп','Swap'),swapLabels[p.swap]):''}
        ${labels.map(([k,label])=>pair(label,number(p[k]))).join('')}
        <h3>${t('Проводки','Bookings')} · ${p.entries.length}</h3>
        ${p.entries.map(e=>pair(e.at,number(e.cash))).join('')}</details>`).join('')}
      <p>${t('Обозначения P, EA и S действуют только в этом файле. Точные суммы и время могут раскрыть операцию.',
        'P, EA and S labels apply only to this file. Exact amounts and times can identify a transaction.')}</p>
    </main>`;
    return documentFor(body,en);
  }
  function aggregate(input,en,prior){
    const d=project(input);
    const n=d.rows.reduce((sum,p)=>sum+p.entries.length,0);
    if(n<5)return {blocked:'small'};
    if(input.selection.items.some(p=>prior.has(p.pid)))return {blocked:'overlap'};
    const count=Math.floor(n/5)*5;
    const low=Math.floor(d.total.booked/50000)*500;
    const t=(ru,eng)=>en?eng:ru;
    return documentFor(`<main class="report">
      <small>TradeScope · DEMO / SYNTHETIC DATA · USD</small>
      <h1>${t('Обобщённая сводка','Aggregate summary')}</h1>
      <section>
        <div class="line"><span>${t('Операции','Transactions')}</span><b>${count}–${count+4}</b></div>
        <div class="line"><span>${t('Проведено','Booked')}</span><b>[${low}, ${low+500}) USD</b></div>
      </section>
      <p>${t('По выбранным торговым проводкам. Нижняя граница суммы включена, верхняя исключена.',
        'Selected trading bookings only. The lower amount is inclusive and the upper exclusive.')}</p>
      <p>${t('Без переоценки открытых позиций, вводов и выводов. Полнота истории за пределами выборки неизвестна.',
        'Excludes changes in floating P/L, deposits and withdrawals. Coverage outside the selection is unknown.')}</p>
    </main>`,en);
  }
  function documentFor(body,en){
    const html=`<!doctype html><html lang="${en?'en':'ru'}"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width,initial-scale=1">
      <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
      <title>TradeScope · DEMO · USD</title><style>
      body{margin:0;background:#0d1625;color:#e5efff;font:15px/1.5 system-ui}
      main{max-width:740px;margin:auto;padding:24px 14px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
      h1{font-size:25px}h2,h3{font-size:16px}p,small{color:#b1c6df}section,details{padding:14px;background:#152237;border:1px solid #2e405b;border-radius:12px;margin:10px 0}
      .line{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;border-top:1px solid #2e405b;padding:7px 0}
      section p{color:#ffcf87}
      summary{cursor:pointer}summary b{float:right}.gain{color:#55dbb6}.loss{color:#ff879d}.bar{height:5px;background:#26354b;margin:14px 0}.bar i{display:block;height:100%;background:currentColor}
      </style></head><body>${body}</body></html>`;
    return {body,html};
  }
  return {project,render,aggregate};
})();
if(typeof module!=='undefined')module.exports=HistoryReport;
