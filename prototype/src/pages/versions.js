let versions={tab:'version',ea:'Trend Line',revision:'initial',role:'entry',version:1,window:0};
function versionsPanel(){
  panel.classList.add('wide');
  const v=versions;
  const top=tabs('vt',[['version',t('Версии и SET','Versions and SET')],['match',t('Сравнение с тестером','Backtest comparison')]],v.tab);
  if(v.tab==='match'){
    const sample=Matches[v.window];
    const records=side=>sample[side].map(d=>`<div class="pair"><span>${d.id} · +${latency(d.entry)}</span><b>${amount(d.cents,true)} USD</b></div>`).join('');
    return showPanel(t('Сравнение','Comparison'),`<p>DEMO · MATCH-01 · ${t('Отдельное упражнение без импорта','Standalone exercise without import')}</p>
      ${top}<p>${t('Один X · BUY · допуск 10 мс. Время от начала примера.','One X · BUY · 10 ms tolerance. Times relative to origin.')}</p>
      ${tabs('vw',[[0,t('До 19 мс','Until 19 ms')],[1,t('До 50 мс','Until 50 ms')]],v.window)}
      <div class="lanes"><section class="card"><h2>${t('Исполнения','Observed')}</h2>${records('real')}</section>
      <section class="card"><h2>${t('Тестер','Backtest')}</h2>${records('tester')}</section></div>
      ${sample.edges.length?`<p class="warn">${t('Правый край открыт. У T2 ещё возможен кандидат. Подтверждённых пар нет.','Open right edge. T2 may gain another candidate. No confirmed pairs.')}</p>`:
        `<h2>${t('Исполнение минус тестер','Observed minus backtest')}</h2>${sample.pairs.map(x=>`<div class="pair"><span>${x.a} ↔ ${x.b}</span>
        <b>+${latency(x.ms)} · ${amount(x.cash,true)} USD</b></div>`).join('')}<p>${t('Совпадение пар не доказывает тождество стратегий.','Matched pairs cannot establish equivalent strategies.')}</p>`}
      <small>[-20, ${sample.end}) · ${sample.cut.slice(0,12)}</small>`);
  }
  const timeline=Versions.timeline(data,state.account,v.ea,v.revision);
  const scope=Versions.select(timeline,v.role,v.version);
  const first=timeline.items.find(r=>r.id===timeline.switchId);
  const desc=r=>`V${r.entry} · ${r.before} → V${r.exit} · ${r.after}`;
  showPanel(t('История назначений','Deployment timeline'),`
    <p>${state.account} · ${t('Вся история счёта, 120 дней. Отдельно от фильтров обзора.','Full 120-day history, separate from overview filters.')}</p>
    ${top}<div class="heading version-tools">${tabs('ve',['Trend Line','Gold Scalper'].map(x=>[x,x]),v.ea)}
      ${tabs('vr',[['initial',t('Исходный срез','Original cut')],['revised',t('Уточнение','Revision')]],v.revision)}</div>
    <div class="card"><h2>${timeline.original} → ${timeline.current}</h2>
      <p>V1 → V2 · ${dateLabel(timeline.changed,true,true)} UTC+3</p>
      <div class="pair"><span>${first.position} · ${first.id}</span><b>${desc(first)}</b></div>
      <p>${dateLabel(first.opened,true)} → ${dateLabel(first.closed,true)} · ${amount(first.cash,true)} USD</p>
      <small>${t('Правка переносит смену на момент входа. Цена, время и сумма сделки сохраняются.','Revision moves the switch to entry. Fill time, price and cash stay unchanged.')}</small></div>
    <div class="heading version-tools">${tabs('vf',[['entry',t('Вход','Entry')],['exit',t('Выход','Exit')],['whole',t('Вся жизнь','Whole life')],['mixed',t('Смешанные','Mixed')]],v.role)}
      ${v.role==='mixed'?'':tabs('vv',[[1,'V1'],[2,'V2']],v.version)}</div>
    <h2>${t('Позиций','Positions')} · ${scope.rows.length}　${amount(scope.net,true)} USD</h2>
    <p>${t('Период назначения не устанавливает инициатора выхода.','Assignment at exit does not identify who closed the position.')}</p>
    <div class="version-rows">${scope.rows.map(r=>`<div class="pair"><span>${r.position} · ${desc(r)}</span><b>${amount(r.cash,true)}</b></div>`).join('') || t('Нет совпадений','No matches')}</div>`);
}
