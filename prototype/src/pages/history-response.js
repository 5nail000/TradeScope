/* Fixed synthetic TEST-LAT-001 entries. Origin clocks are never subtracted from one another. */
function responseTime(value){
  return value==null?'N/A':num(value)+t(' мс',' ms');
}
function traceFields(id){
  const c=H.responseLab.orders[id]?.[state.traceMode];
  if(!c)return '<small>'+t('Для выхода границ вызова нет.','No call boundaries for this exit.')+'</small>';
  const reason=c.response.state==='unlinked'?t('Другой запрос','Different request'):
    c.response.state==='conflict'?t('Конфликт · ответ раньше отправки','Conflict · reply precedes send'):
    c.response.ms==null?t('Нет границ запроса','Missing request boundaries'):
    t('Отправитель A · S1 · ','Sender A · S1 · ')+c.mode;
  return `<div class="trace-fields">
    <small>${reason}</small>
    ${pair(t('Возврат вызова','Call return'),responseTime(c.call.ms))}
    ${pair(t('Ответ на запрос','Request to reply'),responseTime(c.response.ms))}
  </div>`;
}

function responseReport(){
  const lab=H.responseLab;
  const evidence=Object.entries(lab.orders).map(([id,cases])=>({id,c:cases[state.traceMode]}));
  const share=field=>{
    const eligible=evidence.filter(({c})=>c[field].at_least_1000!=null);
    return eligible.length?eligible.filter(({c})=>c[field].at_least_1000).length+' / '+eligible.length:'N/A';
  };
  const card=({id,c})=>{
    const order=shiftOrders.get(id);
    const bar=(label,ms)=>`<div class="trace-bar"><span>${label}</span><b>${responseTime(ms)}</b></div>
      <div class="meter" aria-hidden="true"><i class="${ms>=1000?'warn':'normal'}" style="width:${100*(ms||0)/1100}%"></i></div>`;
    return `<article class="card trace-entry" data-ticket="${id}">
      <div class="heading"><h2>${esc(order.sym)} · BUY #${id}</h2>
        <button class="rowOpen" data-k="position" data-v="${esc(order.pid)}" data-order="${id}">${t('Ордер','Order')} ${icon('arrow')}</button></div>
      ${bar(t('Регистрация → сделка','Setup → fill'),c.history.ms)}
      ${bar(t('Запрос → ответ','Request → reply'),c.response.ms)}
      ${traceFields(id)}
      <small>MT5 · ${esc(order.setup)} · setup-fill-v1</small>
    </article>`;
  };
  const ping=lab.ping[state.readCase];
  const delivered=state.readCase==='stale',other=state.readCase==='other';
  return `<section class="card response-report">
    <div class="heading"><h2>${t('Как долго ждал советник?','How long did the EA wait?')}</h2><small>DEMO · TEST-LAT-001</small></div>
    <p>${t('Два рыночных входа. Сначала доступна только история MT5. Выберите данные отправителя, чтобы проверить длительность ответа.',
      'Two market entries. Start with MT5 history alone. Select sender evidence to check response time.')}</p>
    <div class="report-tabs">${tabs('traceMode',[['history',t('Только история','History only')],['sync',t('Синхронно','Synchronous')],
      ['async_call',t('Асинхронно','Asynchronous')],['unrelated',t('Чужой ответ','Unrelated reply')],['conflict',t('Конфликт','Conflict')]])}</div>
    <div class="trace-summary" role="status">
      <b>${t('От 1 с по истории','History ≥ 1 s')} · ${share('history')}</b>
      <b>${t('Ответ от 1 с','Reply ≥ 1 s')} · ${share('response')}</b>
    </div>
    <small>${t('Разные шкалы времени. Момент до регистрации и причина задержки неизвестны. Возврат асинхронного вызова может предшествовать ответу.',
      'Separate clocks. Delay before setup and its cause are unknown. An asynchronous call may return before the reply.')}</small>
  </section>
  <div class="split response-orders">${evidence.map(card).join('')}</div>
  <section class="card trace-ping">
    <div class="heading"><h2>${t('Чтения пинга','Ping readings')}</h2><small>${other?'B':'A'} · S1 · TERMINAL_PING_LAST</small></div>
    <div class="report-tabs">${tabs('readCase',[['recent',t('A · сразу','A · immediate')],['stale',t('A · доставка 2 с','A · 2 s delivery')],['other',t('B · без чтений','B · no readings')]])}</div>
    ${pair(t('Чтения','Readings'),num(ping.reads))}
    ${pair(t('Последнее сырое значение','Last raw value'),ping.last_raw_us==null?'N/A':num(ping.last_raw_us)+t(' мкс',' µs'))}
    ${pair(t('Давность чтения','Reading age'),responseTime(ping.read_age_us==null?null:ping.read_age_us/1000))}
    ${pair(t('Актуальное показание','Current reading'),responseTime(ping.last_read_ms))}
    ${pair(t('Доставка аналитики','Analytics delivery'),responseTime(other?null:delivered?2000:0))}
    ${pair(t('Число и возраст сетевых проб','Network probe count and age'),'N/A')}
    <small>${delivered?t('Чтение устарело. ','Stale reading. '):''}${t('Учебный предел давности 500 мс. У терминалов раздельные чтения. Пинг не вычитается из времени исполнения.',
      'Synthetic freshness limit 500 ms. Terminals have separate readings. Ping is never subtracted from execution time.')}</small>
  </section>`;
}
