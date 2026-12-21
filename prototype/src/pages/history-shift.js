/* HISTORY-09. Only synthetic reports carry predeclared shift-lab-v1 windows. */
function windowMetrics(base,w,delta,name,ms,change,share){
  const pick=(period,key,label,active=true)=>{
    const value=(period.index?'current':'base')+'.'+key;
    return active?`<button data-k="windowOrders" data-v="${value}" aria-pressed="${value===state.windowOrders}">
      ${label} ${icon('arrow')}</button>`:`<span>${label}</span>`;
  };
  const coverage=p=>pick(p,'all',p.n+'/'+p.total)+
    (p.excluded.length?pick(p,'excluded',t('Вне расчёта','Excluded')+' · '+p.excluded.length):'');
  const points=v=>v==null?'N/A':(v>0?'+':'')+num(v)+t(' п.п.',' pp');
  const ratio=(p,key,limit)=>pick(p,limit,share(p[key]),p[key].hits.length>0);
  return `<section class="card window-compare">
    <div class="heading"><h2>${t('Сравнение с базой','Against baseline')}</h2>
    <small>${t('Малая выборка','Small sample')}</small></div>
    <div class="window-line"><small>${t('Период','Period')}</small><b>${name(0)}</b><b>${name(w.index)}</b><b>Δ</b></div>
    <div class="window-line"><small>${t('Учтено','Included')}</small><div>${coverage(base)}</div><div>${coverage(w)}</div><span>—</span></div>
    <div class="quantiles">${[50,90,95,99].map(n=>{
      const key='p'+n;
      return `<div class="window-line"><small>P${n}</small><span>${ms(base[key])}</span><strong>${ms(w[key])}</strong><span>${change(delta[key])}</span></div>`;
    }).join('')}</div>
    ${[500,1000].map(limit=>{
      const key='at_least_'+limit;
      return `<div class="window-line"><small>≥ ${ms(limit)}</small>${ratio(base,key,limit)}${ratio(w,key,limit)}<b>${points(delta[key])}</b></div>`;
    }).join('')}
    <small>${t('Числа со стрелкой открывают ордера. Изменения рассчитаны только для полных окон. Для долей также нужны однозначные сравнения с порогом.',
      'Use the arrows to inspect orders. Changes require complete windows. Share changes also require unambiguous threshold comparisons.')}</small>
  </section>`;
}

