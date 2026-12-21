/* HISTORY-29. Each count has its own cohort and clock. No blended quality score. */
// Training diagnostics have their own clock, independent of the ledger period and filters.
function sourceOverview(){
  const lab=H.monitoring,view=lab.cases[state.sourceCase];
  const age=v=>num(v)+t(' с',' s');
  const labels={
    ticks_fresh:t('Есть свежие котировки','Fresh quotes'),
    session_closed:t('Сессия закрыта','Session closed'),
    no_recent_quotes:t('Нет свежих котировок','No recent quotes'),
    broker_disconnected:t('Терминал сообщил об отключении','Terminal reported disconnection'),
    heartbeat_missing:t('Нет heartbeat · причина неизвестна','Missing heartbeat · cause unknown'),
    api_stale:t('API недоступен · снимок устарел','API unavailable · stale snapshot'),
    schedule_conflict:t('Свежий тик вне сессии · проверить календарь','Fresh tick outside session · check calendar')
  };
  const status=row=>`<b class="${['ticks_fresh','session_closed'].includes(row.status)?'':'warn'}">${labels[row.status]}</b>`;
  const schedule={active:t('открыта','open'),closed:t('закрыта','closed'),unknown:t('неизвестна','unknown')};
  function agent(a){
    const stale=!view.api||a.age>lab.heartbeatLimit;
    const connected=a.connected?t('На связи','Connected'):t('Отключён','Disconnected');
    const sync=a.reconciled?t('Ордера и сделки сверены','Orders and deals reconciled'):
      stale||!a.connected||a.pending?t('Нужна сверка','Reconciliation needed'):t('Нет новых сделок','No new trades');
    return `<article data-source="${a.name}"><h3>${t('Терминал','Terminal')} ${a.name} · ${a.version} · ${a.session}</h3>
      ${pair('Heartbeat',a.heartbeat.slice(11)+' · '+age(a.age))}
      ${pair(t('Соединение','Connection'),stale?'N/A':connected)}
      ${pair(t('Последнее подтверждение','Last acknowledgement'),a.lastAck.slice(11))}
      ${pair(t('Очередь, записей','Queued records'),stale?'N/A':num(a.pending))}
      ${pair(t('Ошибка передачи','Upload error'),stale?'N/A':a.error?t('Истекло время ожидания','Timeout'):t('Нет','None'))}
      ${pair(t('Новые сделки','New trades'),a.trades==null?'N/A':num(a.trades))}
      <p>${sync}</p>
      ${a.symbols.map(row=>`<div class="source-symbol">
        <span>${row.symbol} · ${t('сессия','session')} ${schedule[row.schedule]}</span>
        ${status(row)}<small>${t('Последний тик','Last tick')} · ${row.tick.slice(11)} · ${age(row.age)}</small></div>`).join('')}
      ${a.gaps.map(g=>`<p class="warn">${t('Пропуск тиков','Tick gap')} · ${g.symbol} · ${g.start.slice(11)} →
        ${g.end?g.end.slice(11):t('конец неизвестен','end unknown')}. ${t('Путь цены неполный.','Price path incomplete.')}</p>`).join('')}
    </article>`;
  }
  return `<details class="card source-monitor" ${state.sourceOpen?'open':''}>
    <summary>${t('Состояние источников','Source status')} · DEMO · A / LAB-FX · ${status(view.agents[0].symbols[0])}</summary>
    <p>${t('Учебные состояния после снимка счёта. Выбор не меняет историю и суммы.','Training states after the account snapshot. Selection leaves history and totals unchanged.')}</p>
    <div class="report-tabs">${tabs('sourceCase',[
      ['quiet',t('Без сделок','No trades')],['closed',t('Закрытая сессия','Closed session')],['quotes',t('Нет тиков','No ticks')],
      ['offline',t('Отключение','Disconnect')],['lost',t('Нет heartbeat','Missing heartbeat')],['stale',t('Нет API','No API')],
      ['queue',t('Очередь','Backlog')],['restored',t('После сверки','After reconciliation')],['conflict',t('Календарь','Calendar')]
    ])}</div>
    <p class="source-time ${view.api?'':'warn'}" role="status">LAB-UTC · ${lab.now} ·
      ${view.api?t('API доступен','API available'):labels.api_stale} · ${t('Последний срез','Last snapshot')} ${view.asOf} · ${age(view.age)}</p>
    <div class="source-grid">${view.agents.map(agent).join('')}</div>
    <small>${t('Учебные пределы давности','Synthetic age limits')} · heartbeat ${age(lab.heartbeatLimit)} · ${t('тик','tick')} ${age(lab.quoteLimit)}.
      ${t('Статус зависит от связи и расписания инструмента. Отсутствие сделок допустимо.','Status depends on connectivity and the symbol schedule. Having no trades is valid.')}</small>
  </details>`;
}

