/* Synthetic OTC stops. Only linked estimates, never server activation times. */
function stopName(r){
  return r.kind==='BUY_STOP'?'Buy Stop · Ask':'Sell Stop · Bid';
}
function stopState(r){
  if(r.state==='estimated')return r.jump?t('Перескок','Jump'):t('Касание','Touch');
  return ({
    gap:t('Пропуск котировок','Quote gap'),
    no_baseline:t('Нет предыдущей цены по эту сторону уровня','No prior quote on the initial side'),
    unknown_level:t('История уровня неполна','Incomplete level history'),
    unlinked:t('Связь с источником не подтверждена','Source link unverified'),
    no_crossing:t('Переход не наблюдался','No crossing observed'),
    ambiguous_boundary:t('Неизвестен порядок событий','Unknown event sequence'),
    disputed_history:t('Противоречие в истории тиков','Conflicting tick history'),
    revision_after_crossing:t('Уровень изменён после подхода','Level revised after crossing')
  })[r.state]||t('Недостаточно подтверждений','Insufficient evidence');
}
function stopOverview(from,until){
  const {scope,ea,sym,selected}=state;
  const match=HistoryTools.matcher(directory.groups,selected,openedOn);
  const entries=HistoryOrders.select(orders,from,until,{scope,ea,sym,selected},match)
    .included.filter(o=>H.stops[o.id]);
  if(!entries.length)return '';
  const available=entries.filter(o=>H.stops[o.id].delay!=null).length;
  const row=o=>{
    const r=H.stops[o.id];
    return `<button data-k="position" data-order="${esc(o.id)}" data-v="${esc(o.pid)}">
      <span><b>${stopName(r)} #${esc(o.id)}</b><small>${esc(o.sym)} · ${esc(owner(o.ea))}</small></span>
      <span>${stopState(r)}</span>
      <b>${r.delay==null?'N/A':num(r.delay)+t(' мс',' ms')}</b>${icon('arrow')}</button>`;
  };
  return `<section class="card stops">
    <div class="heading"><h2>${t('Пробой уровня · до первой сделки','Stop crossing to first fill')}</h2>
      <b>${t('Оценено','Estimated')} · ${num(available)} / ${num(entries.length)}</b></div>
    <small>${t('По дате постановки. От первой подходящей котировки. Время ожидания уровня и рыночные ордера исключены.',
      'By placement date, measured from the first qualifying quote. Excludes waiting time and market orders.')}</small>
    ${entries.map(row).join('')}
    <small>stop-observed-v1 · ${t('Внутренний момент активации неизвестен.','Server activation time unknown.')}</small></section>`;
}
function stopDetail(r){
  const value=v=>v==null?'N/A':esc(en?v:v.replace('.',','));
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const quote=r.kind==='BUY_STOP'?2:1;
  const stampLabel=v=>v?esc(v):'N/A';
  return `<section class="stop-detail">
    <h3>${stopName(r)} · ${stopState(r)}</h3>
    <small>${esc(r.source)} · stop-observed-v1 · MT5</small>
    ${pair(t('Постановка','Placed'),stampLabel(r.setup))}
    ${r.levels.map(([revision,time,price])=>pair(t('Уровень','Level')+' v'+revision+' · '+stampLabel(time.slice(11)),value(price))).join('')}
    ${pair(t('До подхода к уровню','Wait for crossing'),ms(r.waiting))}
    ${pair(t('Подход по котировке','Observed crossing'),stampLabel(r.trigger))}
    ${pair(t('Первая сделка','First fill')+' #'+esc(r.deal),stampLabel(r.fill)+' · '+value(r.price))}
    ${pair(t('Оценка от подхода','Estimated from crossing'),ms(r.delay))}
    <small>${t('Внутренний момент активации неизвестен. Этот интервал не входит в рыночные задержки.',
      'Server activation time unknown. This interval is excluded from market latency.')}</small>
    <div class="stop-ticks">
      <div><span>MT5</span><span>Bid</span><span>Ask</span></div>
      ${r.ticks.map(q=>`<div class="${q[0]===r.trigger?'matched':''}"><span>${stampLabel(q[0].slice(11))}</span>
        ${[1,2].map(i=>`<span class="${i===quote?'stop-side':''}">${value(q[i])}</span>`).join('')}</div>`).join('')}
    </div>
  </section>`;
}
