const pointsLabel=n=>n==null?'N/A':n.toLocaleString(t('ru-RU','en-US'),{maximumFractionDigits:3,useGrouping:false});
function riskPath(p,example=false) {
  const peak=Math.max(1,...p.points.map(x=>Math.abs(x.net??0)));
  const bars=p.points.map((x,i)=>`<div class="point">
      <small>${x.id??'T'+(i+1)}<br>${example?x.time+' '+t('мс','ms'):new Date(x.time+10800000).toISOString().slice(11,23)}</small>
      <span class="zero"><i class="${tone(x.net)}" style="width:${Math.abs(x.net??0)*50/peak}%;${x.net<0?'right':'left'}:50%"></i></span>
      <b class="${tone(x.net)}">${amount(x.net,true)}</b></div>`).join('');
  const level=(label,point)=>point?.id?`<div class="pair"><span>${label} · ${point.id}</span><b>${p.quote} ${pointsLabel(p.quote==='Bid'?point.bid:point.ask)}</b></div>`:'';
  const reference=p.deal && p.points.find(q=>q.referenceFor===p.deal);
  return `<section class="risk-path"><h2>${t('Путь позиции','Position path')} · ${p.quote}</h2>
   <p>MAE ${pointsLabel(p.mae)} · MFE ${pointsLabel(p.mfe)} ${t('пунктов','points')}</p>
   <div class="pair"><span>${t('Убыток от входа','Loss from entry')}</span><b>${amount(p.loss)} USD</b></div>
   <div class="pair"><span>${t('Падение от пика','Peak decline')}</span><b>${amount(p.drop)} USD</b></div>
   <p>${example?t('Время от входа','Time from entry'):t('Оценки UTC+3','Marks UTC+3')} · USD</p>
   ${!p.complete && p.observed?`<p class="warn">${t('По доступным котировкам','Observed quotes')} · MAE ≥ ${pointsLabel(p.observed.mae)} · MFE ≥ ${pointsLabel(p.observed.mfe)}</p>`:''}
   ${level('MAE',p.low)}${level('MFE',p.high)}${level(t('Опора','Reference'),reference)}
   ${p.points.length>12?`<details><summary>${t('Все отметки','All marks')} · ${p.points.length}</summary>${bars}</details>`:bars}
   <div class="pair"><span>${t('Последний результат','Latest result')}</span><b>${amount(p.last,true)} USD</b></div>
   <p>${p.complete?t('Полный учебный ряд.','Complete synthetic series.'):t('В ряду есть разрыв. Экстремумы не подтверждены.','Gap in path. Extremes unconfirmed.')}
   ${t('Стоимость пункта','Point value')} ${amount(p.pointCents)} USD.</p></section>`;
}
function riskPage() {
  const active=Risk.active(data,view.filter,Market.end-1)[0];
  const available=[...new Set(view.rows.map(d=>d.symbol))].sort();
  const symbol=state.symbol??state.riskSymbol??(available.includes('EURJPY')?'EURJPY':available[0]);
  if(symbol && !available.includes(symbol)) available.push(symbol);
  if(!state.symbol && symbol) state.riskSymbol=symbol;
  const subset=visible.filter(d=>d.symbol===symbol).map(d=>({d,r:Risk.path(data,d)}));
  const verified=subset.filter(i=>i.r.complete);
  const top=verified.slice().sort((a,b)=>b.r[state.riskMetric]-a.r[state.riskMetric]);
  const missing=subset.length-verified.length;
  const cuts=[0,100,300,600,1000,Infinity];
  const bins=cuts.slice(0,-1).map((lo,i)=>({
    name:cuts[i+1]===Infinity?lo+'+':'['+lo+', '+cuts[i+1]+')',
    n:verified.filter(({r})=>r[state.riskMetric]>=lo && r[state.riskMetric]<cuts[i+1]).length
  }));
  const max=Math.max(1,...bins.map(b=>b.n));
  const label=state.riskMetric.toUpperCase();
  return `<section class="card detail"><div class="heading"><h2>${t('Открытая позиция','Open position')}</h2>
  <small>${t('На дату среза · вне закрытых итогов','As of cutoff · excluded from closed totals')}</small></div>
  ${active?`<button class="link" data-action="active-risk">${active.ea} · ${active.symbol} · ${active.side} · ${amount(active.volume)} · ${amount(active.risk.last,true)} USD ${icon('arrow')}</button>
   <p class="warn">MAE ${active.risk.mae} · P95 ${active.p95??'N/A'} ${t('пунктов','points')} · n = ${active.n}</p>
   <small>${t('До входа, та же стратегия, сторона, версия и объём.','Before entry, same strategy, side, version and size.')} ${active.n<20?t("Мало наблюдений. P95 описывает только эту выборку.","Small sample. P95 describes this set only."):""}</small>`:
  `<p>${t('Нет открытых позиций в выборе.','No open positions in scope.')}</p>`}
  </section>
  <section class="card detail"><div class="heading"><h2>${t('Закрытые позиции','Closed positions')}</h2>
    ${tabs('result',[['all',t('Все','All')],['wins',t('Прибыль','Wins')],['losses',t('Убыток','Losses')]],state.result)}</div>
   <p>${t('Отбор по чистому итогу. Риск в пунктах одного инструмента.','Selection by net result. Risk in points for one instrument.')}</p>
   ${available.length?`<div class="heading"><select id="risk-symbol" aria-label="${t('Инструмент риска','Risk symbol')}">${available.map(s=>option(s,s,symbol)).join('')}</select>
    ${tabs('riskMetric',[['mae','MAE'],['mfe','MFE']],state.riskMetric)}</div>
    ${!subset.length?`<p role="status" class="warn">${symbol} · ${t('Нет закрытий для этого исхода.','No closed positions for this outcome.')}</p>`:''}
    <div class="risk-columns"><div><p>${label} · ${t('пунктов','points')} · n = ${verified.length}</p>
    ${bins.map(b=>`<div class="point"><span>${b.name}</span><span class="meter"><i class="up" style="width:${100*b.n/max}%"></i></span><b>${b.n}</b></div>`).join('')}
    <small>${t('Пробелы вне распределения','Gaps excluded')} · ${missing}</small></div>
    <div><p>${t('По убыванию','Descending')} ${label} · ${t('чистый итог','net')} USD</p>
    <div class="risk-rank">${[...top,...subset.filter(i=>!i.r.complete)].map(({d,r})=>
      `<button data-action="position" data-value="${d.id}"><span>${d.position} · ${d.ea}</span><b>${pointsLabel(r[state.riskMetric])}</b><span class="${tone(d.cash)}">${amount(d.cash,true)}</span></button>`).join('')}</div></div></div>`:
    `<p>${t('Нет закрытий для этого исхода.','No closed positions for this outcome.')}</p>`}</section>
  <button class="link" data-action="risk-example">${t('Отдельный контрольный пример','Separate benchmark')} · SELL +120 USD · MAE 50 · MFE 300 ${icon('arrow')}</button>
  <button class="link" data-action="grid">${t('Сетки и портфель','Grids and portfolio')} · GRID-01 · BUY / SELL · Magic 42 ${icon('arrow')}</button>`;
}
