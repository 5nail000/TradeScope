/* HISTORY-24. Independent audit control, deliberately outside account totals and filters. */
function drawdownLab(lab){
  const unit=t('мс','ms');
  function episode(series,key,title){
    const ep=series.episodes[key],points=series.points;
    const heading=`<span>${title}</span><b>${amount(series.observed[key])}</b>`;
    if(!ep)return `<div class="pair">${heading}</div><small>${t('Снижения нет','No decline')}</small>`;
    function point(label,index){
      const p=points[index];
      return `<button data-k="ddPoint" data-v="${index}"><span>${label}</span>
        <span>${p.ms} ${unit}</span><strong>${amount(p[key])}</strong></button>`;
    }
    const recovery=ep.recovery==null?t('Возврат к пику не наблюдался','No return to peak observed'):
      ep.recoveryMs==null?t('Время восстановления неизвестно','Recovery time unknown'):
      t('От минимума до возврата','Trough to recovery')+' · '+ep.recoveryMs+' '+unit;
    return `<details class="dd-episode" data-series="${key}">
      <summary class="pair">${heading}</summary>
      ${point(t('Пик','Peak'),ep.peak)}
      ${point(t('Минимум','Trough'),ep.low)}
      ${ep.recovery==null?'':point(t('Возврат','Recovery'),ep.recovery)}
      <small>${recovery}</small>
    </details>`;
  }
  function chart(series,adjusted){
    const {points}=series;
    const prefix=adjusted?'adjusted_':'',b=prefix+'balance',e=prefix+'equity';
    const title=adjusted?t('Без ввода и вывода','Excluding cash flows'):t('Исходные значения','Raw values');
    const values=points.flatMap(p=>[p[b],p[e]]);
    const low=Math.min(...values),high=Math.max(...values);
    const x=p=>12+336*p.ms/points.at(-1).ms;
    const y=v=>132-96*(v-low)/(high-low||1);
    const line=key=>points.map((p,i)=>`${!i||p.gap?'M':'L'}${x(p)} ${y(p[key])}`).join(' ');
    const labels=points.map((p,i)=>{
      const left=i?x(points[i-1]):0;
      return `${p.gap?`<rect class="dd-gap" x="${left}" y="27" width="${x(p)-left}" height="114"/>
        <text x="${(left+x(p))/2}" y="88">${t('Нет данных','Gap')}</text>`:''}
        ${p.flow?`<line class="dd-flow" x1="${x(p)}" x2="${x(p)}" y1="24" y2="140"/>
          <text x="${x(p)}" y="16">${amount(p.flow,true)}</text>`:''}
        <text x="${x(p)}" y="157">${p.ms}</text>`;
    }).join('');
    return `<article class="dd-chart"><h3>${title}</h3>
      <svg viewBox="0 0 360 164" role="img" aria-label="${title} · USD">
        ${labels}
        <path class="dd-equity" d="${line(e)}"/><path class="dd-balance" d="${line(b)}"/>
        ${points.map(p=>`<circle cx="${x(p)}" cy="${y(p[e])}" r="3.5"/>`).join('')}
      </svg>
      <small>${t('Время','Time')} · ${unit} · ${t('Шкала','Scale')} ${amount(low)} – ${amount(high)} USD</small>
      ${episode(series,b,'Balance')}${episode(series,e,'Equity')}
    </article>`;
  }
  function report(series,name){
    const quality=series.complete?t('Полный учебный ряд','Complete synthetic path'):
      t('Пропуск между 10 и 30 мс. Полная просадка неизвестна.','Gap from 10 to 30 ms. Full drawdown unknown.');
    return `<div class="dd-report ${name}">
      <p class="${series.complete?'':'warn'}">${quality}</p>
      <div class="dd-grid">${chart(series,false)}${chart(series,true)}</div>
      <details class="dd-source"><summary>${t('Снимки и движение средств','Snapshots and cash flows')} · ${series.points.length}</summary>
        <div class="dd-values"><div><b>${unit}</b><b>Balance</b><b>Equity</b><b>${t('Поток','Flow')}</b></div>
        ${series.points.map(p=>`<div class="dd-snapshot" tabindex="-1">
          <span>${p.ms}</span><span>${amount(p.balance)}</span><span>${amount(p.equity)}</span>
          <span>${amount(p.flow,true)}</span>
          <small>${t('Без движений','Adjusted')} · Balance ${amount(p.adjusted_balance)} · Equity ${amount(p.adjusted_equity)}</small>
        </div>`).join('')}</div>
      </details>
    </div>`;
  }
  return `<section class="card dd-lab">
    <small>${esc(lab.source)} · ${t('Отдельный учебный счёт','Separate synthetic account')} · ${esc(lab.method)}</small>
    <h2>${t('Наблюдаемая просадка','Observed drawdown')} · USD</h2>
    <p>${t('Пунктир — Balance, сплошная линия — Equity. Над графиком указаны ввод и вывод. Максимальный интервал на стенде',
      'Dashed line for Balance, solid for Equity. Cash flows appear above each chart. Maximum sample interval')} ${lab.full.maxAge} ${unit}.</p>
    <input id="dd-omit" type="checkbox" ${state.drawdownGap?'checked':''}> <label for="dd-omit">${t('Пропустить снимок на 20 мс','Omit the 20 ms snapshot')}</label>
    ${report(lab.full,'dd-full')}${report(lab.gap,'dd-partial')}
  </section>`;
}
// Account observations remain independent of EA, group and symbol filters.
function dailyDrawdown(check){
  const s=H.synthetic&&H.dayDrawdown;
  if(!s)return '';
  const heading=`<h2>${t('Наблюдаемая просадка счёта','Observed account drawdown')} · USD</h2>`;
  const missing=reason=>`<section class="card day-drawdown">${heading}<small>N/A · ${reason}</small></section>`;
  if(state.start!==s.day||state.end!==s.day)return missing(t('Нет ряда для этого периода','No series for this period'));
  if(H.funds.some(([at])=>at.slice(0,10)===s.day))
    return missing(t('Нужна сверка внешних движений','Cash flows require reconciliation'));
  const points=s.points,first=points[0],last=points.at(-1);
  if(check.status!=='matched'||check.external!==0||last?.at!==H.cutoff||
     first?.balance!==check.balance.before||first?.equity!==check.equity.before||
     last.balance!==check.balance.after||last.equity!==check.equity.after)
    return missing(t('Снимки счёта не сверены','Account samples not reconciled'));
  const values=points.flatMap(p=>[p.balance,p.equity]);
  const low=Math.min(...values),high=Math.max(...values);
  const x=i=>44+304*i/(points.length-1),y=v=>117-98*(v-low)/(high-low||1);
  const line=key=>points.map((p,i)=>`${i&&!p.gap?'L':'M'}${x(i)} ${y(p[key])}`).join(' ');
  const clock=p=>esc(p.at.slice(11));
  const gaps=points.flatMap((p,i)=>p.gap?[i]:[]);
  function explain(start,end,heading){
    const change=HistoryTools.accountChange(points,start,end,rows);
    if(!change)return '<small>N/A</small>';
    const {balance,equity,difference,breakdown,postings,residual,gap,matched}=change;
    const line=(label,v)=>`<div><span>${label}</span><b>${amount(v,true)}</b></div>`;
    const show=d=>`<button data-k="position" data-v="${esc(d.pid)}" data-order="${esc(d.order)}">
      <span>${esc(d.ts.slice(11))} · #${esc(d.id)}<br>${esc(d.sym)} · ${t('Позиция','Position')} #${esc(d.pid)}</span>
      <strong>${amount(d.cash,true)} ${icon('arrow')}</strong></button>`;
    return `<details class="dd-change" data-interval="${start+1}-${end+1}">
      <summary>${heading} · #${start+1} → #${end+1}</summary>
      <small>${clock(points[start])} → ${clock(points[end])} · USD</small>
      ${gap?`<small class="warn">${t('Между снимками есть разрыв. Внутри него путь неизвестен.','Sample gap. The path between observations is unknown.')}</small>`:''}
      ${line('Δ Balance',balance)}
      ${line('Δ (Equity − Balance)',difference)}
      ${line('Δ Equity',equity)}
      <small>${t('Изменение разницы Equity и Balance относится ко всему счёту. Вклад каждой позиции по этим снимкам неизвестен.',
        'The change in Equity minus Balance is account-wide. Individual position contributions are unknown from these samples.')}</small>
      ${line(t('Проводки','Bookings')+' · '+postings.length,breakdown.net)}
      ${line(t('Остаток по Balance','Balance residual'),residual)}
      ${!matched?`<small class="warn">${t('Проводки и Balance не сверены','Bookings and Balance not reconciled')}</small>`:''}
      ${postings.length?`${line(t('До издержек','Gross'),breakdown.gross)}
        ${line(t('Комиссия','Commission'),breakdown.commission)}
        ${line(t('Своп','Swap'),breakdown.swap)}${line(t('Сборы','Fees'),breakdown.fee)}
        <small>${t('После первого снимка по второй включительно. Нажмите на проводку для проверки ордера.',
          'After the first sample through the second inclusive. Select a booking to inspect its order.')}</small>
        ${postings.map(show).join('')}`:`<small>${t('Проводок между снимками нет.','No bookings between samples.')}</small>`}
    </details>`;
  }
  function decline(key,name){
    const episode=s.episodes[key];
    if(!episode)return `<div class="pair"><span>${name}</span><b>${amount(0)}</b></div>`;
    const action=(i,label)=>`<button data-k="ddPoint" data-v="${i}"><span>${label}</span>
      <span>${clock(points[i])}</span><strong>${amount(points[i][key])}</strong></button>`;
    return `<div class="dd-episode" data-day-series="${key}">
      <div class="pair"><span>${name}</span><b>${amount(s.observed[key])}</b></div>
      ${action(episode.peak,t('Пик','Peak'))}${action(episode.low,t('Минимум','Trough'))}
      ${episode.recovery==null?`<small>${t('Возврат не наблюдался','No recovery observed')}</small>`:
        action(episode.recovery,t('Возврат','Recovery'))}
      ${explain(episode.peak,episode.low,t('Состав снижения','Decline breakdown'))}
    </div>`;
  }
  return `<section class="card day-drawdown dd-report">${heading}
    <small>${esc(s.day)} · MT5 · LAB-UTC · ${t('Весь счёт, без фильтров стратегий и символов','Entire account, regardless of strategy and symbol filters')} · ${esc(s.method)}</small>
    <small>${t('Вводов и выводов нет. Исходные и очищенные значения совпадают.',
      'No deposits or withdrawals. Raw and adjusted values coincide.')}</small>
    <p class="warn">${t('Максимум за весь период неизвестен. Показаны снижения между наблюдаемыми снимками.',
      'Full-period maximum unknown. Declines use observed snapshots only.')}</p>
    <div class="dd-grid"><article class="dd-chart">
      <small>${t('Balance — пунктир, Equity — сплошная. По горизонтали номера снимков.',
        'Balance dashed, Equity solid. Horizontal axis shows sample numbers.')}</small>
      <svg viewBox="0 0 360 146" role="img" aria-label="Balance / Equity · USD">
        <text x="19" y="22">${amount(high)}</text><text x="19" y="120">${amount(low)}</text>
        ${gaps.map(i=>`<rect class="dd-gap" x="${x(i-1)}" y="11" width="${x(i)-x(i-1)}" height="114"/>`).join('')}
        <path class="dd-equity" d="${line('equity')}"/><path class="dd-balance" d="${line('balance')}"/>
        ${points.map((p,i)=>`<circle cx="${x(i)}" cy="${y(p.equity)}" r="3"/>
          <text x="${x(i)}" y="140">${i+1}</text>`).join('')}
      </svg>
      ${gaps.map(i=>`<small class="warn">${t('Разрыв','Gap')} · ${clock(points[i-1])} – ${clock(points[i])}</small>`).join('')}
      <small>${t('Учебный предел между снимками','Synthetic sample interval limit')} · ${num(s.maxAge)} ${t('мс','ms')}</small>
    </article>
    <div>${decline('balance','Balance')}${decline('equity','Equity')}</div></div>
    <details class="dd-source"><summary>${t('Снимки счёта','Account samples')} · ${num(points.length)}</summary>
      <div class="dd-values"><div><b>#</b><b>MT5</b><b>Balance</b><b>Equity</b></div>
      ${points.map((p,i)=>`<div class="dd-snapshot" tabindex="-1"><span>${i+1}</span><span>${clock(p)}</span>
        <span>${amount(p.balance)}</span><span>${amount(p.equity)}</span></div>`).join('')}</div>
      <small>${t('Изменения между соседними снимками','Changes between consecutive samples')}</small>
      ${points.slice(1).map((p,i)=>explain(i,i+1,clock(points[i])+' → '+clock(p))).join('')}
    </details></section>`;
}
function focusDrawdownPoint(button){
  const source=button.closest('.dd-report').querySelector('.dd-source');
  source.open=true;
  const row=source.querySelectorAll('.dd-snapshot')[Number(button.dataset.v)];
  row.focus({preventScroll:true});
  row.scrollIntoView({block:'center'});
}