function fillQuoteOverview(postings){
  if(!H.fillQuotes)return '';
  const items=H.fillQuotes.items;
  const count=field=>!postings.length?'N/A':num(postings.filter(d=>items[d.id]?.[field]!=null).length)+' / '+num(postings.length);
  const reasons=quoteReasons();
  return `<details class="fill-quotes">
    <summary>${t('Котировки перед исполнением','Pre-fill quotes')} · ${t('в цене','in price')} ${count('adverse')} · ${t('в пунктах','in points')} ${count('points')}</summary>
    <small>${t('По дате сделки. Покупка сравнивается с Ask, продажа с Bid. Плюс означает ухудшение. Отклонения не вычитаются из результата.',
      'By fill date. Compare buys to Ask and sells to Bid. Positive means worse. Deviations are not deducted from returns.')}</small>
    ${postings.map(d=>{
      const q=items[d.id];
      const label=q?.state==='ok'?q.basis+' · '+quotePrice(q.adverse,true)+' · '+quotePrice(q.points,true)+t(' пт',' pt'):
        'N/A · '+(reasons[q?.state]||reasons.missing);
      return `<button data-k="fillQuote" data-v="${esc(d.pid)}" data-deal="${esc(d.id)}">
        <span>#${esc(d.id)} · ${esc(d.sym)} · ${side(d.side)}</span><b>${label} ${icon('arrow')}</b></button>`;
    }).join('')}
  </details>`;
}
function fillQuoteDetail(d){
  const quote=H.fillQuotes?.items[d.id];
  if(!quote)return '';
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const tick=quote.tickIndex;
  return `<div class="fill-basis">
    <b>${t('До исполнения','Before fill')} · ${side(d.side)} · ${quote.basis}</b>
    <small>${esc(quote.source)} · ${esc(H.fillQuotes.method)} · ${t('до','up to')} ${ms(H.fillQuotes.maxAge)}</small>
    ${quote.state==='ok'?`${pair('Bid / Ask',quotePrice(quote.bid)+' / '+quotePrice(quote.ask))}
      ${pair(t('Спред','Spread'),quotePrice(quote.spread)+' · '+quotePrice(quote.spreadPoints)+t(' пт',' pt'))}`:
      `<small class="warn">N/A · ${quoteReasons()[quote.state]}</small>`}
    ${pair(t('Время котировки','Quote time'),esc(quote.quote_time||'N/A'))}
    ${pair(t('Возраст','Age'),ms(quote.age_ms))}
    ${pair(t('Отклонение в цене','Price deviation'),quotePrice(quote.adverse,true))}
    ${pair(t('Отклонение в пунктах','Deviation in points'),quotePrice(quote.points,true))}
    ${quote.state==='ok'&&quote.points==null?`<small>${t('Неизвестен размер пункта','Point size unknown')}</small>`:''}
    <small>${t('Плюс означает ухудшение. Цена запроса неизвестна.','Positive means worse. Request price unknown.')}</small>
    ${tick==null?'':button('basisTick',tick,t('Открыть тик позиции','Open position tick'))}
  </div>`;
}

function qualityOverview(start,end,timing,postings){
  const current=state.end===last;
  const q=HistoryTools.snapshotQuality(start,end,periodQuotes());
  const fraction=(n,total)=>n==null||!total?'N/A':num(n)+' / '+num(total);
  const reasons=timingReasons();
  const tile=(key,label,value,note,details)=>`<details data-quality="${key}">
    <summary><span>${label}</span><strong>${value}</strong><small>${note}</small></summary>
    <div>${details}</div></details>`;
  const boundary=(name,value)=>`<span class="${value==null?'warn':''}">${name} · ${value==null?t('Нет снимка','Missing snapshot'):t('Есть снимок','Available')}</span>`;
  const inventory=boundary(t('Начало','Opening')+' '+esc(state.start),start)+
    boundary(t('Конец','Closing')+' '+esc(current?H.cutoff:state.end),end)+
    `<small>${q.boundaries===2?t('Доступны обе оценки плавающего итога.','Both floating P/L snapshots available.'):
      t('Изменение и вклад недоступны. Проводки сохранены.','Change and contribution unavailable. Bookings retained.')} · period-value-v1</small>`;
  const missing=end==null?t('Нет конечного снимка','Missing closing snapshot'):
    !end.length?t('Нет открытых позиций','No open positions'):t('Котировки на прошлую дату не сохранены','No quotes saved for this past date');
  const marks=q.price==null?`<span>${missing}</span>`:
    `<span>${t('В цене','In price')} · ${fraction(q.price,end.length)}</span>
    <span>${t('В пунктах','In points')} · ${fraction(q.points,end.length)}</span>
    ${q.issues.map(({p,reason})=>{
      const booking=current?null:cutoffBooking(p.pid);
      const label='#'+esc(p.pid)+' · '+excursionReason(reason);
      return current||booking?button(current?'position':'positionAt',esc(booking||p.pid),label):`<span>${label}</span>`;
    }).join('')}
    <small>${t('Позиции на срезе','Positions at cutoff')} · excursion-v2</small>`;
  const ordersInfo=`<span>${t('Регистраций в выборе','Selected registrations')} · ${num(timing.registrations)}</span>
    <span>${t('Вне прямых рыночных','Not direct market orders')} · ${num(timing.registrations-timing.total)}</span>
    ${[...timing.omissions].map(([reason,n])=>`<button data-k="execution" data-v="reason-${esc(reason)}">
      ${esc(reasons[reason]||reason)} · ${num(n)}</button>`).join('')}
    ${timing.unassigned?`<small>${t('Без владельца в периоде','Unassigned in period')} · ${num(timing.unassigned)}</small>`:''}
    ${timing.undated?`<small>${t('Без даты во всём снимке','Undated in entire snapshot')} · ${num(timing.undated)}</small>`:''}
    <small>${t('От регистрации до первого исполнения','Setup to first fill')} · MT5 · setup-fill-v1</small>`;
  return `<section class="card history-quality">
    <h2>${t('Качество данных','Data quality')}</h2>
    <div class="quality-grid">
      ${tile('boundary',t('Снимки','Snapshots'),fraction(q.boundaries,2),t('Границы периода','Period boundaries'),inventory)}
      ${tile('quotes',t('MAE / MFE в пунктах','MAE / MFE in points'),fraction(q.points,end?.length),
        q.price==null?missing:t('Открытые позиции','Open positions'),marks)}
      ${tile('orders',t('До первого исполнения','Time to first fill'),fraction(timing.n,timing.total),
        timing.total?t('Прямые рыночные ордера','Direct market orders'):t('Нет рыночных ордеров','No market orders'),ordersInfo)}
    </div>
    ${fillQuoteOverview(postings)}
  </section>`;
}
