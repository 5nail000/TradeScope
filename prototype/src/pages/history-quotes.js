/* HISTORY-10. Decimal strings come from Python. Display only, no monetary adjustments. */
function quotePrice(value,signed=false){
  if(value==null)return 'N/A';
  const raw=esc(value).replace('-', '−');
  return (signed&&Number(value)>0?'+':'')+(en?raw:raw.replace('.',','));
}

function quoteReasons(){
  return {missing:t('Нет котировок','No quotes'),future:t('Только будущие котировки','Only future quotes'),
    stale:t('Котировка устарела','Stale quote'),gap:t('Пропуск в потоке','Feed gap'),
    ambiguous:t('Порядок не подтверждён','Unconfirmed sequence'),invalid:t('Некорректная пара','Invalid pair')};
}

function quoteEvents(report){
  const basis=report.side==='BUY'?'ask':'bid', reasons=quoteReasons();
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const at=s=>s?esc(s.slice(11)):'N/A';
  const price=(q,k)=>`<div class="${k===basis?'basis':''}"><small>${k==='ask'?'Ask':'Bid'}</small><b>${quotePrice(q[k])}</b></div>`;
  return `<div class="quote-events">${report.events.map((q,i)=>`<section class="quote-event" data-state="${q.state}">
    <div class="heading"><b>${i?t('Сделка','Deal')+' #'+q.ticket:t('Регистрация','Setup')}</b>
      <small>+${ms(stamp(q.event)-stamp(report.events[0].event))}</small></div>
    <div class="quote-clock">${at(q.event)} MT5</div>
    <div class="quote-pair">${price(q,'bid')}${price(q,'ask')}</div>
    ${q.state==='ok'?'':`<div class="warn">N/A · ${reasons[q.state]}</div>`}
    ${pair(t('Спред','Spread'),quotePrice(q.spread))}
    ${pair(t('Время котировки','Quote time'),at(q.quote_time))}
    ${pair(t('Возраст','Age'),ms(q.age_ms))}
    ${i?pair(t('Лоты × цена','Lots × price'),quotePrice(q.volume)+' × '+quotePrice(q.price))+
      pair(t('Отклонение от ','Deviation from ')+(basis==='ask'?'Ask':'Bid'),
        `<span class="${tone(-Number(q.adverse))}">${quotePrice(q.adverse,true)}</span>`):''}
  </section>`).join('')}</div>`;
}

function quoteDetail(id,reports,open=false){
  const report=reports[id];
  if(!report)return '';
  return `<details class="quote-detail" ${open?'open':''}><summary>${t('Котировки','Quotes')} · ${report.side} · VWAP ${quotePrice(report.vwap)}</summary>
    ${hasSpreads?spreadDetail(id):''}
    <small>${esc(report.source)} · ${esc(report.method)} · ${t('до','up to')} ${H.maxAgeMs} ${t('мс','ms')}</small>
    ${quoteEvents(report)}</details>`;
}

function quoteReport(){
  const id=state.quoteId,r=H.quotes[id], side=r.side==='BUY'?'Ask':'Bid';
  const choices=Object.entries(H.quotes).map(([key,row])=>[key,'#'+key+' · '+row.side]);
  const valid=r.events.filter(q=>q.state==='ok').length;
  const metric=(label,value,info,signed=false)=>`<div class="card metric"><span>${label}</span>
      <strong class="${signed?tone(-Number(value)):''}">${quotePrice(value,signed)}</strong><small>${info}</small></div>`;
  const incomplete=t('Нет всех нужных котировок','Missing required quotes');
  return `<section class="card quote-report">
    <div class="heading"><h2>${t('Котировки перед событием','Pre-event quotes')}</h2>
      <button class="filter" data-k="position" data-v="${r.pid}" data-order="${id}">${t('Позиция','Position')} #${r.pid} ${icon('arrow')}</button>
    </div>
    <div class="report-tabs">${tabs('quoteId',choices)}</div>
    <div class="heading"><b>${esc(r.symbol)} · ${displayDate(r.events[0].event.slice(0,10))} · ${esc(r.source)}</b>
      <small>${t('Пригодные пары','Usable pairs')} · ${valid}/${r.events.length}</small></div>
    ${quoteEvents(r)}
    <p>${t('Сторона исполнения','Execution side')} · ${r.side} → ${side}. ${t('Учебный предел возраста','Synthetic age limit')} · ${H.maxAgeMs} ${t('мс','ms')}.
      ${t('При одинаковом времени нужен подтверждённый порядок событий.','Equal timestamps require confirmed event ordering.')}</p>
  </section>
  <div class="metrics quote-metrics">
    ${metric('VWAP',r.vwap,t('По исполненным лотам','Volume-weighted fill price'))}
    ${metric(t('Движение ','Movement of ')+side,r.movement,r.movement==null?incomplete:t('От регистрации до сделок','From setup to fills'),true)}
    ${metric(t('Отклонение от ','Deviation from ')+side,r.residual,r.residual==null?incomplete:t('По объёму каждой сделки','Weighted by fill volume'),true)}
    ${metric(t('От цены запроса','Vs. request price'),r.adverse,t('Цена запроса неизвестна','Request price unknown'),true)}
  </div>
  <section class="card quote-method"><b>${esc(r.method)} · vwap-v1</b>
    <p>${t('Плюс означает ухудшение, минус — улучшение. Все величины в единицах цены. Для каждой сделки берём последнюю допустимую пару Bid/Ask из одного источника. Спред и отклонения повторно из результата не вычитаются.',
      'Positive means worse, negative means better. All values use price units. Each fill uses the latest eligible Bid/Ask pair from one source. Spread and deviations are not deducted again from P/L.')}</p>
  </section>`;
}
