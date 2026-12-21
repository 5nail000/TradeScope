/* Descriptive only. No timing here is a confirmed alert or a client round trip. */
function orderOutcomes(){
  return {filled:t('Исполнен','Filled'),cancelled:t('Отменён','Cancelled'),
    rejected:t('Отклонён','Rejected'),expired:t('Истёк','Expired'),other:t('Другое','Other')};
}

function legLabels(){
  return {entry:t('Вход','Entry'),exit:t('Выход','Exit'),unknown:t('Без связи','Unlinked')};
}

function executionLegs(legs,ms){
  if(!legs.length)return '';
  const labels=legLabels(),scale=Math.max(1,...legs.map(r=>r.p50??0));
  return `<div class="execution-legs">${legs.map(r=>`<button data-k="execution" data-v="${r.leg}">
    <b>${labels[r.leg]}</b><span>${num(r.n)} / ${num(r.total)}</span>
    <i class="meter" aria-hidden="true"><i style="width:${100*(r.p50??0)/scale}%"></i></i>
    <span>P50 <b>${ms(r.p50)}</b></span><span>P95 <b>${ms(r.p95)}</b></span>${icon('arrow')}
    ${r.n?'':`<small>${t('Нет пригодных интервалов','No usable intervals')}</small>`}
    </button>`).join('')}</div>`;
}

function executionProfiles(profiles,ms){
  if(!profiles.length)return '';
  const legs=legLabels();
  const row=p=>{
    const who=p.ea?owner(p.ea):t('Без владельца','Unassigned');
    const limit=(key,n)=>`<button data-k="execution" data-v="${key}" data-ea="${esc(p.ea||'')}"
      data-sym="${esc(p.sym)}" data-leg="${p.leg}" data-side="${p.side}" data-volume="${esc(p.volume)}"
      ${n?'':'disabled'}>≥ ${ms(HistoryOrders.thresholds.get(key))} · <b>${num(n)} / ${num(p.n)}</b>${n?icon('arrow'):''}</button>`;
    return `<li><div><b>${esc(who)} · ${esc(p.sym)}</b>
      <span>${legs[p.leg]} · ${p.side} · ${esc(p.volume)} ${t('лота','lots')}</span></div>
      <div><span>${t('Измерено','Measured')} · ${num(p.n)} / ${num(p.total)}</span>
      <span>P50 ${ms(p.p50)} · P95 ${ms(p.p95)}</span></div>
      ${limit('over500',p.over500)}${limit('over1000',p.over1000)}</li>`;
  };
  return `<details class="execution-profiles" ${state.profilesOpen?'open':''}>
    <summary>${t('Задержки от 500 мс по Magic и инструментам','Delays ≥ 500 ms by magic ID and symbol')} · ${num(profiles.length)}</summary>
    <small>${t('Сначала группы с большим числом задержек. Доли рассчитаны по измеренным ордерам каждой группы. Версия, SET и сессия не проверены.',
      'Groups with the most delays appear first. Shares use measured orders in each group. Version, SET and session are unverified.')}</small>
    <ol>${profiles.map(row).join('')}</ol></details>`;
}

function executionOverview(r){
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const metric=(label,value)=>`<div><small>${label}</small><strong>${value}</strong></div>`;
  const jump=(value,label)=>`<button class="filter" data-k="execution" data-v="${value}">${label} ${icon('arrow')}</button>`;
  const limits=Array.from(HistoryOrders.thresholds,([key,limit])=>{
    const label='≥ '+ms(limit),count=r.n?num(r[key])+' / '+num(r.n):'N/A';
    return r[key]?`<button class="execution-limit" data-k="execution" data-v="${key}">
      <small>${label}</small><strong>${count}${icon('arrow')}</strong></button>`:metric(label,count);
  }).join('');
  const shift=r.shift?`<button class="execution-shift" data-k="execution" data-v="study" data-block="${r.shift.block}">
    <span>${t('Учебный сдвиг','Synthetic shift')} · ${esc(H.studies.shift.target.symbol)} · ${t('Вход','Entry')}
    ${esc(H.studies.shift.target.side)} · ${num(r.shift.count)} ${t('ордеров','orders')}</span>
    <b>+${ms(r.shift.delta)} · ${t('Разобрать окна','Inspect windows')} ${icon('arrow')}</b></button>`:'';
  return `<section class="card execution-overview">
    <div class="heading"><h2>${t('До первого исполнения','Time to first fill')}</h2>
      ${r.registrations?jump('distribution',t('Распределение','Distribution')):''}</div>
    ${r.total?`<div class="execution-values">
      ${metric(t('Измерено / рыночные','Measured / market'),num(r.n)+' / '+num(r.total))}
      ${metric('P50',ms(r.p50))}${metric('P95',ms(r.p95))}
      ${limits}</div>
      ${r.n?`<small>${t('В число ордеров от 500 мс входят и ордера от 1 с.','Orders ≥ 500 ms include those ≥ 1 s.')}</small>`:''}`:
      `<p>${t('N/A · Нет прямых рыночных ордеров по выбору','N/A · No matching direct market orders')}</p>`}
    ${executionLegs(r.legs,ms)}
    ${executionProfiles(r.profiles,ms)}
    ${shift}
    <small>${t('Ордера по дате регистрации MT5. Финансовый итог по дате сделки.',
      'Orders by MT5 setup date. Financial results by deal date.')}
      ${r.total&&!r.n?t('Нет пригодных интервалов.','No usable intervals.'):''}</small>
  </section>`;
}

