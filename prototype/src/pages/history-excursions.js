/* HISTORY-15. The complete sample and the observed path are intentionally distinct. */
function excursionNumber(value){
  if(value==null)return 'N/A';
  return esc(en?value:String(value).replace('.',','));
}
function excursionOverview(items){
  const report=HistoryExcursions.report(items,H.excursions);
  const {bins,excluded,count,total,blocked}=report, edges=HistoryExcursions.edges;
  const unit=t('пт','pts');
  let selected=items, label='';
  function choose(key,rows,name){
    const active=state.riskRange===key&&rows.length>0;
    if(active){selected=rows;label=name;}
    return `data-k="riskRange" data-v="${esc(key)}" aria-pressed="${active}" ${rows.length?'':'disabled'}`;
  }
  const peak=bins?Math.max(...bins.mae.concat(bins.mfe).map(group=>group.length)):0;
  const chart=(key,title,cls)=>`<div class="excursion-chart ${cls}">
    <h3>${key.toUpperCase()} · ${title}</h3>
    ${bins[key].map((rows,i)=>{
      const range=i===edges.length-1?'≥ '+edges[i]:edges[i]+' – <'+edges[i+1];
      const name=key.toUpperCase()+' · '+range+' '+unit;
      return `<button ${choose(key+i,rows,name)} aria-label="${esc(name)} · ${num(rows.length)}">
        <span>${esc(range)}</span><span class="meter"><i style="width:${100*rows.length/peak}%"></i></span>
        <b>${num(rows.length)}</b></button>`;
    }).join('')}</div>`;
  const message=blocked==='symbols'?t('Для распределения выберите один символ в фильтре.','Select one symbol in the filter to see the distribution.'):
    blocked==='basis'?t('Разные источники или размеры пункта. Общая диаграмма недоступна.','Sources or point sizes differ. Combined chart unavailable.'):
    t('N/A · Нет полных пар в пунктах','N/A · No complete pairs in points');
  const graphs=bins?`<small>${esc(report.symbol)} · ${esc(report.source)} · ${t('Пункт','Point')} ${excursionNumber(report.point)} · excursion-v2</small>
    <div class="excursion-charts">
      ${chart('mae',t('Против позиции, пт','Adverse, pts'),'down')}
      ${chart('mfe',t('В пользу позиции, пт','Favorable, pts'),'up')}
    </div><small>${t('Выберите диапазон, чтобы увидеть позиции в таблице. Числа справа показывают количество позиций.',
      'Select a range to see its positions in the table. Numbers on the right count positions.')}</small>`:`<small>${message}</small>`;
  const reasons=excluded.size?`<div class="excursion-excluded">
    <span>${t('Исключено','Excluded')} · ${num(total-count)}</span>
    ${[...excluded].map(([reason,rows])=>`<button ${choose('skip-'+reason,rows,excursionReason(reason))}>
      ${excursionReason(reason)} · ${num(rows.length)}</button>`).join('')}</div>`:'';
  return {selected,label,html:`<section class="card excursion-summary">
    <div class="excursion-head"><h2>MAE / MFE <small>${t('Полные данные в пунктах','Full coverage in points')}</small></h2>
      <strong>${num(count)} / ${num(total)}</strong></div>${graphs}${reasons}</section>`};
}
function excursionCell(pid){
  const r=H.excursions[pid], p=r?.points;
  const label=p?`<b class="down">${excursionNumber(p.mae.value)}</b> / <b class="up">${excursionNumber(p.mfe.value)}</b>`:
    r?.price?t('Только цена','Price only'):r?.observed_price?t('Неполные','Partial'):'N/A';
  return `<td class="excursion-cell"><button data-k="position" data-v="${pid}">${label}</button></td>`;
}
function excursionReason(reason){
  return ({
    no_point:t('Неизвестен размер пункта','Unknown point size'),
    invalid_pair:t('Нет сопоставимой пары','No comparable pair'),
    partial_group:t('Неполная группа тиков','Incomplete tick group'),
    disputed_ticks:t('Расхождение версий тиков','Conflicting tick versions'),
    boundary_order:t('Порядок тиков и сделки на границе неизвестен','Unknown order at entry or exit'),
    outside_window:t('Часть позиции вне окна наблюдения','Window does not cover the position'),
    beyond_frontier:t('Покрытие не подтверждено до выхода','Coverage unverified through exit'),
    pending_reference:t('Ряд ещё не сверен','Tick series not verified'),
    invalid_quote:t('Некорректная пара Bid/Ask','Invalid Bid/Ask pair'),
    unknown_entry:t('Неизвестна цена входа','Missing entry price'),
    no_ticks:t('Нет тиков за время позиции','No ticks during the position'),
    unavailable_stream:t('Нет источника тиков','No tick source')
  })[reason]||t('Недостаточно данных','Insufficient data');
}
function quoteAge(r){
  return r.ageMs==null?'N/A':num(r.ageMs)+' '+t('мс','ms');
}
function riskSnapshot(inventory,current){
  const reports=periodQuotes();
  const report=HistoryTools.openRisk(inventory,reports);
  const title=t('Открытые позиции · выбор','Open positions · selection');
  const time=current?esc(H.cutoff):esc(state.end)+' · '+t('конец дня','end of day');
  if(!report||!report.items.length)return `<section class="card risk-snapshot"><h2>${title}</h2>
    <small>${time} · MT5 · ${report?t('Открытых позиций нет','No open positions'):t('N/A · Нет снимка','N/A · No snapshot')}</small></section>`;
  const {items,loss,losers,matched,mismatched,unverified,oldest}=report;
  const heading=current?t('На срезе','At cutoff'):t('Исторический снимок','Historical snapshot');
  const swapCount=items.filter(r=>r.swapIssue).length;
  const row=({p,status,age,swapIssue})=>{
    const booking=current?null:cutoffBooking(p.pid);
    const tag=current||booking?'button':'div';
    const check=status==='match'?t('Совпадает','Matched'):status==='difference'?
      t('Расхождение','Mismatch'):t('Не сверено','Unverified');
    const quote=reports?.[p.pid],reason=quote?.reason,points=quote?.points;
    const path=quote?.moneyPath,low=path?.summary?.lowIndex;
    const action=current?`data-k="position" data-v="${esc(p.pid)}" ${low!=null?'data-low':''}`:booking?`data-k="positionAt" data-v="${esc(booking)}" ${low!=null?'data-low':''}`:'';
    const amountCheck=status==='amount_match'?t('Сумма остатка совпала','Floating amount matched'):
      status==='amount_difference'?t('Сумма остатка отличается','Floating amount mismatch')+' · Δ '+amount(path.difference,true)+' USD':
      t('Сумма не сверена','Amount unverified');
    const minimum=path?.loss==null?'N/A':amount(-path.loss)+' USD';
    return `<${tag} class="risk-item" ${action}>
      <span>${esc(p.sym)} #${esc(p.pid)}</span>
      ${current?`<span class="${status==='match'?'':'warn'}">${check} · ${quoteAge({ageMs:age})}</span>`:''}
      ${booking?`<span>MAE / MFE · ${points?excursionNumber(points.mae.value)+' / '+excursionNumber(points.mfe.value)+t(' пт',' pts'):'N/A'} ›</span>`:''}
      ${money(p.cash)}${reason?`<small>${excursionReason(reason)}</small>`:''}
      ${(current||booking)&&path?`<small class="risk-minimum">${t('Минимум от входа','Low from entry')} · ${minimum}
        ${low==null?'':' · '+esc(path.events[low].time.slice(11))+' ›'}</small>`:''}
      ${swapIssue?`<small class="warn swap-warning">${pathIssue(swapIssue)}</small>`:''}
      ${booking&&path?`
        <small class="${status==='amount_match'?'':'warn'}">${amountCheck} · ${quoteAge({ageMs:age})}
        ${path.reason&&path.reason!==reason&&!swapIssue?' · '+pathIssue(path.reason):''}</small>`:''}
    </${tag}>`;
  };
  return `<section class="card risk-snapshot">
    <div class="excursion-head"><h2>${title} · ${num(items.length)}</h2>
      ${current?`<button class="more" data-k="openSelection">${t('Все открытые','View open positions')} ›</button>`:''}</div>
    <small>${heading} · ${time} · MT5</small>
    <div class="risk-loss"><span>${t('Убыточные со свопом','Losing incl. swap')} · ${num(losers)} / ${num(items.length)}</span>
      <strong>${money(loss)} USD</strong></div>
    ${swapCount?`<small class="warn swap-notice">${t('Проверьте своп в составе позиций','Check swap in the position list')} · ${swapCount}.
      ${t('Сверка с тиком не проверяет дату начисления.','Tick comparison does not verify the accrual date.')}</small>`:''}
    ${current||reports?`<div class="risk-checks">
      <span>${current?t('Совпали','Matched'):t('Совпали суммы','Amounts matched')} · ${matched}</span>
      <span class="${mismatched?'warn':''}">${t('Расхождения','Mismatches')} · ${mismatched}</span>
      <span>${t('Не сверено','Unverified')} · ${unverified}</span>
      <span>${t('Макс. возраст доступного тика','Oldest available tick')} · ${quoteAge({ageMs:oldest})}</span>
    </div>`:''}
    ${current?'':`<small>${reports?t('Предварительные MAE и MFE до конца дня. Денежная оценка взята из снимка.',
      'Preliminary MAE and MFE through day end. Floating P/L comes from the snapshot.'):
      t('На эту дату доступны только суммы снимка.','Only snapshot amounts are available for this date.')}</small>`}
    <details><summary>${t('Состав и плавающий итог','Positions and floating P/L')} · USD</summary>
      ${items.map(row).join('')}</details>
  </section>`;
}
function markCheck(c){
  if(!c)return '';
  const reason={
    match:t('Совпадает','Matched'),
    difference:t('Расхождение','Mismatch'),
    unverified_ticks:t('Недостаточно данных по тикам','Insufficient tick coverage'),
    missing_spec:t('Нет спецификации на срез','No contract at cutoff'),
    missing_rate:t('Нет курса на срез','No rate at cutoff'),
    unsupported_mode:t('Способ оценки не поддерживается','Unsupported valuation mode'),
    invalid_inputs:t('Проверьте параметры оценки','Invalid valuation inputs')
  }[c.state];
  return `<div class="open-stamp mark-check">
    <b>${t('Плавающий итог','Floating P/L')} · USD · <span class="${c.state==='match'?'':'warn'}">${reason}</span></b>
    <small>${t('Остаток, лоты','Remaining lots')} ${excursionNumber(c.lots)} · ${t('Своп в итоге','Swap included')} ${amount(c.swap,true)}</small>
    <span>${t('Снимок','Snapshot')} ${amount(c.snapshot,true)} · ${t('Цена','Price')} ${excursionNumber(c.current)}</span>
    <span>${t('По тику','Tick mark')} ${amount(c.calculated,true)} · ${t('Разница со снимком','Delta vs snapshot')} ${amount(c.difference,true)}</span>
    ${c.priceMatch===false?`<small class="warn">${t('Цена снимка отличается от тика','Snapshot price differs from tick')}</small>`:''}
    ${c.spec?`<small>${esc(c.spec)}${c.rate?' · '+esc(c.rate):''}</small>`:''}
  </div>`;
}
function openOverview(list){
  const reports=H.openExcursions;
  const count=list.filter(p=>reports[p.pid].points).length;
  return `<section class="card open-risk">
    <div class="excursion-head"><h2>${t('Предварительные MAE / MFE','Preliminary MAE / MFE')}</h2>
      <strong>${num(count)} / ${num(list.length)}</strong></div>
    <small>${t('Позиции с полными данными в пунктах на срез','Positions with full data in points as of')} ${esc(H.cutoff)} · MT5</small>
    <div class="open-line open-titles"><span>${t('Позиция','Position')}</span><span>MAE / MFE · ${t('пт','pts')}</span><span>${t('Возраст тика','Tick age')}</span></div>
    ${list.map(p=>{
      const r=reports[p.pid],v=r.points;
      const label=v?`<b class="down">${excursionNumber(v.mae.value)}</b> / <b class="up">${excursionNumber(v.mfe.value)}</b>`:
        r.price?t('Только цена','Price only'):r.observed_price?t('Неполные','Partial'):'N/A';
      return `<button class="open-line" data-k="position" data-v="${p.pid}">
        <span><b>${esc(p.sym)}</b> ${side(p.side)} #${p.pid}</span>
        <span>${label}</span><span>${quoteAge(r)}</span>
        ${r.reconciliation?.state==='difference'?`<small class="warn">${t('Расхождение со снимком','Snapshot mismatch')} · ${amount(r.reconciliation.difference,true)} USD</small>`:''}
        ${r.reason?`<small class="warn">${excursionReason(r.reason)}</small>`:''}</button>`;
    }).join('')}
  </section>`;
}
function positionLevels(path,items,active){
  const title=t('Снимки SL и TP','SL and TP snapshots');
  if(!path?.observations)return `<p class="levels-missing">${title} · N/A</p>`;
  const price=value=>value==null?'N/A':Number(value)===0?t('Не задан','Unset'):excursionNumber(value);
  const values=r=>'SL '+price(r.sl)+' · TP '+price(r.tp);
  const lots=r=>lotLabel(Number(r.lots))+' '+t('лота','lots');
  const current=active&&path.current?values(path.path.at(-1)):'N/A';
  const label=active?t('На момент снимка счёта','At account cutoff'):t('При закрытии','At close');
  const units=t(' мс',' ms');
  const lines=path.path.map(r=>{
    if(r.deal){
      const d=items.find(item=>item.id===r.deal);
      const stage=!d.entry?t('Вход','Entry'):Number(r.lots)?t('Частичный выход','Partial exit'):t('Выход','Exit');
      return `<li><button data-k="levelFill" data-v="${esc(r.deal)}">
        <span>${esc(r.at)} · #${esc(r.deal)}</span><b>${stage} · ${esc(reasonName(d.reason))} ${icon('arrow')}</b></button>
        <small>${t('Остаток','Remaining')} · ${lots(r)}</small></li>`;
    }
    return `<li>
      ${r.gap?`<strong class="warn">${t('Разрыв наблюдений','Observation gap')}</strong>`:''}
      <span>${esc(r.at)} · ${lots(r)}</span>
      <b>${values(r)}</b>
      ${r.changed.length?`<small>${t('Отличается от предыдущего снимка','Different from previous snapshot')} · ${r.changed.join(' / ')}</small>`:''}
    </li>`;
  }).join('');
  return `<details class="position-levels">
    <summary>${title} · ${path.observations}<span>${label} · ${current}</span></summary>
    <p>${t('Шкала MT5. Уровни известны только в моменты наблюдения. Время правки и промежуточные изменения неизвестны.',
      'MT5 clock. Levels are known only at observation times. Edit times and intervening changes are unknown.')}</p>
    <small>${t('Предел между снимками','Sample interval limit')} · ${num(path.maxInterval)}${units}.
      ${t('Давность последнего снимка на конец','Last sample age at end')} · ${num(path.age)}${units}.</small>
    <ol>${lines}</ol>
    <small>${t('Причина выхода и цена сделки не подтверждают уровень SL или TP в момент исполнения.',
      'Exit reason and fill price do not establish the SL or TP level at execution.')}</small>
  </details>`;
}

