/* Exact whole-export search. Keep the query in the open document only. */
function bindUnfilledOrders(){
  for(const group of root.querySelectorAll('.unfilled-orders')){
    const list=group.querySelector('div'),size=25;
    group.ontoggle=()=>{
      if(!group.open||list.childElementCount)return;
      // Whole export, including undated records. Do not infer status from a missing deal.
      const matches=orders.filter(o=>!o.fills&&o.status===group.dataset.status)
        .sort((a,b)=>(b.time??-1)-(a.time??-1)||b.id.length-a.id.length||b.id.localeCompare(a.id));
      function show(offset,focus){
        const end=Math.min(matches.length,offset+size);
        list.innerHTML=`<small>${t('Весь снимок · регистрация MT5 · без фильтров','Entire snapshot · MT5 setup · unfiltered')}</small>
          <div class="unfilled-page">
            <button class="filter" ${offset?'':'disabled'}>${t('Назад','Previous')}</button>
            <span role="status">${num(offset+1)}–${num(end)} / ${num(matches.length)}</span>
            <button class="filter" ${end<matches.length?'':'disabled'}>${t('Далее','Next')}</button>
          </div>
          ${matches.slice(offset,end).map(o=>`<div class="pair" data-order="${esc(o.id)}">
            <span>#${esc(o.id)} · ${esc(o.sym||'N/A')} · ${esc(o.volume)} ${t('лота','lots')}</span>
            <time>${esc(o.setup||'N/A')}</time></div>`).join('')}`;
        const [prev,next]=list.querySelectorAll('button');
        prev.onclick=()=>show(offset-size,'prev');
        next.onclick=()=>show(end,'next');
        if(focus){
          const target=focus==='prev'?prev:next;
          (target.disabled?(target===prev?next:prev):target).focus({preventScroll:true});
        }
      }
      show(0);
    };
  }
}

function lookupForm(){
  const title=t('Поиск по номеру MT5','Find by MT5 ID');
  return `<details class="ticket-lookup"><summary>${title}</summary>
    <small>${t('Позиция, сделка или ордер · вся выгрузка без фильтров','Position, deal or order · entire export without filters')}</small>
    <form autocomplete="off">
      <input type="search" inputmode="numeric" aria-label="${title}" placeholder="${t('Введите номер','Enter ID')}">
      <button type="submit" class="primary">${t('Найти','Find')}</button>
    </form><div role="status"></div></details>`;
}

function lookupResults(query){
  const result=HistoryOrders.ticketMatches(query,rows,byPosition,H.timing);
  if(!result)return t('Введите номер от 1 до 18446744073709551615 без ведущих нулей.',
    'Use digits from 1 to 18446744073709551615 without leading zeros.');
  const {id,position,deal,orderFills,record}=result;
  const links=[];
  const link=(kind,title,r,attrs,extra='')=>{
    links.push(`<button type="button" class="rowOpen" data-match="${kind}" data-v="${esc(r.pid)}" ${attrs}>
      <b>${title} #${esc(id)}</b> · ${esc(r.sym)} · ${esc(owner(r.ea))}
      <small>${esc(r.ts)} MT5${extra}</small></button>`);
  };
  if(position)link('position',t('Позиция','Position'),position,'data-k="costPosition"');
  const fillLink=r=>`data-k="bookingFill" data-deal="${esc(r.id)}"`;
  if(deal)link('deal',t('Сделка','Deal'),deal,fillLink(deal));
  for(const fills of orderFills.values()){
    const r=fills[0];
    const attrs=record?`data-k="position" data-order="${esc(id)}"`:fillLink(r);
    link('order',t('Ордер','Order'),r,attrs,` · ${t('Позиция','Position')} #${esc(r.pid)} · ${t('исп.','fills')} ${num(fills.length)}`);
  }
  if(record&&!orderFills.size){
    links.push(`<div data-match="unfilled"><b>${t('Ордер','Order')} #${esc(id)}</b> · ${esc(record.symbol)}
      · ${orderOutcomes()[record.status]}<small>${esc(record.setup||'N/A')} MT5 ·
      ${t('Нет исполнений в выгрузке','No fills in export')}</small></div>`);
  }
  return links.join('')||t('Совпадений в этом снимке нет.','No matches in this snapshot.');
}

function bindLookup(previous){
  const lookup=root.querySelector('.ticket-lookup');
  const form=lookup.querySelector('form'),input=form.querySelector('input'),results=lookup.querySelector('[role=status]');
  function search(){results.innerHTML=lookupResults(input.value);}
  form.onsubmit=e=>{e.preventDefault();search();};
  input.oninput=()=>{results.textContent='';};
  if(previous){
    lookup.open=true;
    input.value=previous.querySelector('input').value;
    if(previous.querySelector('[role=status]').hasChildNodes())search();
  }
  lookup.ontoggle=()=>{
    if(!lookup.open){input.value='';results.textContent='';}
  };
}
