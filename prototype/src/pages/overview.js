const sumCash = rows=>rows.reduce((s,x)=>s+x.cash,0);
function stats(rows) {
  let total=0,peak=0,dd=0;
  const times=[];
  for(const d of rows) {
    total+=d.cash; peak=Math.max(peak,total); dd=Math.max(dd,peak-total);
    const lag=lagFor(d);
    if(lag!==null) times.push(lag);
  }
  times.sort((a,b)=>a-b);
  return {total,dd,wins:rows.filter(d=>d.cash>0).length,
    p95:times[Math.ceil(times.length*.95)-1]??null,measured:times.length};
}
function overview(view) {
  const rows=view.rows, s=stats(rows), missing=rows.length-s.measured;
  const metric=(title,val,sub,style='',action='all')=>`<button class="metric card" data-action="${action}">
    <span>${title} ${icon('arrow')}</span><strong class="${style}">${val}</strong><small>${sub}</small></button>`;
  const rate=(100*s.wins/rows.length).toLocaleString(t('ru-RU','en-US'),{maximumFractionDigits:1})+'%';
  const funds=amount(view.accountCash,true)+' USD';
  const bars=state.breakdown==='groups'?view.groups.map(g=>({id:g.id,label:groupName(g.id),cash:g.cash})):
    [...new Set(rows.map(r=>r.ea))].map(id=>({id,label:id,cash:sumCash(rows.filter(r=>r.ea===id))}));
  bars.sort((a,b)=>b.cash-a.cash);
  const max=Math.max(1,...bars.map(x=>Math.abs(x.cash)));
  const shift=rows.filter(d=>d.kind==='shift');
  const cohort=shift.length===60;
  return `<div class="metrics">
   ${metric(t('Чистый результат','Realized net')+' · USD',amount(s.total,true),t('Весь счёт ','Full account ')+funds,tone(s.total))}
   ${metric(t('Прибыльные выходы','Winning exits'),rate,t('Из ','Of ')+rows.length+t(' выходов',' exits')+' · '+s.wins+' '+t('в плюс','wins'),'','winners')}
   ${metric(t('Просадка по проводкам','Realized drawdown')+' · USD',amount(-s.dd),t('От пика внутри периода','From peak in period'),'down','dd')}
   ${metric(t('Исполнение P95','Execution P95'),latency(s.p95),s.measured+'/'+rows.length+' · '+t('регистрация → сделка','registration → fill'),s.p95>=500?'warn':'','execution')}
  </div>
  <div class="split">
   <section class="card curve"><div class="heading"><h2>${state.curve==='fees'?t('Комиссии','Commissions'):state.curve==='cash'?t('Динамика результата','Cumulative result'):t('Просадка','Drawdown')}</h2>
   ${tabs('curve',[['cash',t('Итог','Net')],['drawdown',t('Просадка','Drawdown')],['fees',t('Комиссии','Fees')]],state.curve)}</div>
   <div class="caption">${state.curve==='fees'?
     `<b class="warn">${amount(rows.reduce((v,r)=>v+r.commission,0),true)} USD</b> ${t('Уже включены в итог','Already included in net')}`:
     `<i class="dot ${state.curve==='cash'?'positive':'negative'}"></i>${t('Закрытые операции · USD','Closed transactions · USD')}`}</div>
   ${curve(rows,view.filter.start,view.filter.end,state.curve)}</section>
   <section class="card contribution"><div class="heading"><h2>${t('Вклад','Contribution')} <small>USD</small></h2>
   ${tabs('breakdown',[['ea',t('Советники','Advisors')],['groups',t('Группы','Groups')]],state.breakdown)}</div>
   <div class="bars">${bars.map(b=>`<button class="bar" data-action="${state.breakdown==='groups'?'group':'ea'}" data-value="${esc(b.id)}">
     <span>${esc(b.label)}</span><span class="meter"><i class="${tone(b.cash)}" style="width:${Math.abs(b.cash)*100/max}%"></i></span>
     <b class="${tone(b.cash)}">${amount(b.cash,true)}</b></button>`).join('')}</div>
   <small class="note">${state.breakdown==='groups'?t('В нескольких группах · ','In multiple groups · ')+view.overlap.length:t('По убыванию результата','Ordered by realized result')}</small>
   </section>
  </div>
  <div class="signals">
   <button data-action="versions">${icon('advisor')}<b>${t('Версии и SET','Versions and SET')}</b><span>${t('Тестер','Backtest')}</span>${icon('arrow')}</button>
   ${cohort?`<button data-action="shift">${icon('activity')}<b>Breakout Pro</b><span>45 → 980 ${t('мс','ms')} · ${t('пинг','ping')} 32 ${t('мс','ms')}</span>${icon('arrow')}</button>`:''}
   <button data-action="quality">${icon('source')}<b>${t('Данные','Coverage')}</b><span>${missing?t('Без метки регистрации · ','Missing registration · ')+missing:t('Все интервалы известны','All intervals observed')}</span>${icon('arrow')}</button>
  </div>`;
}
function table(rows,limit) {
  const heading=`<div class="heading"><h2>${t('Операции','Transactions')} <small>${rows.length}</small></h2>
    <div class="tools">${state.route==='overview'?`<small>${t('Только таблица','Table only')}</small>`:''}${tabs('result',[['all',t('Все','All')],['wins',t('Прибыль','Wins')],['losses',t('Убыток','Losses')]],state.result)}</div></div>`;
  if(!rows.length) return `<section class="card book">${heading}
    <div class="empty" role="status"><h2>${t('Нет операций в таблице','No matching transactions')}</h2>
    ${state.query||state.result!=='all'||state.bucket!=null?`<button data-action="reset-table" class="primary">${t('Сбросить только фильтры таблицы','Reset table filters only')}</button>`:
      `<p>${t('Попробуйте другой период.','Try another period.')}</p>`}</div></section>`;
  const maxPage=Math.ceil(rows.length/limit);
  const page=Math.min(state.page,maxPage-1);
  const field=state.sort;
  const read=r=>field==='lag'?lagFor(r):r[field];
  const sorted=[...rows].sort((a,b)=>{
    const x=read(a),y=read(b);
    if(x==null || y==null) return (x==null)-(y==null);
    return (x<y?-1:x>y?1:0)*state.dir;
  });
  const button=(key,name)=>`<th><button data-action="sort" data-value="${key}">${name} ${field===key?state.dir===1?'↑':'↓':'↕'}</button></th>`;
  return `<section class="card book">${heading}
    <div class="scroll"><table><thead><tr>${button('time',t('Время','Time')+' UTC+3') }${button('ea',t('Советник','Advisor'))}
      ${button('symbol',t('Символ','Symbol'))}<th>${t('Сторона','Side')}</th>${button('volume',t('Лоты','Lots'))}
      ${button('lag',t('Исполнение','Execution'))}${button('cash',t('Итог','Net')+' USD')}<th></th></tr></thead>
    <tbody>${sorted.slice(page*limit,(page+1)*limit).map(r=>`<tr data-row="${r.id}"><td><button class="rowOpen" data-action="position" data-value="${r.id}">${dateLabel(r.time,true)}</button></td><td>${r.ea}</td><td>${r.symbol}</td><td><span class="tag ${r.side}">${r.side}</span></td>
    <td>${amount(r.volume)}</td><td class="${lagFor(r)>=500?'warn':''}">${latency(lagFor(r))}</td><td class="${tone(r.cash)}">${amount(r.cash,true)}</td><td>${icon('arrow')}</td></tr>`).join('')}</tbody></table></div>
    <div class="pages"><button data-action="previous" aria-label="${t('Назад','Previous')}" ${page===0?'disabled':''}>‹</button>${page+1} / ${maxPage}<button data-action="next" aria-label="${t('Далее','Next')}" ${page+1>=maxPage?'disabled':''}>›</button></div></section>`;
}