function excursionCard(d,r,atCutoff=false){
  if(!r)return '<p>MAE / MFE · N/A · '+excursionReason('unavailable_stream')+'</p>';
  const price=r.price||r.observed_price, points=r.points||r.observed_points;
  const quote=r.side==='BUY'?'Bid':'Ask', fmt=excursionNumber;
  const status=r.price?(r.preliminary?t('Покрытие до среза','Covered to cutoff'):t('Полное покрытие','Full coverage')):price?t('Только наблюдаемые','Observed only'):'N/A';
  const unit=t('пт','pts');
  const metric=(key,cls,title)=>{
    const hit=price?.[key],tick=r.ticks[hit?.index];
    return `<div class="extreme ${key}"><small>${key.toUpperCase()} · ${title}</small>
      <strong class="${cls}">${fmt(points?.[key].value)} ${unit}</strong>
      <span>${t('В цене','Price move')} · ${fmt(hit?.value)}</span>
      ${tick?`<small>${quote} ${fmt(tick[quote.toLowerCase()])}<br>${tick.time} · #${tick.ordinal+1}</small>`:''}
      ${atCutoff&&tick?button('basisTick',hit.index,t('К тику','View tick')+' '+key.toUpperCase()):''}</div>`;
  };
  const path=r.ticks.map((tick,i)=>{
    const tag=price?.mae.index===i?'MAE':price?.mfe.index===i?'MFE':'';
    return `<div class="tick-row"><span>${tick.time} · #${tick.ordinal+1}</span>
      <b class="${tag==='MAE'?'down':tag?'up':''}">${tick.valid?tag:'N/A'}</b>
      <span>Bid ${fmt(tick.bid)}</span><span>Ask ${fmt(tick.ask)}</span></div>`;
  }).join('');
  return `<section class="excursion-card">
    <div class="excursion-head"><h2>${r.side} · ${quote}</h2><b class="${r.price?'':'warn'}">${status}</b></div>
    ${r.preliminary?`<div class="open-stamp">
      <b>${t('Предварительно на срез','Preliminary as of')} ${esc(r.cutoff)} · MT5</b>
      <small>${t('Последний пригодный тик','Last usable tick')} · ${r.lastTick?
        `${r.lastTick.time} · #${r.lastTick.ordinal+1} · ${quote} ${fmt(r.lastTick[quote.toLowerCase()])}`:'N/A'}</small>
      <small>${t('Возраст на срез','Age at cutoff')} · ${quoteAge(r)}</small></div>`:''}
    ${markCheck(r.reconciliation)}
    <small>${t('Вход','Entry')} ${fmt(r.entry)} · ${t('Пункт','Point')} ${fmt(r.point)} · ${esc(r.source||'N/A')} · ${esc(r.method)} · DEMO / SYNTHETIC DATA</small>
    ${r.reason?`<small class="warn">${excursionReason(r.reason)} ${r.issues.join(', ')} · ${t('За весь период','Full lifetime')} MAE / MFE · N/A</small>`:''}
    ${price&&!r.point?`<small class="warn">${t('Размер пункта неизвестен','Unknown point size')}</small>`:''}
    <div class="extremes">${metric('mae','down',t('Против позиции','Adverse'))}${metric('mfe','up',t('В пользу позиции','Favorable'))}</div>
    ${path?`<details><summary>${atCutoff?t('Тики до среза','Ticks through cutoff'):t('Тики за время позиции','Lifetime ticks')} · ${num(r.ticks.length)}</summary>
      <small>MT5 · # ${t('порядок в миллисекунде','order within millisecond')}</small>${path}</details>`:''}
  </section>`;
}
