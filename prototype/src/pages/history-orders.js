/* Descriptive only. No timing here is a confirmed alert or a client round trip. */
function orderReport(cohort){
  const r=HistoryOrders.report(cohort.included,state.interval),reasons=timingReasons();
  const labels=['0–49','50–99','100–249','250–499','500–999','≥ 1 000','N/A'];
  const counts=[...r.counts,r.items.length-r.n],scale=Math.max(1,...counts);
  const fields={first_ms:t('До первого исполнения','To first fill'),full_ms:t('До полного исполнения','To full fill'),
    span_ms:t('Между частями','First to last fill'),done_ms:t('До завершения / отмены','To completion / cancellation')};
  const legs={entry:t('Вход','Entry'),exit:t('Выход','Exit'),unknown:t('Без связи','Unlinked')};
  const outcomes={filled:t('Исполнен','Filled'),cancelled:t('Отменён','Cancelled'),
    rejected:t('Отклонён','Rejected'),expired:t('Истёк','Expired'),other:t('Другое','Other')};
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const share=n=>r.n?num(n)+' / '+num(r.n)+' · '+(n/r.n).toLocaleString(locale(),{style:'percent',maximumFractionDigits:2}):'N/A';
  const filter=state.bin;
  const list=r.items.filter(x=>filter==='all'||filter===x.bin||filter==='reason-'+x.reason);
  const range=filter==='all'?t('Все ордера','All orders'):filter==='na'?'N/A':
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
    </section>
    <section class="card order-stats">
      <h2>${fields[state.interval]}</h2>
      <p>${t('С интервалом / прямые рыночные ордера','Usable direct market orders')} · <b>${num(r.n)} / ${num(r.total)}</b></p>
      <div class="quantiles">${[50,90,95,99].map(p=>`<div><small>P${p}</small><strong>${ms(r['p'+p])}</strong></div>`).join('')}</div>
      ${pair('≥ '+ms(500),share(r.over500))}${pair('≥ '+ms(1000),share(r.over1000))}
      ${r.n<100?`<small class="warn">${r.n?t('Мало наблюдений для устойчивой оценки P99.','Too few observations for a stable P99.'):
        t('Нет пригодных наблюдений.','No usable observations.')}</small>`:''}
    </section>
  </div>
  <section class="card order-notes">
    ${r.reasons.size?`<div class="reason-list"><b>${t('Исключены','Excluded')} · ${num(counts[6])}</b>
      ${[...r.reasons].map(([key,n])=>`<button data-k="bin" data-v="reason-${key}" aria-pressed="${filter==='reason-'+key}">${reasons[key]} · ${num(n)}</button>`).join('')}</div>`:''}
    <p>${t('Наблюдения по истории MT5 · setup-fill-v1. Каждый ордер учтён один раз. Полнота истории, версия, SET и сессия не подтверждены. Доли рассчитаны по отметкам снимка. Сдвиг не проверялся. Время ответа и пинг недоступны.',
      'MT5 history observations · setup-fill-v1. Each order counts once. Coverage, version, SET and session unverified. Shares describe snapshot timestamps only. No shift test, reply time or ping.')}</p>
  </section>`+
    (list.length?table(esc(range),[t('Ордер','Order'),fields[state.interval],t('Регистрация MT5','MT5 setup'),t('Операция','Operation'),
      t('Лоты','Lots'),t('Исполнений','Fills'),t('Статус','State'),t('Владелец','Owner'),t('Источник','Origin')],
      sliced(list).map(({row:o,value,reason})=>{
        const link=o.pid?`data-k="position" data-v="${o.pid}" data-order="${o.id}"`:'';
        return `<tr ${link}><td>${link?`<button class="rowOpen" ${link}>#${o.id}</button>`:'#'+o.id}</td>
          <td class="${value>=500?'warn':''}">${ms(value)}${reason?' · '+reasons[reason]:''}</td>
          <td>${esc(o.setup)}</td><td>${esc(o.sym)} · ${o.side||'—'} · ${legs[o.leg]}</td><td>${esc(o.volume)}</td><td>${num(o.fills)}</td>
          <td>${outcomes[o.status]}</td>
          <td>${o.ea?esc(owner(o.ea)):'N/A'}</td><td>${esc(reasonName(o.origin)??'N/A')}</td></tr>`;
      }).join(''),list.length,filter==='all'?'':button('bin','all',t('Показать все','Show all'))):'');
}
