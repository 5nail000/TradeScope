/* HISTORY-12. The report keeps the unit and denominator visible for each comparison. */
const priceKeys=['movement','residual','total'];
function priceLabels(){
  const side=H.studies[state.series].target.side==='BUY'?'Ask':'Bid';
  return [t('Движение ','Movement of ')+side,t('Отклонение от ','Fill vs. ')+side,
    t('От цены до регистрации','Vs. pre-setup quote')];
}
function priceDetail(row){
  if(!row)return '';
  if(row.ambiguous)return `<p>${t('N/A · Порядок первых сделок неизвестен','N/A · First fill order unknown')}</p>`;
  const labels=priceLabels();
  return `<div class="price-detail"><b>${t('Первая сделка · пункты','First fill · points')}</b>
    ${priceKeys.map((key,i)=>pair(labels[i],quotePrice(row[key],true))).join('')}</div>`;
}

function priceContext(w,jump){
  const labels=priceLabels(), unit=t(' пт',' pt');
  const example=Object.keys(w.rows).find(id=>w.rows[id].prices?.movement!=null);
  const max=Math.max(1,...H.spreadCases[state.spreadCase].windows.flatMap(b=>
    priceKeys.map(k=>Math.abs(Number(b.prices[k])))));
  const metric=(key,i)=>{
    const value=w.prices[key], width=50*Math.abs(Number(value))/max;
    return `<div><small>${labels[i]}</small>
      <strong class="${tone(-Number(value))}">${value==null?'N/A':quotePrice(value,true)+unit}</strong>
      <span class="price-scale" aria-hidden="true"><i style="left:${value<0?50-width:50}%;width:${width}%"
        class="${tone(-Number(value))}"></i></span></div>`;
  };
  const summary=`<section class="card price-summary">
    <div class="heading"><h2>${t('Цена первой сделки · медианы','First fill price · medians')}</h2>
      <small>${t('Полные данные','Complete orders')} · ${w.prices.n}/${w.total}</small></div>
    <div class="spread-values">${priceKeys.map(metric).join('')}</div>
    <p>${example?jump(example,t('Разобрать ордер #','Inspect order #')+example):
      t('Нет ордеров с обеими котировками.','No orders with both quotes.')}
      ${t('Плюс — хуже, минус — лучше. Медианы рассчитаны отдельно на одних и тех же ордерах. Цена запроса неизвестна.',
        'Positive is worse, negative is better. Medians are calculated independently on the same orders. Request price unknown.')}</p>
  </section>`;
  const cells=id=>priceKeys.map(key=>{
    const v=w.rows[id]?.prices?.[key];
    return `<td class="${v==null?'':tone(-Number(v))}">${quotePrice(v,true)}</td>`;
  }).join('');
  return {summary,cells,headers:labels.map(s=>s+','+unit)};
}
