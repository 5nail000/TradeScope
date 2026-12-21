/* HISTORY-17. Money values are rounded by the model only at the display boundary. */
function pathIssue(reason){
  return ({
    unknown_start:t('Неизвестна оценка при входе','Unknown opening mark'),
    swap_without_rollover:t('В снимке или проводке есть своп до смены отчётных суток','Swap recorded before the reporting day changed'),
    swap_schedule_missing:t('Нет разбивки свопа по отчётным суткам','Missing daily swap breakdown'),
    swap_schedule_conflict:t('Начисления свопа не сходятся с проводками или остатком','Daily swaps conflict with postings or the open balance'),
    close_by:t('Нужна сверка встречного закрытия','Close By needs reconciliation'),
    missing_mark:t('Нет котировки для остатка','No quote for the remaining lots'),
    missing_rate:t('Нет исторического курса','Historical conversion rate missing'),
    missing_spec:t('Нет исторической спецификации','Historical specification missing'),
    contract_change:t('Нет единой спецификации за период','No single specification for the lifetime'),
    unsupported_mode:t('Режим расчёта не поддерживается','Unsupported calculation mode'),
    invalid_inputs:t('Не удалось сверить условия оценки','Valuation inputs could not be verified')
  })[reason]||excursionReason(reason);
}
function moneyEvent(path,index){
  const e=path.events[index],q=e.quote;
  const span=(path.events[index+1]?.elapsed??e.elapsed)-e.elapsed;
  const kind={entry:t('Вход','Entry'),partial:t('Частичный выход','Partial exit'),
    exit:t('Закрытие','Close'),tick:t('Тик','Tick'),swap:t('Начисление свопа','Swap accrual'),cutoff:t('Срез','Cutoff')}[e.kind];
  const side=path.side==='BUY'?'Bid':'Ask';
  const subtitle=e.deal?' · #'+esc(e.deal):e.kind==='tick'?' · #'+(q.ordinal+1):'';
  return `<div class="money-point"><b>${kind}${subtitle}</b> ${money(e.total)}</div>
    <small>${e.time} · MT5</small>
    <small class="event-span">${t('Длительность','Duration')} · ${num(span)} ${t('мс','ms')}</small>
    ${q?`<small>${side} ${excursionNumber(q[side.toLowerCase()])} · ${q.time} · #${q.ordinal+1}</small>`:''}
    ${e.rate?`<small>${t('Курс','FX')} · ${esc(e.rate)}</small>`:''}
    ${pair(t('Проведено','Booked'),amount(e.booked,true))}
    ${e.swapChange==null?'':pair(t('За этот перенос','This rollover'),amount(e.swapChange,true))}
    ${e.accruedSwap==null?'':pair(t('Своп в остатке','Swap in floating P/L'),amount(e.accruedSwap,true))}
    ${pair(t('Оценка остатка','Floating')+' · '+excursionNumber(e.lots)+' '+t('лот','lots'),amount(e.floating,true))}`;
}
function moneyPlot(events,index){
  const values=events.map(e=>e.total),hi=Math.max(0,...values),lo=Math.min(0,...values);
  const x=e=>8+344*e.elapsed/(events.at(-1).elapsed||1);
  const y=v=>hi===lo?56:10+92*(hi-v)/(hi-lo);
  const line=events.map((e,i)=>i?'H'+x(e)+'V'+y(e.total):'M'+x(e)+' '+y(e.total)).join(' ');
  const current=events[index];
  return `<svg viewBox="0 0 360 112" aria-hidden="true">
    <path d="M5 ${y(0)} H355" stroke="var(--muted)" stroke-dasharray="4 4"/>
    <path d="${line}" fill="none" stroke="var(--accent)" stroke-width="2"/>
    ${events.map(e=>`<circle cx="${x(e)}" cy="${y(e.total)}" r="3" fill="var(--${e.total<0?'negative':e.total>0?'positive':'muted'})"/>`).join('')}
    <circle cx="${x(current)}" cy="${y(current.total)}" r="6" fill="none" stroke="var(--ink)" stroke-width="2"/>
  </svg>`;
}
function moneySummary(path){
  const s=path.summary;
  const ms=v=>v==null?'N/A':num(v)+' '+t('мс','ms');
  const pct=v=>v==null?'N/A':excursionNumber(v).replace('-', '−')+'%';
  const jump=(index,label)=>index==null?'':`<button data-event="${index}">${label}</button>`;
  const first=s.recoveryIndex==null?
    (s.lowIndex==null?t('Убытка не было','No loss'):t('До закрытия не восстановилась','No recovery by close')):
    ms(s.recovery);
  const recovery=s.recoveryIndex==null?'':pair(t('От входа до восстановления','Entry to recovery'),
    ms(path.events[s.recoveryIndex].elapsed));
  const parts=[['loss','negative',t('В убытке','In loss')],['profit','positive',t('В прибыли','In profit')],
    ['flat','muted',t('В ноль','Flat')]];
  return `<section class="path-summary">
    <div class="money-point"><b>${t('Время в убытке','Time in loss')}</b><b class="path-loss-time">${ms(s.loss)} · ${pct(s.lossPct)}</b></div>
    ${s.duration?`<div class="time-split" aria-hidden="true">${parts.map(([k,color])=>
      `<i style="width:${100*s[k]/s.duration}%;background:var(--${color})"></i>`).join('')}</div>`:''}
    <div class="time-legend">${parts.map(([k,color,label])=>
      `<small>${label}<b style="color:var(--${color})">${ms(s[k])}</b></small>`).join('')}</div>
    ${pair(t('Первый убыточный период','First loss episode'),first)}
    ${pair(t('Восстановлений','Recoveries'),num(s.recovered))}
    ${pair(t('Удержано от пика','Profit captured'),pct(s.capturePct))}
    ${s.peakIndex==null?`<small>${t('Положительного пика не было','No positive peak')}</small>`:
      pair(t('От пика до итога, USD','Peak minus final, USD'),amount(s.giveback))}
    <details><summary>${t('Время и точки пути','Timing and events')}</summary>
      ${pair(t('Всего','Total duration'),ms(s.duration))}
      ${recovery}
      ${pair(t('Самый долгий убыток','Longest loss episode'),ms(s.longest))}
      ${pair(t('Ниже пика','Below peak'),ms(s.belowPeak))}
      ${s.peakIndex==null?'':pair(t('От пика до выхода','Peak to close'),ms(s.peakToClose))}
      ${s.lowIndex==null?'':pair(t('От минимума до выхода','Low to close'),ms(s.lowToClose))}
      <div class="path-jumps">
        ${jump(s.lowIndex,t('Минимум','Low'))}
        ${jump(s.peakIndex,t('Пик','Peak'))}
        ${jump(s.recoveryIndex,t('Первое восстановление','First recovery'))}
        ${jump(s.longestStart,t('Начало самого долгого убытка','Longest loss start'))}
        ${jump(s.longestEnd,t('Конец самого долгого убытка','Longest loss end'))}
      </div>
      <small>${esc(s.timeMethod)} · ${esc(s.captureMethod)}</small>
    </details>
  </section>`;
}
function cutoffSummary(path){
  const s=path.summary;
  const jump=(index,label)=>index==null?'':`<button data-event="${index}">${label}</button>`;
  return `<div class="cutoff-reconciliation">
    <span class="${path.difference===0?'':'warn'}">${t('Оценка остатка по тику минус снимок','Tick valuation minus snapshot')} · ${money(path.difference)} USD</span>
    <small>${t('В убытке до среза','Time in loss through cutoff')} · ${num(s.loss)} ${t('мс','ms')} · ${s.lossPct==null?'N/A':excursionNumber(s.lossPct)+'%'}</small>
    <div class="path-jumps">
      ${jump(s.lowIndex,t('Минимум','Low'))}
      ${jump(s.peakIndex,t('Пик','Peak'))}
      ${jump(path.events.length-1,t('Срез','Cutoff'))}
    </div>
    <small>${t('До следующего события действует последняя оценка.','The last mark applies until the next event.')} · ${esc(s.timeMethod)}</small>
  </div>`;
}
function moneyCard(path,entry,jumps=''){
  const title=`<h2>${path.preliminary?t('Денежный путь до среза','Money path to cutoff'):t('Денежный путь','Money path')} · USD</h2>`;
  const identity=`<small class="path-identity">${esc(entry.sym)} · ${side(entry.side)} #${entry.pid} · USD</small>`;
  if(path.reason)return `<section class="money-path">${title}
    ${identity}
    <small class="warn">N/A · ${pathIssue(path.reason)}</small>
    <small>${path.preliminary?t('Минимум и время в убытке недоступны','Low and time in loss unavailable'):
      t('Время в убытке и удержание прибыли недоступны','Time in loss and profit capture unavailable')}</small>
    ${pair(t('Итог сделок','Net postings'),amount(path.preliminary?path.booked:path.final,true))}</section>`;
  const stat=(key,label,cls)=>`<div><small>${label}</small><b class="path-${key} ${cls}">${amount(path[key],key==='final')}</b></div>`;
  const index=path.events.length-1;
  return `<section class="money-path">${title}
    <div class="money-stats">
      ${path.preliminary?`<div><small>${t('Минимум от входа','Low from entry')}</small><b class="path-low down">${amount(-path.loss)}</b></div>`:
        stat('loss',t('Макс. убыток от входа','Max loss from entry'),'down')}
      ${stat('drawdown',t('Макс. падение от пика','Max drawdown'),'down')}
      ${stat('peak',t('Пик прибыли','Peak profit'),'up')}
      ${path.preliminary?`<div><small>${t('На срезе по тику','At cutoff by tick')}</small>${money(path.atCutoff)}</div>`:
        stat('final',t('Итог после издержек','Net at close'),tone(path.final))}
    </div>
    ${identity}
    ${jumps?`<div class="path-jumps rollover-jumps">${jumps}</div>`:''}
    <div class="money-plot">${moneyPlot(path.events,index)}</div>
    <small>${t('По времени · пунктир на нуле','By time · dashed line at zero')}</small>
    <label>${t('Событие','Event')} <span class="path-count">${index+1} / ${index+1}</span>
      <input type="range" min="0" max="${index}" value="${index}" step="1" class="path-step"></label>
    <div class="path-event" aria-live="polite">${moneyEvent(path,index)}</div>
    ${path.preliminary?cutoffSummary(path):moneySummary(path)}
    <small>${t('Учебная оценка при входе до издержек равна нулю.','Synthetic opening mark before costs is zero.')}
      ${esc(path.spec)} · ${esc(path.valuation)} · ${esc(path.method)}</small></section>`;
}
function showRollover(){
  const example=H.rolloverExample;
  if(!H.synthetic||!H.labPage||!example)return;
  const {pid,symbol,path}=example;
  const jumps=path.events.map((e,i)=>{
    const label=e.kind==='swap'?e.time.slice(0,10)+' · '+amount(e.swapChange,true):
      e.kind==='partial'?t('Частичный выход','Partial exit'):e.kind==='exit'?t('Закрытие','Close'):'';
    return label?`<button data-event="${i}">${label}</button>`:'';
  }).join('');
  panel.innerHTML=panelHeader(t('Своп за двое суток','Two overnight swaps'))+
    `<p>${t('Отдельный учебный пример. В итоги и рейтинг не входит. При выходе начисленный своп переходит из остатка в проводку.',
      'Separate example excluded from totals and rankings. On exit, accrued swap moves from floating P/L to bookings.')}</p>
    <small>LAB-UTC · USD · Bid</small>`+moneyCard(path,{pid,sym:symbol,side:0},jumps);
  bindMoneyPath(path);
  panel.showModal();
  panel.scrollTop=0;
}
function winnerOverview(list,from,until){
  const {closed}=HistoryTools.closedReport(list,byPosition,liveById,from,until);
  const {winners,ranked,omitted}=HistoryExcursions.winnerPaths(closed,H.moneyPaths,H.lossOrder);
  const id=ranked[0],item=winners.get(id),path=H.moneyPaths[id];
  const low=path?.events[path.summary.lowIndex];
  const title=t('Прибыльные закрытия','Profitable closes');
  if(!winners.size)return `<section class="card winner-overview"><h2>${title}</h2>
    <small>${t('Нет прибыльных закрытий за период','No profitable closes in this period')}</small></section>`;
  const metric=(label,value)=>`<span><small>${label}</small>${value}</span>`;
  return `<section class="card winner-overview">
    <div class="heading"><h2>${title} · USD</h2>
      <button class="filter" data-k="winners">${t('Все прибыльные','All profitable')} · ${num(winners.size)} ${icon('arrow')}</button></div>
    <small>${t('Полные денежные пути','Complete money paths')} · ${num(ranked.length)} / ${num(winners.size)}.
      ${t('Отбор по дате последнего выхода. Показана позиция с наибольшим убытком от входа.',
        'Selected by final exit date. Showing the largest loss from entry among measured winners.')}</small>
    ${item?`<button class="winner-low" data-k="position" data-low data-v="${id}">
      <span><b>${esc(item.entry.sym)} · ${path.side} #${id}</b>
        <small>${low?esc(low.time)+' MT5':t('Без убытка','No loss')}</small></span>
      ${metric(t('Убыток от входа','Loss from entry'),'<b class="down">'+amount(path.loss)+'</b>')}
      ${metric(t('Проводки периода','Period postings'),money(item.periodCash))}
      ${metric(t('За всю позицию','Lifetime net'),money(item.cash))}${icon('arrow')}</button>`:
      `<p>N/A · ${t('Нет полных денежных путей','No complete money paths')}</p>`}
    ${omitted.length?`<small class="warn">${t('Без оценки риска','Risk unavailable')} · ${num(omitted.length)}.
      ${t('Причины в списке прибыльных позиций.','See all profitable positions for reasons.')}</small>`:''}
  </section>`;
}
function winnerRisk(items,label){
  const metric=state.winnerMetric,byTime=metric!=='amount';
  const {winners,ranked,omitted}=HistoryExcursions.winnerPaths(items,H.moneyPaths,H.lossOrder,metric);
  const value=path=>byTime?path.summary[metric]:path.loss;
  const peak=ranked.length?value(H.moneyPaths[ranked[0]])||1:1;
  const mode=tabs('winnerMetric',[['amount',t('Убыток, USD','Loss, USD')],
    ['loss',t('Всего в убытке','Total in loss')],['longest',t('Самый долгий эпизод','Longest episode')]]);
  const row=pid=>{
    const item=winners.get(pid), path=H.moneyPaths[pid];
    const s=path.summary,low=path.events[byTime?s.longestStart:s.lowIndex];
    const time=low?low.time:t('Без убытка','No loss');
    const note=byTime&&low?`<small>${t('Всего','Total')} ${num(s.loss)} · ${t('Дольше всего','Longest')} ${num(s.longest)} ${t('мс','ms')}</small>`:'';
    return `<button class="winner-row" data-k="position" ${byTime?'data-episode':'data-low'} data-v="${pid}">
      <span><b>${esc(item.entry.sym)} · ${path.side} #${pid}</b><small>${time}</small>${note}</span>
      <span class="meter down"><i style="width:${value(path)*100/peak}%"></i></span>
      <b class="down">${byTime?num(value(path)):amount(path.loss)}</b>${money(item.cash)}
    </button>`;
  };
  const rest=ranked.slice(5);
  return `<section class="card winner-risk">
    <div class="excursion-head"><h2>${t('Риск прибыльных позиций','Risk of profitable positions')}
      <small>USD ${label?' · '+esc(label):''}</small></h2>
      <strong>${num(ranked.length)} / ${num(items.length)}</strong></div>
    <div class="report-tabs">${mode}</div>
    <small>${byTime?t('Длительности в мс по полным денежным путям. Нажмите на строку, чтобы открыть начало самого долгого эпизода.',
      'Durations in ms for complete money paths. Select a row to see the start of the longest loss episode.'):
      t('Полные денежные пути. Выберите позицию, чтобы увидеть максимум убытка от входа.',
      'Complete money paths. Select a position to inspect its maximum loss from entry.')}</small>
    ${ranked.length?`<div class="winner-row winner-head">
      <span>${byTime?t('Позиция · начало эпизода MT5','Position · episode start MT5'):t('Позиция · минимум по MT5','Position · low on MT5 clock')}</span>
      <span></span><span>${byTime?(metric==='loss'?t('Всего, мс','Total, ms'):t('Макс., мс','Max, ms')):t('Убыток','Loss')}</span><span>${t('Итог','Net')}</span>
    </div>${ranked.slice(0,5).map(row).join('')}`:
      `<p>${t('N/A · Нет полных денежных путей','N/A · No complete money paths')}</p>`}
    ${rest.length?`<details><summary>${t('Остальные позиции','Other positions')} · ${num(rest.length)}</summary>
      ${rest.map(row).join('')}</details>`:''}
    ${omitted.length?`<div class="excursion-excluded">
      <span>${t('Исключено','Excluded')} · ${num(omitted.length)}</span>
      ${omitted.map(({pid})=>`<button data-k="position" data-v="${pid}" data-low>
        #${pid} · ${pathIssue(H.moneyPaths[pid]?.reason||'invalid_inputs')}</button>`).join('')}</div>`:''}
  </section>`;
}
function selectMoneyEvent(slider,index){
  slider.value=index;
  slider.dispatchEvent(new Event('input'));
  slider.focus({preventScroll:true});
  panel.querySelector('.path-identity').scrollIntoView({block:'start'});
}
function bindMoneyPath(path){
  const slider=panel.querySelector('.path-step');
  if(!slider)return;
  for(const button of panel.querySelectorAll('.path-jumps button')){
    button.addEventListener('click',()=>selectMoneyEvent(slider,button.dataset.event));
  }
  slider.addEventListener('input',()=>{
    const index=slider.valueAsNumber;
    panel.querySelector('.path-count').textContent=(index+1)+' / '+path.events.length;
    panel.querySelector('.money-plot').innerHTML=moneyPlot(path.events,index);
    panel.querySelector('.path-event').innerHTML=moneyEvent(path,index);
  });
}
