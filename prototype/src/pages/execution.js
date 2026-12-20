function executionPanel(){
  const test=Execution.windows(view.rows,d=>byOrder.get(orderKey(d.account,d.order)));
  const max=test?Math.max(1,...test.groups.map(w=>w.p50)):1;
  return `<section class="card detail"><div class="heading"><h2>${t('Регистрация → исполнение','Registration → fill')}</h2>
  ${test?`<button class="filter" data-action="shift">${t('Все 60 ордеров','All 60 orders')} ${icon('arrow')}</button>`:''}</div>
  ${test?`<p>Breakout Pro · EURUSD · SELL · 0.10 · ${t('Закрытие BUY','BUY exit')} · UTC+3</p>
  <div class="window-grid">${test.groups.map(w=>`<button data-action="window" data-value="${w.i}" aria-pressed="${state.window===w.i}">
  <small>${w.i===0?t('База','Baseline'):t('Окно ','Window ')+w.i} · ${dateLabel(w.first,true)}–${new Date(w.last+10800000).toISOString().slice(11,16)}</small>
  <strong class="${w.p50>=500?'warn':''}">${latency(w.p50)}</strong>
  <span class="meter"><i class="${w.p50>=500?'warn':'up'}" style="width:${100*w.p50/max}%"></i></span>
  <span>${t('Пинг','Ping')} ${latency(w.ping)} · ≥ 1000 ${t('мс','ms')} ${w.over1000}/${w.n}</span>
  <span>${t('Спред','Spread')} ${w.spread} · ${t('Отклонение','Deviation')} +${w.slip} ${t('пт','pt')}</span>
  </button>`).join('')}</div>
  <p>${test.shift?t('Медиана выросла минимум на 500 мс в двух окнах подряд.','Median up by at least 500 ms in two consecutive windows.'):t('Сдвиг не подтверждён.','Shift not confirmed.')}
  ${t('Показаны медианы по 20 ордерам. Выберите окно для разбора.','Medians for 20 orders per window. Select one to inspect.')}</p>`:
  `<p>${t('В выборе нет полной сопоставимой серии из трёх окон.','Selection lacks three complete comparable windows.')}</p>`}
  <small>${t('Пинг — показание терминала. Время до ответа и причина задержки неизвестны.','Ping is a terminal reading. Sender response time and cause are unknown.')}</small></section>
  <section class="card detail" id="execution-summary">${executionSummary()}</section>`;
}
function executionSummary(){
  const s=Execution.summary(visible.map(lagFor));
  const counts=Execution.distribution(distributionRows.map(lagFor));
  const scale=Math.max(...counts,1);
  const labels=['0–49','50–99','100–249','250–499','500–999','≥ 1000','N/A'];
  return `<div class="heading"><h2>${t('Распределение задержек, мс','Latency distribution, ms')}</h2>
    <button class="filter" data-action="bucket" data-value="all" aria-pressed="${state.bucket==null}">${t('Все интервалы','All intervals')} · ${distributionRows.length}</button></div>
    <div class="histogram">${counts.map((n,i)=>`<button data-action="bucket" data-value="${i}" aria-pressed="${state.bucket===i}" ${!n&&state.bucket!==i?'disabled':''}>
      <span>${labels[i]}</span><span class="meter"><i class="${i>=4?'warn':'up'}" style="width:${100*n/scale}%"></i></span>
      <b>${n}</b></button>`).join('')}</div>
    <p>${t('Выберите диапазон для отбора строк. N/A — нет метки регистрации.','Choose a range to filter the list. N/A means missing registration time.')}</p>
    <h2>${t('Интервалы в списке','Intervals in list')} <small>${s.n}/${s.total}</small></h2>
   <div class="chips">${[50,90,95,99].map(p=>`<span>P${p} · ${latency(s['p'+p])}</span>`).join('')}
   <span>≥ 500 ${t('мс','ms')} · ${s.n?s.over500+'/'+s.n:'N/A'}</span>
   <span>≥ 1000 ${t('мс','ms')} · ${s.n?s.over1000+'/'+s.n:'N/A'}</span></div>
   <small>${state.issue==='shift'?t('Один сопоставимый набор.','One matched cohort.'):t('Описание выборки, могут различаться инструменты и объёмы.','Descriptive only. Instruments and volumes may differ.')}
   ${s.n<100?t('Мало наблюдений для оценки хвоста P99.','Too few observations for a stable P99.') : ''}</small>`;
}
function tradeCost(item,pair) {
  const x=Execution.metrics(item.deal,item.order);
  const number=v=>v==null?'N/A':v.toFixed(3);
  return `<div class="risk-path"><h2>${t('Отклонение от котировки','Quote deviation')} · ${x.exit}</h2>
  ${x.quote?pair(t('Опора UTC','Reference UTC'),x.quote.id+' · '+new Date(x.quote.time).toISOString().slice(11,23)):''}
  ${pair(t('Цена выхода','Exit price'),number(x.fill))}
  ${pair(x.basis+' · '+t('до регистрации','before registration'),number(x.reference))}
  ${pair(t('Спред, пункты','Spread, points'),x.spread??'N/A')}
  ${pair(t('Отклонение, пункты','Deviation, points'),x.adverse==null?'N/A':(x.adverse>0?'+':'')+x.adverse)}
  <p>${t('Цены в условных пунктах. Плюс означает хуже. Опора — сторона котировки за 1 мс до регистрации. Запрошенная цена неизвестна.','Synthetic point indices. Positive is worse. Reference is the executable quote 1 ms before registration. Requested price unknown.')}</p></div>`;
}
