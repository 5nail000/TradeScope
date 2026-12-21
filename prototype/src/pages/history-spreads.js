/* HISTORY-11. The latency plan stays fixed when the quote stream changes. */
function spreadOptions(){
  return [...(hasPrices?[['price',t('Цена покупки','Buy price')]]:[]),['stable',t('Стабильный спред','Stable spread')],['wide',t('Расширение','Widening')],
    ['gaps',t('Пропуски','Gaps')]];
}

function spreadDetail(id){
  const scenario=spreadOptions().find(([key])=>key===state.spreadCase)[1];
  const row=caseOrders[state.spreadCase].get(id);
  return `<p>${scenario} · ${t('спред в пунктах','spread in points')}
    ${row?quotePrice(row.setup)+' → '+quotePrice(row.first):'N/A'}</p>`+(hasPrices?priceDetail(row?.prices):'');
}

function orderStream(items){
  const series=caseOrders[state.spreadCase];
  const paired=items.filter(({row})=>{
    const r=series.get(row.id);
    return r?.setup!=null&&r.first!=null;
  }).length;
  const controls=`<div class="order-stream">
    <div class="report-tabs">${tabs('spreadCase',spreadOptions())}</div>
    <small>${t('Учебные котировки · обе пары в списке','Synthetic quotes · both pairs in list')} · ${num(paired)} / ${num(items.length)}.
      ${t('Спред до регистрации и до первой сделки, в пунктах.','Spread before setup and first fill, in points.')}
      ${hasPrices?t('Плюс означает ухудшение относительно цены до регистрации. Цена запроса неизвестна.',
        'Positive means worse than the pre-setup quote. Request price unknown.'):''}</small></div>`;
  const headers=[t('Спред, пт','Spread, pt')];
  if(hasPrices)headers.push(t('От цены до регистрации, пт','Vs. pre-setup quote, pt'));
  function cells(id){
    const row=series.get(id);
    const spread=row?quotePrice(row.setup)+' → '+quotePrice(row.first):'N/A';
    const total=row?.prices?.total;
    return `<td class="order-spread">${spread}</td>`+
      (hasPrices?`<td class="order-price ${total==null?'':tone(-Number(total))}">${quotePrice(total,true)}</td>`:'');
  }
  return {controls,headers,cells};
}

function spreadContext(block,jump){
  const windows=H.spreadCases[state.spreadCase].windows, w=windows[block];
  const unit=t(' пт',' pt'), reasons=quoteReasons();
  const max=Math.max(1,...Object.values(H.spreadCases).flatMap(c=>c.windows.flatMap(b=>[Number(b.setup),Number(b.first)])));
  const points=(n,signed=false)=>n==null?'N/A':quotePrice(n,signed)+unit;
  function bars(index){
    const b=windows[index];
    const bar=(label,value)=>`<span class="spread-line"><small>${label}</small>
      <i class="meter" aria-hidden="true"><i style="width:${100*Number(value)/max}%"></i></i>
      <b>${quotePrice(value)}</b></span>`;
    return `<span class="spread-caption">${t('Спред · P50, пт','Spread · P50, pt')}<small>${b.n}/${b.total}</small></span>
      ${bar(t('Регистрация','Setup'),b.setup)}${bar(t('Исполнение','First fill'),b.first)}`;
  }
  function issue(row){
    return row.reasons.map((key,i)=>key==='ok'?'':(i?t('Исполнение','First fill'):t('Регистрация','Setup'))+' · '+reasons[key])
      .filter(Boolean).join(' / ');
  }
  const groups=new Map();
  for(const [id,row] of Object.entries(w.rows)){
    const why=issue(row);
    if(!why)continue;
    if(!groups.has(why))groups.set(why,[]);
    groups.get(why).push(id);
  }
  const gaps=[...groups].map(([why,ids])=>`<div>${why} · ${ids.length} ${jump(ids[0],'#'+ids[0])}</div>`).join('');
  const summary=`<section class="card spread-summary">
    <div class="heading"><h2>${t('Спред до регистрации и перед первым исполнением','Spread before setup and first fill')}</h2>
      <small>${t('Оба спреда известны','Both spreads available')} · ${w.n}/${w.total}</small></div>
    <div class="spread-values">
      <div><small>${t('Медианы спреда','Median spreads')}</small><strong>${points(w.setup)} → ${points(w.first)}</strong></div>
      <div><small>${t('Медиана изменений по ордерам','Median of per-order changes')}</small><strong>${points(w.change,true)}</strong></div>
      <div><small>${t('Спред вырос','Spread widened')}</small><strong>${w.n?w.wider+' / '+w.n:'N/A'}</strong></div>
    </div>
    ${gaps?`<div class="spread-gaps"><b>${t('Вне сравнения спреда','Excluded from spread comparison')}</b>${gaps}</div>`:''}
    <p>${w.wider?t('В этом примере снизился Bid. Ask и цена покупки остались прежними.',
      'In this example Bid fell. Ask and the buy price stayed the same.') : ''}
      ${t('Сравниваем одни и те же ордера. Пропуски цен не меняют расчёт задержки. Нажмите номер ордера для проверки Bid/Ask.',
      'Both medians use the same orders. Missing prices do not affect latency. Select an order number to inspect Bid/Ask.')}
      ${t('Учебный пункт','Synthetic point')} = ${quotePrice(H.point)} · ${t('Возраст до','Age up to')} ${H.maxAgeMs} ${t('мс','ms')}.</p>
  </section>`;
  function cells(id){
    const row=w.rows[id];
    if(!row)return '<td>N/A</td><td>N/A</td><td>N/A</td>';
    const why=issue(row);
    return `<td>${quotePrice(row.setup)}</td><td>${quotePrice(row.first)}</td>
      <td class="${why?'warn':''}">${why||t('Учтён','Included')}</td>`;
  }
  const prices=hasPrices?priceContext(w,jump):null;
  return {bars,summary:(prices?.summary||'')+summary,cells:id=>(prices?prices.cells(id):'')+cells(id),
    headers:[...(prices?.headers||[]),t('Регистрация, пт','Setup, pt'),t('Исполнение, пт','First fill, pt'),t('Спред','Spread')]};
}