function orderReport(cohort){
  const r=HistoryOrders.report(cohort.included,state.interval),reasons=timingReasons();
  const labels=['0–49','50–99','100–249','250–499','500–999','≥ 1 000','N/A'];
  const counts=[...r.counts,r.items.length-r.n],scale=Math.max(1,...counts);
  const fields={first_ms:t('До первого исполнения','To first fill'),full_ms:t('До полного исполнения','To full fill'),
    span_ms:t('Между частями','First to last fill'),done_ms:t('До завершения / отмены','To completion / cancellation')};
  const legs=legLabels();
  const outcomes=orderOutcomes();
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const share=n=>r.n?num(n)+' / '+num(r.n)+' · '+(n/r.n).toLocaleString(locale(),{style:'percent',maximumFractionDigits:2}):'N/A';
  const filter=state.bin;
  const list=HistoryOrders.filterItems(r.items,filter);
  const stream=hasSpreads&&state.interval==='first_ms'&&list.length?orderStream(list):null;
  const thresholds=HistoryOrders.thresholds;
  const shortLabels=new Map(Array.from(HistoryOrders.shortRanges,([key,[lo,hi]])=>
    [key,lo===hi?ms(lo):lo+'–'+ms(hi)]));
  const shortBreakdown=counts[0]?`<div class="short-breakdown">
    <small>${t('Внутри диапазона 0–49 мс','Within the 0–49 ms range')}</small>
    <div>${Array.from(shortLabels,([key,label])=>{
      const n=HistoryOrders.filterItems(r.items,key).length;
      return `<button class="filter" data-k="bin" data-v="${key}" aria-pressed="${filter===key}" ${n?'':'disabled'}>
        <span>${label}</span><b>${num(n)}</b></button>`;
    }).join('')}</div>
    <small>${t('0 мс означает совпадение отметок MT5 с точностью до миллисекунды. Время ответа терминала неизвестно.',
      '0 ms means MT5 timestamps match to the millisecond. Terminal response time is unknown.')}</small>
  </div>`:'';
  const limits=Array.from(thresholds,([key,limit])=>`<button class="pair" data-k="bin" data-v="${key}"
    aria-pressed="${key===filter}" ${r[key]?'':'disabled'}><span>≥ ${ms(limit)}</span><b>${share(r[key])}</b></button>`).join('');
  const range=filter==='all'?t('Все ордера','All orders'):filter==='na'?'N/A':
    shortLabels.has(filter)?shortLabels.get(filter):thresholds.has(filter)?'≥ '+ms(thresholds.get(filter)):
    filter.startsWith('reason-')?reasons[filter.slice(7)]:labels[filter]+t(' мс',' ms');
  const bar=(n,i)=>{
    const key=i===6?'na':String(i);
    return `<button data-k="bin" data-v="${key}" aria-pressed="${key===filter}" ${!n?'disabled':''}>
      <span>${labels[i]}</span><span class="meter"><i class="${i===6?'missing':i>=4?'warn':'normal'}" style="width:${100*n/scale}%"></i></span><b>${num(n)}</b></button>`;
  };
  const controls=`<section class="filters order-filters">
      ${select('leg',t('Вход и выход','All legs'),Object.keys(legs),id=>legs[id])}
      ${select('direction',t('Обе стороны','Both sides'),['BUY','SELL'])}
      ${select('volume',t('Все объёмы','All volumes'),unique(orders,'volume'),x=>x+t(' лота',' lots'))}
      ${select('outcome',t('Все статусы','All states'),Object.keys(outcomes),id=>outcomes[id])}
    </section>
    <div class="report-tabs">${tabs('interval',Object.entries(fields))}</div>
    ${cohort.undated||cohort.unassigned?`<small class="warn">
      ${cohort.undated?t('Без даты регистрации во всём снимке','Undated in entire snapshot')+' · '+num(cohort.undated)+'. ':''}
      ${cohort.unassigned?t('Без владельца в периоде, видны по всему счёту','No owner in period, visible under Account')+' · '+num(cohort.unassigned):''}</small>`:''}`;
  if(!r.items.length)return controls+`<section class="card empty"><h2>${t('Нет регистраций по выбору','No matching registrations')}</h2>
    <p>${t('Статистика недоступна. Проверьте даты и фильтры ордеров.','Statistics unavailable. Check dates and order filters.')}</p>
    <button class="primary" data-k="reset">${t('Сбросить фильтры','Reset filters')}</button></section>`;
  return controls+`<div class="split order-summary">
    <section class="card">
      <div class="heading"><h2>${t('Распределение задержек, мс','Latency distribution, ms')}</h2>
        <button class="filter" data-k="bin" data-v="all" aria-pressed="${filter==='all'}">${t('Все ордера','All orders')} · ${num(r.items.length)}</button></div>
      <p>${t('По дате регистрации MT5. Нажмите на диапазон, чтобы отобрать ордера ниже.',
        'By MT5 setup date. Choose a range to filter the orders below.')}</p>
      <div class="histogram">${counts.map(bar).join('')}</div>
      ${shortBreakdown}
    </section>
    <section class="card order-stats">
      <h2>${fields[state.interval]}</h2>
      <p>${t('С интервалом / прямые рыночные ордера','Usable direct market orders')} · <b>${num(r.n)} / ${num(r.total)}</b></p>
      <div class="quantiles">${[50,90,95,99].map(p=>`<div><small>P${p}</small><strong>${ms(r['p'+p])}</strong></div>`).join('')}</div>
      <small>${t('Накопительные доли среди измеренных ордеров','Cumulative shares of measured orders')}</small>
      ${limits}
      ${r.n<100?`<small class="warn">${r.n?t('Мало наблюдений для устойчивой оценки P99.','Too few observations for a stable P99.'):
        t('Нет пригодных наблюдений.','No usable observations.')}</small>`:''}
    </section>
  </div>
  <section class="card order-notes">
    ${r.reasons.size?`<div class="reason-list"><b>${t('Исключены','Excluded')} · ${num(counts[6])}</b>
      ${[...r.reasons].map(([key,n])=>`<button data-k="bin" data-v="reason-${key}" aria-pressed="${filter==='reason-'+key}">${reasons[key]} · ${num(n)}</button>`).join('')}</div>`:''}
    <p>${t('Наблюдения по истории MT5 · setup-fill-v1. Каждый ордер учтён один раз. Полнота истории, версия, SET и сессия не подтверждены. Доли рассчитаны по отметкам снимка. Сдвиг не проверялся. В истории нет времени ответа и пинга.',
      'MT5 history observations · setup-fill-v1. Each order counts once. Coverage, version, SET and session unverified. Shares describe snapshot timestamps only. No shift test. History lacks reply time and ping.')}</p>
    ${stream?.controls||''}
  </section>`+
    (list.length?table(esc(range),[t('Ордер','Order'),fields[state.interval],...(stream?.headers||[]),t('Регистрация MT5','MT5 setup'),t('Операция','Operation'),
      t('Лоты','Lots'),t('Исполнений','Fills'),t('Статус','State'),t('Владелец','Owner'),t('Источник','Origin')],
      sliced(list).map(({row:o,value,reason})=>{
        const link=o.pid?`data-k="position" data-v="${o.pid}" data-order="${o.id}"`:'';
        return `<tr ${link}><td>${link?`<button class="rowOpen" ${link}>#${o.id}</button>`:'#'+o.id}</td>
          <td class="${value>=500?'warn':''}">${ms(value)}${reason?' · '+reasons[reason]:''}</td>
          ${stream?.cells(o.id)||''}
          <td>${esc(o.setup)}</td><td>${esc(o.sym)} · ${o.side||'—'} · ${legs[o.leg]}</td><td>${esc(o.volume)}</td><td>${num(o.fills)}</td>
          <td>${outcomes[o.status]}</td>
          <td>${o.ea?esc(owner(o.ea)):'N/A'}</td><td>${esc(reasonName(o.origin)??'N/A')}</td></tr>`;
      }).join(''),list.length,filter==='all'?'':button('bin','all',t('Показать все','Show all'))):'');
}