function shiftReport(){
  const study=H.studies[state.series], windows=study.windows, target=study.target;
  const w=windows[Number(state.block)], baseline=windows[0];
  const clock=id=>H.timing[id].setup.slice(11,16);
  const name=i=>i?t('Окно ','Window ')+i:t('База','Baseline');
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const change=v=>v==null?'N/A':(v>0?'+':'')+ms(v);
  const share=q=>q.denominator?q.hits.length+'/'+q.denominator+' · '+
    q.fraction.toLocaleString(locale(),{style:'percent',maximumFractionDigits:2}):'N/A';
  const fields={context:t('нет данных серии','missing series context'),account:t('счёт','account'),method:t('другой метод','different method'),
    operation:t('тип операции','operation'),side:t('сторона','side'),symbol:t('символ','symbol'),
    lots:t('объём','lots'),ea:'EA',version:t('версия','version'),settings:'SET',
    session:t('сессия','session'),owner:t('владелец','owner'),time:t('время','timing')};
  const reason=item=>item.fields.map(key=>fields[key]).join(', ');
  const {period,ids,delta,filter}=HistoryOrders.windowComparison(baseline,w,state.windowOrders);
  const rejected=new Map(period.excluded.map(item=>[item.ticket,reason(item)]));
  const result=!baseline.complete?t('Сравнение недоступно','Comparison unavailable'):
    !w.complete?t('Окно неполное','Incomplete window'):
    !w.index?t('База зафиксирована','Baseline fixed'):
    w.shift?t('Устойчивый сдвиг','Sustained shift'):
    w.delta>=500?t('Рост в одном окне','Rise in one window'):t('Сдвига нет','No shift');
  const note=!baseline.complete?t('Нет сопоставимой базы. Проверьте данные назначения советника.','No comparable baseline. Check the EA deployment details.'):
    !w.complete?t('Для сравнения нужны 20 из 20. Последовательность прервана.','Comparison requires 20 of 20. The streak was interrupted.'):
    !w.index?t('Это исходные 20 ордеров для всех следующих сравнений.','These 20 orders are the reference for later windows.'):
    w.shift?t('Прирост ≥ 500 мс в окнах ','Increase ≥ 500 ms in windows ')+w.evidence.join(t(' и ',' and '))+'.':
    w.delta>=500?t('Нужно ещё одно полное окно с ростом ≥ 500 мс.','One more complete window with a rise of ≥ 500 ms is required.'):
    t('Рост медианы относительно базы меньше 500 мс.','Median increase from baseline is below 500 ms.');
  const jump=(id,label)=>`<button class="rowOpen" data-k="position" data-v="${shiftOrders.get(id).pid}" data-order="${id}">${label}</button>`;
  const spreads=hasSpreads?spreadContext(w.index,jump):null;
  const max=Math.max(1000,...windows.map(b=>b.p50??0));
  const cards=windows.map(b=>`<button data-k="block" data-v="${b.index}" aria-pressed="${b.index===w.index}">
    <span><b>${name(b.index)}</b><small>${b.n}/20</small></span>
    <small>${clock(b.orders[0])} – ${clock(b.orders.at(-1))} · MT5</small>
    <strong>${ms(b.p50)}</strong>
    <span class="meter"><i class="${!b.complete?'invalid':b.delta>=500?'warn':''}" style="width:${100*(b.p50??0)/max}%"></i></span>
    <span>${b.index?'Δ '+change(b.delta):'P50'}<b class="warn">${b.outliers.length?t('≥ 1 с × ','≥ 1 s × ')+b.outliers.length:''}</b></span>
    ${spreads?spreads.bars(b.index):''}
    </button>`).join('');
  const rowSpreads=spreads&&period!==w?spreadContext(period.index,jump):spreads;
  const items=ids.sort((a,b)=>Number(rejected.has(b))-Number(rejected.has(a))||
    (H.timing[b].first_ms??-1)-(H.timing[a].first_ms??-1));
  const body=items.map(id=>{
    const row=shiftOrders.get(id);
    return `<tr data-k="position" data-v="${row.pid}" data-order="${id}">
      <td>${jump(id,'#'+id)}</td><td>${ms(row.first_ms)}</td>
      ${rowSpreads?rowSpreads.cells(id):''}
      <td class="${rejected.has(id)||period.outliers.includes(id)?'warn':''}">${rejected.has(id)?t('Исключён · ','Excluded · ')+rejected.get(id):
        period.outliers.includes(id)?t('Отдельное событие ≥ 1 с','Individual event ≥ 1 s'):t('Учтён','Included')}</td>
      <td>${esc(row.setup)}</td><td>${row.fills}</td><td>${row.pid}</td></tr>`;
  }).join('');
  return `<section class="card shift-study">
    <div class="heading"><h2>${t('До первого исполнения','Time to first fill')}</h2><small>DEMO · shift-lab-v1</small></div>
    <div class="report-tabs">${spreads?tabs('spreadCase',spreadOptions()):tabs('series',[['shift',t('Рост медианы','Median rise')],['isolated',t('Одна секунда','Single spike')],
      ['partial',t('Другой метод','Method mismatch')],['unknown',t('Нет назначения','Missing deployment')]])}</div>
    <p>${displayDate(H.timing[w.orders[0]].setup.slice(0,10))} · ${esc(target.account)} · ${esc(target.ea)} · Magic ${esc(study.magic)} ·
      ${esc(target.symbol)} · ${t('Вход','Entry')} ${esc(target.side)} · ${esc(target.lots)} ${t('лота','lots')} ·
      ${state.series==='unknown'?t('Версия, SET и сессия неизвестны','Version, SET and session unknown'):esc(target.version)+' · SET '+esc(target.settings)+' · '+esc(target.session)}</p>
    <div class="shift-verdict" role="status"><small>${name(w.index)}</small>
      <h2 class="shift-result">${result}${w.index&&w.delta!=null?' · '+change(w.delta):''}</h2></div>
    <div class="shift-windows${spreads?' spread-windows':''}">${cards}</div>
    <p>${t('Выберите окно, чтобы увидеть результат на момент его закрытия. Сравниваем медиану каждого полного окна из 20 ордеров с базой. Для сдвига нужен рост минимум на 500 мс в двух окнах подряд.',
      'Select a window for the result at its close. Each complete window of 20 orders is compared to the baseline median. A shift requires a rise of at least 500 ms in two consecutive windows.')}</p>
  </section>
  ${spreads?spreads.summary:''}
  <div class="split shift-facts">
    <section class="card">
      <small>${t('На конец периода','As of window close')} · ${name(w.index)} · ${clock(w.orders.at(-1))} MT5</small>
      <h2 class="shift-note">${note}</h2>
      <div class="spikes"><b>${t('События ≥ 1 с','Events ≥ 1 s')} · ${w.at_least_1000.denominator?w.outliers.length:'N/A'}</b>
      ${w.outliers.map(id=>jump(id,'#'+id+' · '+ms(H.timing[id].first_ms))).join('')}</div>
      ${w.excluded.length?`<div class="excluded warn">${t('Исключено','Excluded')} · ${w.excluded.length}
        ${w.excluded.length===1?jump(w.excluded[0].ticket,'#'+w.excluded[0].ticket):''} · ${[...new Set(rejected.values())].join(' / ')}</div>`:''}
      <p>${t('Учебный пинг','Synthetic ping')} · ${ms(study.ping_us==null?null:study.ping_us/1000)}.
        ${spreads?t('Время ответа и причина задержки неизвестны.','Reply time and cause unknown.'):
        t('Спред и время ответа недоступны. Причина задержки неизвестна.','Spread and reply time unavailable. Cause unknown.')}</p>
    </section>
    ${w.index?windowMetrics(baseline,w,delta,name,ms,change,share):`<section class="card">
      <div class="heading"><h2>${name(w.index)} · ${w.n}/20</h2><small>${t('Малая выборка','Small sample')}</small></div>
      <div class="quantiles">${[50,90,95,99].map(p=>`<div><small>P${p}</small><strong>${ms(w['p'+p])}</strong></div>`).join('')}</div>
      ${pair('≥ '+ms(500),share(w.at_least_500))}${pair('≥ '+ms(1000),share(w.at_least_1000))}
    </section>`}
  </div>`+table(t('Ордера','Orders')+' · '+name(period.index)+
    (filter==='all'?'':filter==='excluded'?t(' · Вне расчёта',' · Excluded'):' · ≥ '+ms(Number(filter))),[t('Ордер','Order'),t('По истории','History interval'),
    ...(spreads?spreads.headers:[]),spreads?t('Задержка','Latency'):t('Для сравнения','Comparison'),
    t('Регистрация MT5','MT5 setup'),t('Исполнений','Fills'),t('Позиция','Position')],body,items.length,
      state.windowOrders==='current.all'||!w.index?'':button('windowOrders','current.all',t('Все ордера окна','All window orders')));
}
