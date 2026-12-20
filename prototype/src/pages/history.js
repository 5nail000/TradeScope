/* Private snapshot. All chart coordinates use the unshifted source clock. */
const root=document.querySelector('#app'),panel=document.querySelector('#detail');
const H=historyData, Market={day:86400000}, day=Market.day;
const stamp=s=>Date.parse(s.replace(' ','T')+'Z');
const iso=n=>new Date(n).toISOString().slice(0,10);
const rows=H.rows.map(([ts,id,order,pid,ea,sym,side,entry,reason,magic,lots,price,gross,commission,swap,fee,cash])=>
  ({time:stamp(ts),ts,id,order,pid,ea,sym,side,entry,reason,magic,lots,price,gross,commission,swap,fee,cash}));
const opened=H.positions.map(([pid,ea,sym,side,lots,price,mark,profit,swap])=>
  ({pid,ea,sym,side,lots,price,mark,profit,swap,cash:profit+swap}));
const byPosition=new Map();
for(const d of rows){
  if(!byPosition.has(d.pid))byPosition.set(d.pid,[]);
  byPosition.get(d.pid).push(d);
}
const liveById=new Map(opened.map(p=>[p.pid,p]));
const first=iso(rows[0].time),last=H.captured.slice(0,10);
const orders=HistoryOrders.index(H.timing||{},rows);
const hasStudy=!!(H.synthetic&&H.studies&&H.timing);
const shiftOrders=hasStudy?new Map(orders.map(r=>[r.id,r])):null;
const studying=()=>hasStudy&&state.page==='orders'&&state.orderView==='study';
const orderStart=orders.reduce((min,r)=>r.setup&&r.setup.slice(0,10)<min?r.setup.slice(0,10):min,first);
const init=()=>({page:'home',orderView:'distribution',series:'shift',block:'2',
  interval:'first_ms',bin:'all',leg:'',direction:'',volume:'',outcome:'',scope:'ea',monthView:'summary',focusMonth:'',ledger:'fills',bucket:'closed',positionSort:'time',positionDir:-1,period:'all',back:0,selected:[],ea:'',sym:'',exit:'',start:first,end:last,mode:'cash',rank:'best',sort:'cash',dir:-1,offset:0});
let state=init(),en=false,light=false;
if(H.synthetic&&H.previewOrders&&H.timing)Object.assign(state,{page:'orders',scope:'all',start:orderStart});
if(hasStudy)state.orderView='study';
const trail=[];
function remember(){
  trail.push({...state,selected:[...state.selected],scroll:window.scrollY});
}
function returnLink(){
  if(!trail.length)return '';
  const label={months:trail.at(-1).monthView==='days'?t('К календарю','Back to calendar'):t('К сводке по месяцам','Back to monthly results'),
    home:t('К обзору','Back to overview'),rank:t('К рейтингу','Back to ranking')};
  return `<button class="back-view" data-k="returnView">${icon('back')}${label[trail.at(-1).page]}</button>`;
}
function clearMagic(){
  return state.ea?`<button class="more" data-k="allMagic" title="${t('Снять фильтр Magic','Clear magic filter')}">${t('Все Magic','All magic IDs')}</button>`:'';
}
const t=(ru,eng)=>en?eng:ru, locale=()=>t('ru-RU','en-US');
const esc=v=>String(v).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const tone=v=>v<0?'down':v>0?'up':'';
const num=v=>v.toLocaleString(locale());
const amount=(v,sign=false)=>v==null?'N/A':(sign&&v>0?'+':'')+(v<0?'−':'')+
  (Math.abs(v)/100).toLocaleString(locale(),{minimumFractionDigits:2,maximumFractionDigits:2});
const money=v=>`<b class="${tone(v)}">${amount(v,true)}</b>`;
const dateLabel=(ms,time=false,year=false)=>new Date(ms).toLocaleString(locale(),{day:'numeric',month:'short',year:year?'numeric':undefined,hour:time?'2-digit':undefined,minute:time?'2-digit':undefined,timeZone:'UTC'});
const displayDate=s=>dateLabel(Date.parse(s),false,true);
const owner=id=>id==='manual'?t('Вручную','Manual'):nameOf(id);
const reasonName=r=>({0:t('Терминал','Desktop'),1:t('Мобильный','Mobile'),2:'Web',3:t('Советник','Expert'),4:'SL',5:'TP',6:'Stop Out'})[r]??r;
const side=v=>v?'SELL':'BUY';
const sum=(list,field='cash')=>list.reduce((s,x)=>s+x[field],0);
const flowTotal=H.funds.reduce((s,x)=>s+x[1],0);
const eaTotal=sum(rows.filter(x=>x.ea!=='manual')), accountTotal=sum(rows);
const mismatch=rows.filter(r=>r.ea!=='manual'&&r.magic!==r.ea).length;
const unique=(list,k)=>[...new Set(list.map(r=>r[k]))].sort((a,b)=>a.localeCompare(b,'en',{numeric:true}));
const ids=unique(rows,'ea'),symbols=unique(rows,'sym');
const openedOn=new Map(rows.filter(r=>!r.entry).map(r=>[r.pid,r.ts.slice(0,10)]));
const catalog=makeCatalog(rows);
let directory=readDirectory();
const tabs=(key,items)=>`<div class="tabs">${items.map(([id,text])=>`<button data-k="${key}" data-v="${id}" aria-pressed="${state[key]===id}">${text}</button>`).join('')}</div>`;
const select=(key,label,options,fmt=x=>x)=>`<select aria-label="${label}" data-filter="${key}"><option value="">${label}</option>${options.map(x=>`<option value="${esc(x)}" ${state[key]===x?'selected':''}>${esc(fmt(x))}</option>`).join('')}</select>`;
const nav=()=>[['home','overview',t('Обзор','Overview'),t('Обзор','Home')],['months','calendar',t('Месяцы','Months')],
  ['rank','advisor',t('Советники','Advisors'),'EA'],['deals','list',t('Сделки','Deals')],
  ...(H.timing?[['orders','clock',t('Исполнение','Execution'),t('Время','Time')]]:[]),
  ['open','activity',t('Открытые','Open'),t('Открыто','Open')],['audit','source',t('Сверка','Checks')]];
const go=(page,text,cls='')=>`<button class="${cls}" data-k="page" data-v="${page}">${text}</button>`;
const pair=(label,value)=>`<div class="pair"><span>${label}</span><b>${value}</b></div>`;
function totals(list){
  let run=0,peak=0,dd=0;
  for(const d of list){run+=d.cash;peak=Math.max(peak,run);dd=Math.min(dd,run-peak);}
  return {cash:run,dd,gross:sum(list,'gross'),commission:sum(list,'commission'),swap:sum(list,'swap'),fee:sum(list,'fee')};
}
function group(list){
  const map=new Map();
  for(const d of list){
    if(!map.has(d.ea))map.set(d.ea,[]);
    map.get(d.ea).push(d);
  }
  return [...map].map(([ea,items])=>({ea,items,symbols:unique(items,'sym'),count:items.length,...totals(items)}));
}
const belongs=d=>(!state.ea||d.ea===state.ea)&&(!state.sym||d.sym===state.sym)&&
  (state.scope==='all'||(state.scope==='ea'?d.ea!=='manual':d.ea==='manual'));
function calendar(){
  const earliest=state.page==='orders'?orderStart:first;
  const fixed=!['all','custom'].includes(state.period);
  const next=state.back===0||!fixed, prev=!fixed||state.start<=earliest;
  const earlier=state.back?t('Ещё раньше','Earlier'):{
    day:t('Вчера','Yesterday'),week:t('Прошлая неделя','Last week'),month:t('Прошлый месяц','Last month'),
    quarter:t('Прошлый квартал','Last quarter'),year:t('Прошлый год','Last year')
  }[state.period];
  const min=earliest.slice(0,4)+'-01-01';
  return `<section class="calendar">
    ${tabs('period',[['day',t('День','Day')],['week',t('Неделя','Week')],['month',t('Месяц','Month')],
      ['quarter',t('Квартал','Quarter')],['year',t('Год','Year')],['all',t('Всё','All')]])}
    ${fixed?`<div class="ranges">
       <button data-k="older" ${prev?'disabled':''}>‹ ${earlier}</button>
       <button data-k="current" aria-pressed="${!state.back}">${state.period==='day'?t('Сегодня','Today'):t('Текущий период','Current period')}</button>
       <button data-k="newer" ${next?'disabled':''}>${t('Вперёд','Forward')} ›</button></div>`:''}
    <div class="dates"><input aria-label="${t('С','From')}" type="date" min="${min}" max="${last}" data-filter="start" value="${state.start}">–<input aria-label="${t('По включительно','Through')}" type="date" min="${min}" max="${last}" data-filter="end" value="${state.end}"></div>
    ${state.page!=='orders'&&state.start<first?`<small class="warn">${t('Первая сделка в снимке','First deal in snapshot')} · ${displayDate(first)}</small>`:''}
  </section>`;
}
function choosePeriod(unit,back=0){
  const range=unit==='all'?{start:state.page==='orders'?orderStart:first,end:last}:HistoryTools.period(last,unit,back);
  Object.assign(state,{period:unit,back,start:range.start,end:range.end,offset:0});
}
function filters(){
  const dates=state.page!=='open';
  return `<section class="filters">
    ${tabs('scope',[['ea',t('Советники','Advisors')],['manual',t('Вручную','Manual')],['all',t('Весь счёт','Account')]])}
    ${state.scope==='manual'?'':select('ea',t('Все Magic','All magic IDs'),ids.filter(id=>id!=='manual'),owner)}
    ${select('sym',t('Все символы','All symbols'),state.page==='orders'?unique(orders,'sym').filter(Boolean):symbols)}
    ${state.scope!=='manual'?'<button data-k="directory" class="edit-groups">'+icon('advisor')+t('Имена и группы','Names & groups')+'</button>':''}

    ${state.page==='deals'&&state.ledger==='fills'?select('exit',t('Все исполнения','All deals'),['partial','manual','3','4','5','6'],x=>
      x==='partial'?t('Частичные закрытия','Partial exits'):
      x==='manual'?t('Ручные выходы','Manual exits'):t('Выход · ','Exit · ')+reasonName(x)):''}
    <button class="reset" data-k="reset">${t('Сбросить','Reset')}</button></section>${dates?calendar():''}`;
}
function cards(list,stats,groups){
  const card=(label,value,info,color='')=>`<div class="metric card"><span>${label}</span><strong class="${color}">${value}</strong><small>${info}</small></div>`;
  const count=groups.filter(g=>g.ea!=='manual');
  return `<section class="metrics">
   ${card(t('Чистый результат','Net result')+' · USD',amount(stats.cash,true),num(list.length)+t(' торговых сделок',' trading deals'),tone(stats.cash))}
   ${card(t('До издержек','Before costs')+' · USD',amount(stats.gross,true),t('Проведённая прибыль','Booked profit'),tone(stats.gross))}
   ${card(t('Издержки','Costs')+' · USD',amount(stats.cash-stats.gross,true),t('Комиссии, свопы и сборы','Commissions, swaps and fees'))}
   ${count.length?card(t('Прибыльные Magic','Profitable IDs'),count.filter(g=>g.cash>0).length+' / '+count.length,t('По результату проводок','By booked net result')):card(t('Позиций','Positions'),num(new Set(list.map(x=>x.pid)).size),t('С операциями за период','With activity in range'))}
  </section>`;
}
function charts(list,stats,groups){
  const ordered=[...groups].sort((a,b)=>state.rank==='best'?b.cash-a.cash:a.cash-b.cash).slice(0,6);
  const max=Math.max(1,...ordered.map(x=>Math.abs(x.cash)));
  const series=state.mode==='fees'?stats.commission:state.mode==='cash'?stats.cash:stats.dd;
  return `<div class="split">
    <section class="card curve"><div class="heading"><h2>${t('Динамика','Performance')} <small>USD</small></h2>
      ${tabs('mode',[['cash',t('Итог','Net')],['drawdown',t('Просадка','Drawdown')],['fees',t('Комиссии','Commissions')]])}</div>
      <div class="caption">${money(series)} ${state.mode==='drawdown'?t('Максимум по проводкам, без плавающего риска','Peak-to-trough on bookings, excludes open risk'):t('Накопительно по сделкам','Cumulative by deal')}</div>
      ${curve(list,Date.parse(state.start),Date.parse(state.end)+day,state.mode,0)}
    </section>
    <section class="card contribution"><div class="heading"><h2>${t('Вклад','Contribution')} <small>USD</small></h2>
      ${tabs('rank',[['best',t('Лучшие','Top')],['worst',t('Худшие','Bottom')]])}</div>
      <div class="bars">${ordered.map(g=>`<button class="bar" data-k="inspect" data-v="${g.ea}">
        <span class="ea-label" title="${esc(owner(g.ea))}">${esc(owner(g.ea))}</span><span class="meter"><i class="${tone(g.cash)}" style="width:${Math.abs(g.cash)*100/max}%"></i></span>
        ${money(g.cash)}</button>`).join('')}</div>
      <div class="contribution-links">${go('rank',t('Весь рейтинг','Full ranking')+icon('arrow'),'more')}${clearMagic()}</div>
    </section></div>`;
}
function table(title,heads,body,count,more=''){
  const page=state.offset, end=Math.min(page+25,count);
  return `<section class="book card"><div class="heading"><h2>${title} <small>${num(count)}</small></h2>${more}</div>
    <div class="scroll"><table><thead><tr>${heads.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>
    <div class="pages"><button data-k="prev" ${!page?'disabled':''} aria-label="${t('Назад','Back')}">‹</button>
    ${num(page+1)}–${num(end)} / ${num(count)}
    <button data-k="next" ${end===count?'disabled':''} aria-label="${t('Далее','Next')}">›</button></div></section>`;
}
const sortHead=(k,title)=>`<button data-k="sort" data-v="${k}">${title}${state.sort===k?(state.dir>0?' ↑':' ↓'):''}</button>`;
const sliced=list=>list.slice(state.offset,state.offset+25);
const button=(k,v,name)=>`<button class="rowOpen" data-k="${k}" data-v="${v}">${name}</button>`;
function ranking(groups){
  const k=state.sort;
  groups.sort((a,b)=>state.dir*(a[k]-b[k])||a.ea.localeCompare(b.ea));
  return table(t('Результат по Magic','By magic ID'),
    [t('Источник','Origin'),t('Символы','Symbols'),sortHead('count',t('Сделок','Deals')),sortHead('gross',t('Брутто','Gross')),
     sortHead('commission',t('Комиссия','Commission')),sortHead('swap',t('Своп','Swap')),sortHead('cash',t('Чистыми','Net')),sortHead('dd',t('Просадка¹','DD¹'))],
    sliced(groups).map(g=>`<tr data-k="inspect" data-v="${g.ea}"><td>${button('inspect',g.ea,esc(owner(g.ea)))}</td>
      <td title="${esc(g.symbols.join(', '))}">${esc(g.symbols.slice(0,2).join(', '))}${g.symbols.length>2?' +'+(g.symbols.length-2):''}</td>
      <td>${num(g.count)}</td><td>${amount(g.gross)}</td><td>${amount(g.commission)}</td><td>${amount(g.swap)}</td>
      <td>${money(g.cash)}</td><td>${amount(g.dd)}</td></tr>`).join(''),groups.length,
      `<small>${t('Нажмите строку, чтобы открыть сделки','Select a row to see deals')}</small>`)+
    `<small class="note">${t('¹ От пика проведённого результата внутри периода, без плавающей переоценки. Magic может объединять несколько версий советника.',
      '¹ From the peak of booked results in this period, excluding open P/L. A magic ID can cover multiple EA versions.')}</small>`;
}
function calendarMonth(){
  const allowed=HistoryTools.monthly([],state.start,state.end,first,last);
  const index=Math.max(0,allowed.findIndex(b=>b.date===state.focusMonth));
  return {allowed,index,focus:allowed[index]};
}
function dayGrid(list,{allowed,index,focus}){
  const {days,offset,cash}=HistoryTools.daily(list,focus.date,state.start,state.end,first,last);
  const active=days.filter(c=>c.count);
  const wins=active.filter(c=>c.cash>0).length,losses=active.filter(c=>c.cash<0).length;
  const label=new Intl.DateTimeFormat(locale(),{month:'long',year:'numeric',timeZone:'UTC'});
  const weekdays=en?['Mon','Tue','Wed','Thu','Fri','Sat','Sun']:['Пн','Вт','Ср','Чт','Пт','Сб','Вс'];
  const status={empty:t('Нет сделок','No deals'),future:t('После снимка','After snapshot'),
    archive:t('До архива','Before archive'),excluded:t('Вне периода','Outside range')};
  const move=(step,text,arrow)=>`<button data-k="focusMonth" data-v="${allowed[index+step]?.date||''}"
    ${allowed[index+step]?'':'disabled'} aria-label="${text}">${arrow}</button>`;
  const header=`<div class="day-head">
    <div class="month-nav">
      ${move(1,t('Предыдущий месяц','Previous month'),'‹')}
      <select aria-label="${t('Месяц в выборке','Month in selection')}" data-filter="focusMonth">
        ${allowed.map((m,i)=>`<option value="${m.date}" ${index===i?'selected':''}>${label.format(Date.parse(m.date))}</option>`).join('')}
      </select>
      ${move(-1,t('Следующий месяц','Next month'),'›')}
    </div>
    <div class="day-total">${money(cash)} <small>USD · ${t('Чистыми','Net')}</small></div>
    <div class="day-stats"><span>${t('Дней с операциями','Active days')} <b>${active.length}</b></span>
      <span class="up">${t('В плюс','Gains')} ${wins}</span><span class="down">${t('В минус','Losses')} ${losses}</span>
      ${active.length>wins+losses?`<span>${t('В ноль','Flat')} ${active.length-wins-losses}</span>`:''}</div>
  </div>`;
  const cells=days.map((c,i)=>{
    const weekday=weekdays[(offset+i)%7];
    const dayLabel=`<span class="day-number">${i+1} <span>${weekday}</span></span>`;
    const detail=c.count?`${amount(c.cash,true)} USD · ${t('Сделок','Deals')} ${c.count}`:status[c.status];
    const props=`data-date="${c.date}" data-status="${c.status}" title="${displayDate(c.date)} · ${detail}"`;
    if(!c.count)return `<div class="day-cell" ${props}>${dayLabel}<small>${detail}</small></div>`;
    return `<button class="day-cell ${tone(c.cash)||'flat'}" ${props} data-k="dayDeals" data-v="${c.date}"
        aria-label="${displayDate(c.date)} · ${detail}">
      ${dayLabel}<b>${amount(c.cash,true)}</b><small>${t('Сделок','Deals')} ${num(c.count)}</small></button>`;
  }).join('');
  return `<section class="day-sheet card">${header}
    <div class="day-grid">
      ${weekdays.map(name=>`<small class="weekday">${name}</small>`).join('')}
      ${'<span class="day-pad" aria-hidden="true"></span>'.repeat(offset)}${cells}
    </div>
    <small class="day-help">${t('Нажмите день, чтобы открыть его сделки. Учтены комиссии, свопы и сборы. Даты по MT5.',
    'Select a day to view its deals. Includes commissions, swaps and fees. MT5 dates.')}</small></section>`;
}
function months(list){
  const buckets=HistoryTools.monthly(list,state.start,state.end,first,last);
  const max=Math.max(1,...buckets.map(b=>Math.abs(b.cash??0)));
  const label=new Intl.DateTimeFormat(locale(),{month:'long',year:'numeric',timeZone:'UTC'});
  const data=sliced(buckets).map(b=>{
    const title=label.format(Date.parse(b.date));
    const flag=b.partial?` <small class="warn">${t('часть','partial')}</small>`:'';
    const name=esc(title)+flag;
    const attr=b.count?`data-k="monthDeals" data-v="${b.date}"`:'class="inactive"';
    const width=Math.abs(b.cash??0)*50/max;
    const bar=`<div class="zero" aria-hidden="true"><i class="${tone(b.cash)}" style="width:${width}%;left:${b.cash<0?50-width:50}%"></i></div>`;
    return `<tr ${attr}>
      <td>${b.count?button('monthDeals',b.date,name):name}</td>
      <td>${b.count?money(b.cash):'N/A'}</td>
      <td>${b.count?bar:!b.available?t('Вне архива','Outside archive'):t('Нет сделок','No deals')}</td>
      <td>${b.available?num(b.count):'—'}</td><td>${amount(b.gross,true)}</td><td>${amount(b.costs,true)}</td>
      <td>${b.count?button('monthRank',b.date,t('Вклад','Breakdown')+icon('arrow')):'—'} ${b.available?button('focusMonth',b.date,icon('calendar')+t('По дням','Days')):''}</td></tr>`;
  }).join('');
  return `<div class="monthly">`+table(t('По месяцам','Monthly results')+' · USD',
    [t('Месяц','Month'),t('Чистыми','Net'),t('Убыток / прибыль','Loss / profit'),t('Сделок','Deals'),
      t('Брутто','Gross'),t('Издержки','Costs'),t('Источники','Sources')],data,buckets.length,
    `<small>${t('Месяц открывает сделки','Select a month to view deals')}</small>`)+
    `<p>${t('«Часть» — месяц ограничен фильтром, началом архива или датой снимка. N/A — нет проводок в выборке.',
      'Partial months are limited by the filters, archive start or snapshot date. N/A means no postings in the selection.')}</p></div>`;
}
function drillMonth(date,page){
  const from=date>state.start?date:state.start;
  const d=new Date(date);
  d.setUTCMonth(d.getUTCMonth()+1);
  const through=iso(+d-day);
  remember();
  Object.assign(state,{page,ledger:'fills',bucket:'closed',start:from,end:through<state.end?through:state.end,period:'custom',back:0,exit:'',offset:0});
}
function closedView(list,from,until){
  const report=HistoryTools.closedReport(list,byPosition,liveById,from,until);
  const {closed,earlier,pending,postings,net,difference,wins,flat,prior,outside}=report;
  const metric=(id,title,value,hint)=>`<div class="card metric" data-result="${id}">
    <span>${title}</span><strong class="${tone(value)}">${amount(value,true)}</strong><small>${hint}</small></div>`;
  const count=closed.length;
  const overview=`<section class="metrics closed-metrics">
    ${metric('closed',t('Закрытые · USD','Closed · USD'),net,t('За всю жизнь позиций','Full lifetime result'))}
    ${metric('postings',t('Проводки · USD','Postings · USD'),postings,t('Все исполнения за период','All deals in period'))}
    ${metric('difference',t('Разница · USD','Difference · USD'),difference,t('Закрытые минус проводки','Closed minus postings'))}
    <div class="card metric"><span>${t('Прибыльных / закрытых','Profitable / closed')}</span>
      <strong>${num(wins)} / ${num(count)}</strong>
      <small>${t('Убыточных','Losses')} ${num(count-wins-flat)} · ${t('В ноль','Flat')} ${num(flat)}</small></div>
  </section>
  <section class="card settlement">
    <h2>${t('Как сходятся суммы','Reconciliation')} <small>USD</small></h2>
    <div class="pair"><span>${t('Проводки за период','Postings in period')}</span>${money(postings)}</div>
    <div class="pair"><span>${t('Прибавляем проводки до периода по закрытым позициям','Add earlier postings for positions closed in period')} (${num(earlier.length)})</span>${money(prior)}</div>
    <div class="pair"><span>${t('Исключаем проводки периода по незакрытым позициям','Reverse in-period postings for positions not yet closed')} (${num(pending.length)})</span>${money(-outside)}</div>
    <div class="pair"><span>${t('Итог закрытых позиций','Closed result')}</span>${money(net)}</div>
    <small>${t('Дата закрытия — последний выход. Среди незакрытых показаны только позиции с проводками за период. Плавающая прибыль и убыток исключены.',
      'Close date is the final exit. Only positions with bookings in this period appear under still open. Floating P/L excluded.')}</small>
  </section>`;
  const pendingMode=state.bucket==='pending',items=report[state.bucket];
  const options=[['closed',t('Все закрытые','All closed')],['earlier',t('Вход до периода','Opened earlier')],['pending',t('Открыты с проводками','Open with postings')]];
  const switcher=`<div class="report-tabs">${tabs('bucket',options.map(([id,name])=>[id,name+' · '+num(report[id].length)]))}</div>`;
  const top=overview+switcher;
  if(!items.length)return top+`<section class="card empty">${t('В этой группе нет позиций','No positions in this group')}</section>`;
  const col=state.positionSort,dir=state.positionDir;
  const when=r=>pendingMode?r.entry:r.exit;
  const value=r=>col==='time'?when(r).time:pendingMode?r.periodCash:r.cash;
  const head=(key,title)=>`<button data-k="positionSort" data-v="${key}">${title}${col===key?(dir>0?' ↑':' ↓'):''}</button>`;
  items.sort((a,b)=>dir*(value(a)-value(b))||when(b).time-when(a).time);
  const heads=[head('time',pendingMode?t('Вход · MT5','Entry · MT5'):t('Выход · MT5','Exit · MT5')),
    t('Владелец входа','Entry owner'),t('Символ','Symbol'),t('Вход','Side'),t('Лоты','Lots')];
  if(pendingMode)heads.push(head('cash',t('За период','In period')));
  else heads.push(t('До периода','Earlier'),t('За период','In period'),head('cash',t('Чистыми','Net')));
  return top+table(options.find(([k])=>k===state.bucket)[1]+' · USD',heads,
    sliced(items).map(r=>`<tr data-k="position" data-v="${r.pid}">
      <td>${button('position',r.pid,when(r).ts.slice(0,19))}</td>
      <td>${esc(owner(r.entry.ea))}</td><td>${esc(r.entry.sym)}</td>
      <td><span class="tag ${side(r.entry.side)}">${side(r.entry.side)}</span></td>
      <td>${lotLabel(Number(r.entry.lots))}</td>
      ${pendingMode?'':`<td>${amount(r.prior,true)}</td>`}
      <td>${money(r.periodCash)}</td>${pendingMode?'':`<td>${money(r.cash)}</td>`}</tr>`).join(''),items.length);
}
function deals(list){
  return table(t('Сделки','Deals'),[t('Время MT5','MT5 time'),t('Владелец входа','Entry owner'),t('Символ','Symbol'),t('Тип','Side'),
     t('Лоты','Lots'),t('Цена','Price'),t('Издержки','Costs'),t('Чистыми','Net')],
     sliced([...list].reverse()).map(d=>`<tr data-k="position" data-v="${d.pid}">
       <td>${button('position',d.pid,d.ts.slice(0,19))}</td><td>${esc(owner(d.ea))}</td><td>${esc(d.sym)}</td>
       <td><span class="tag ${side(d.side)}">${side(d.side)}</span> ${d.entry?t('Выход','Out'):t('Вход','In')} · ${reasonName(d.reason)}</td>
       <td>${esc(d.lots)}</td><td>${esc(d.price)}</td><td>${amount(d.cash-d.gross)}</td><td>${money(d.cash)}</td></tr>`).join(''),
       list.length,`<span>${t('По строкам','Filtered deals')} · ${money(sum(list))} USD</span>`);
}
function positions(list){
  return table(t('Открытые позиции','Open positions'),[t('Владелец входа','Entry owner'),t('Символ','Symbol'),t('Тип','Side'),
      t('Лоты','Lots'),t('Вход','Entry'),t('Оценка','Mark'),t('Своп','Swap'),t('Прибыль + своп','P/L + swap')],
    sliced([...list].sort((a,b)=>a.cash-b.cash)).map(p=>`<tr data-k="position" data-v="${p.pid}">
      <td>${button('position',p.pid,esc(owner(p.ea)))}</td><td>${esc(p.sym)}</td><td><span class="tag ${side(p.side)}">${side(p.side)}</span></td>
      <td>${esc(p.lots)}</td><td>${esc(p.price)}</td><td>${esc(p.mark)}</td><td>${amount(p.swap)}</td><td>${money(p.cash)}</td></tr>`).join(''),
      list.length,`<strong>${money(sum(list))} USD</strong>`);
}
const lotLabel=value=>value.toLocaleString(locale(),{maximumFractionDigits:8});
function elapsed(ms){
  const n=Math.floor(ms/1000),days=Math.floor(n/86400);
  const hms=[Math.floor(n/3600)%24,Math.floor(n/60)%60,n%60].map(x=>String(x).padStart(2,'0')).join(':');
  return (days?days+t(' дн. ',' d '):'')+hms+'.'+String(ms%1000).padStart(3,'0');
}
function matchesExit(r){
  if(state.ledger==='closed'||!state.exit)return true;
  if(!r.entry)return false;
  if(state.exit==='partial')return r!==byPosition.get(r.pid).at(-1)||liveById.has(r.pid);
  if(state.exit==='manual')return [0,1,2].includes(r.reason);
  return r.reason===Number(state.exit);
}
function positionSummary(life,active){
  const history=state.page==='deals';
  const filtered=life.steps.filter(s=>s.inPeriod&&matchesExit(s.row));
  const figure=(label,value,cls)=>`<div class="${cls}"><small>${label}</small>${money(value)}</div>`;
  return `<div class="life">
    <div class="life-money">
      ${figure(t('Проведено за всё время','All bookings'),life.booked,'booked')}
      ${history?figure(t('За период','In period'),life.periodCash,'period-net'):''}
      ${history&&state.ledger==='fills'&&state.exit?figure(t('После фильтра выходов','Filtered exits'),sum(filtered.map(s=>s.row)),'exit-net'):''}
      ${active?figure(t('Плавающий итог','Floating P/L'),life.floating,'floating'):''}
    </div>
    <small>USD · ${history?displayDate(state.start)+' — '+displayDate(state.end)+' · MT5':t('Снимок','Snapshot')+' '+H.captured.slice(0,16).replace('T',' ')+' UTC'}</small>
    ${pair(t('Брутто / издержки за всё время','All-time gross / costs'),amount(life.gross,true)+' / '+amount(life.costs,true))}
    ${pair(t('Вход / закрыто / остаток, лоты','Entry / closed / left, lots'),[life.initial,life.closed,life.remaining].map(lotLabel).join(' / '))}
    ${pair(t('Вход · MT5','Entry · MT5'),life.steps[0].row.ts)}
    ${active?pair(t('Цена в снимке','Snapshot mark'),esc(active.mark)):pair(t('Последний выход · MT5','Last exit · MT5'),life.steps.at(-1).row.ts)}
    ${pair(t('Удержание по часам MT5','Holding time on MT5 clock'),active?'N/A':elapsed(life.spanMs))}
    <small>${active?t('Нельзя сопоставить время снимка UTC и входа MT5 без смещения сервера.','Cannot compare UTC snapshot and MT5 entry without server offset.'):
       t('Разность меток MT5 без поправки на смену часового пояса.','Difference of MT5 timestamps without clock offset adjustments.')}</small>
    <div class="unmeasured">
      <small>${t('MAE/MFE недоступны · в снимке нет тиков','MAE/MFE unavailable · no ticks in snapshot')}</small>
      <small>${H.timing?t('Отправка и ответ советнику неизвестны · пинг не измерен','Sender request and reply unknown · ping unavailable'):
        t('Интервалы недоступны · в выгрузке есть только число ордеров','Intervals unavailable · the snapshot contains only an order count')}</small>
    </div>
  </div>`;
}
function timingBar(r){
  if(r.full_ms==null||r.full_ms<=0||r.first_ms==null)return '';
  const first=100*r.first_ms/r.full_ms;
  return `<div class="order-bars" aria-hidden="true"><i style="width:${first}%"></i></div>
    <div class="order-legend"><small>${t('До первого','To first')} · ${num(r.first_ms)}</small>
      ${r.span_ms!=null?`<small>${t('Между частями','Between fills')} · ${num(r.span_ms)}</small>`:''}</div>`;
}
function timingReasons(){
  return {
    single:t('Одно исполнение','Single fill'),
    no_fills:t('Нет исполнений','No fills'),
    cancelled:t('Остаток отменён','Remainder cancelled'),
    pending:t('Отложенный ордер · неизвестен момент активации','Pending order · activation time unknown'),
    protective:t('SL / TP / Stop Out · нет подтверждённого момента срабатывания','SL / TP / Stop Out · trigger time unknown'),
    close_by:t('Встречное закрытие требует отдельного расчёта','Close By requires separate measurement'),
    conflict:t('Противоречие во времени, связи или объёме','Inconsistent time, link or volume'),
    missing_volume:t('Объём не сверён · доступно только завершение','Volume not reconciled · completion only'),
    other_state:t('Нет подходящего конечного состояния','Unsupported terminal state'),
    unsupported:t('Тип или причина ордера не поддерживается','Unsupported order type or reason')
  };
}

function orderTiming(items,focus){
  if(!H.timing)return '';
  const text=timingReasons();
  const ms=v=>v==null?'N/A':num(v)+t(' мс',' ms');
  const orders=[...new Set(items.map(r=>r.order))];
  return `<section class="order-times"><h2>${H.synthetic?t('Учебный пример · ','Synthetic example · '):''}${t('Время по истории MT5','MT5 history intervals')}</h2>
    <p>${t('От регистрации ордера. Показаны наблюдения по снимку без независимой проверки полноты.',
      'From order setup. Observed in the snapshot without independent coverage checks.')}</p>
    ${orders.map(id=>{
      const r=H.timing[id];
      const fields=r.quality==='observed'||r.quality==='missing_volume';
      return `<div class="order-time${id===focus?' focused-order':''}" data-order="${id}">
        <h3>${t('Ордер','Order')} #${id} · ${num(r.fills)} ${t('исп.','fills')}</h3>
        ${r.quality==='observed'?'':`<small class="warn">${text[r.quality]||'N/A'}</small>`}
        ${timingBar(r)}
        ${fields?pair(t('Регистрация · MT5','Setup · MT5'),r.setup)+
          pair(t('До первого исполнения','To first fill'),ms(r.first_ms))+
          pair(t('До полного исполнения','To full fill'),ms(r.full_ms))+
          pair(t('Между первым и последним','First to last fill'),ms(r.span_ms))+
          pair(r.status==='cancelled'?t('До отмены остатка','To cancellation'):t('До завершения','To completion'),ms(r.done_ms)):''}
      </div>`;
    }).join('')}
  </section>`;
}
function detail(pid,focus){
  const items=byPosition.get(pid), d=items[0],active=liveById.get(pid);
  const life=HistoryTools.lifecycle(items,active,Date.parse(state.start),Date.parse(state.end)+day);
  const tag=step=>{
    if(studying())return step.row.order===focus?t('Выбранный ордер','Selected order'):'';
    if(focus&&step.row.order===focus)return step.inPeriod?t('Выбранный ордер','Selected order'):t('Выбранный ордер · вне периода','Selected order · outside period');
    if(state.page!=='deals')return '';
    if(!step.inPeriod)return t('Вне периода','Outside period');
    if(!matchesExit(step.row))return t('Вне фильтра','Filtered out');
    return `<span class="matched">${t('В выборке','In selection')}</span>`;
  };
  panel.innerHTML=`<div class="heading"><h2>${esc(d.sym)} · ${esc(owner(d.ea))}</h2><button aria-label="${t('Закрыть','Close')}" data-k="close">${icon('close')}</button></div>
    <p>${t('Вся позиция','Full position')} #${pid} · ${active?t('открыта','open'):t('закрыта','closed')}</p>
    ${positionSummary(life,active)}
    ${orderTiming(items,focus)}
    <h2>${t('Исполнения','Executions')} · ${life.steps.length}</h2>
    ${life.steps.map(({row:r,remaining,partial},i)=>`<section class="execution"><h2><span class="tag ${side(r.side)}">${side(r.side)}</span> ${partial?t('Частичный выход','Partial exit'):r.entry?t('Выход','Exit'):t('Вход','Entry')} · ${reasonName(r.reason)}</h2>
      <p class="when">${r.ts} MT5 <small>${tag(life.steps[i])}</small></p>
      ${pair(t('Сделка / ордер','Deal / order'),r.id+' / '+r.order)}
      ${pair(t('Magic исполнения','Execution magic'),r.magic)}
      ${pair(t('Лоты × цена','Lots × price'),lotLabel(Number(r.lots))+' × '+esc(r.price))}
      ${pair(t('Остаток после сделки, лоты','Remaining lots'),lotLabel(remaining))}
      ${pair(t('Брутто','Gross'),amount(r.gross))}
      ${pair(t('Комиссия / своп / сбор','Commission / swap / fee'),[r.commission,r.swap,r.fee].map(x=>amount(x)).join(' / '))}
      ${pair(t('Чистыми · USD','Net · USD'),money(r.cash))}</section>`).join('')}`;
  panel.showModal();panel.scrollTop=0;
  if(focus)panel.querySelector('.focused-order')?.scrollIntoView({block:'center'});
}
function audit(){
  return `<div class="split"><section class="card"><h2>${t('Весь счёт за всю историю','Full account history')} · USD</h2>
    ${pair(t('Входы советников','Expert entries'),money(eaTotal))}
    ${pair(t('Ручные входы','Manual entries'),money(accountTotal-eaTotal))}
    ${pair(t('Торговый результат','Trading result'),money(accountTotal))}
    ${pair(t('Балансовые операции','Balance operations'),money(flowTotal))}
    ${pair('Balance',amount(H.balance))}
    ${pair(t('Открытые позиции со свопами','Open positions including swaps'),money(sum(opened)))}
    ${pair('Equity',amount(H.equity))}
    ${pair(t('Расхождение с Balance','Balance difference'),amount(H.balance-accountTotal-flowTotal))}
    ${pair(t('Расхождение с Equity','Equity difference'),amount(H.equity-H.balance-sum(opened)))}
    </section><section class="card"><h2>Tickmill-Demo · MT5 ${H.build}</h2>
    ${pair(t('Сделок / ордеров','Deals / orders'),num(rows.length)+' / '+num(H.orders))}
    ${pair(t('Ордера с интервалами MT5','Orders with MT5 intervals'),H.timing?
      num(Object.values(H.timing).filter(r=>r.quality==='observed'&&r.first_ms!=null).length)+' / '+num(H.orders):
      t('N/A · только число ордеров','N/A · order count only'))}
    ${pair(t('Позиций / открыто','Positions / open'),num(byPosition.size)+' / '+num(opened.length))}
    ${pair(t('Magic отличается от входа','Magic differs from EA entry'),num(mismatch))}
    <p>${t('Результат отнесён к Magic открытия по идентификатору позиции. Включены частичные выходы, комиссии, свопы и сборы. Ручные входы учтены отдельно.',
    'P/L follows the entry magic via position ID. Partial exits, commissions, swaps and fees are included. Manual entries are separate.')}</p>
    <p>${t('Две выгрузки совпали. Суммы сверены с терминалом. Независимого подтверждения полноты истории нет. Время операций дано по шкале MT5.',
    'Two matching reads, reconciled against the terminal. Coverage has no independent confirmation. Deal times use the MT5 clock.')}</p>
    <h2>${t('Балансовые операции','Balance operations')}</h2>${H.funds.map(([s,v])=>pair(s.slice(0,19),money(v))).join('')}</section></div>`;
}
function render(){
  document.documentElement.lang=en?'en':'ru';
  document.documentElement.dataset.theme=light?'light':'dark';
  const page=state.page, current=page==='open',appName=logo+'TradeScope';
  const snap=H.captured.slice(0,16).replace('T',' ')+' UTC';
  const grid=page==='months'&&state.monthView==='days'?calendarMonth():null;
  const from=Date.parse(grid?.focus.from??state.start),until=Date.parse(grid?.focus.through??state.end)+day;
  const base=page==='orders'?[]:rows.filter(d=>d.time>=from&&d.time<until&&belongs(d)
    &&(page!=='deals'||matchesExit(d)));
  const selected=HistoryTools.select(current?opened.filter(belongs):base,directory.groups,state.selected,openedOn);
  const cohort=page==='orders'&&!studying()?HistoryOrders.select(orders,from,until,state,
    HistoryTools.matcher(directory.groups,state.selected,openedOn)):null;
  const list=current?[]:selected.included,live=current?selected.included:[],stats=totals(list),groups=group(list);
  const monthTabs=page==='months'?`<div class="report-tabs">${tabs('monthView',[
    ['summary',t('Сводка','Summary')],['days',t('Календарь','Calendar')]])}</div>`:'';
  const ledgerTabs=page==='deals'?`<div class="report-tabs">${tabs('ledger',[
    ['fills',t('Исполнения','Deals')],['closed',t('Закрытые позиции','Closed positions')]])}</div>`:'';
  const dealView=()=>state.ledger==='closed'?closedView(list,from,until):deals(list);
  const orderTabs=page==='orders'&&hasStudy?`<div class="report-tabs">${tabs('orderView',[
    ['study',t('Сдвиг медианы','Median shift')],['distribution',t('Распределение','Distribution')]])}</div>`:'';
  const title=page==='home'?t('Результаты торговли','Trading results'):nav().find(n=>n[0]===page)[2];
  const empty=`<section class="card empty"><h2>${t('Нет операций по выбору','No matching operations')}</h2><p>${t('Проверьте период, Magic и символ.','Check period, magic and symbol.')}</p>
    <button class="primary" data-k="reset">${t('Сбросить фильтры','Reset filters')}</button>${clearMagic()}</section>`;
  root.innerHTML=`<aside class="nav"><div class="logo">${appName}</div>
    <small>${t('Аналитика','Analytics')}</small><nav>${nav().map(([id,i,name,short])=>`<button data-k="page" data-v="${id}" aria-label="${name}" aria-current="${id===page?'page':'false'}">${icon(i)}${short&&H.timing?`<span class="long-label">${name}</span><span class="short-label">${short}</span>`:name}</button>`).join('')}</nav>
    <div class="foot"><b>TICKMILL · DEMO</b><span>${t('Локальный снимок','Local snapshot')}</span><small>${snap}</small></div></aside>
    <main><header><div class="compact">${appName}</div><div class="topline"><span class="dot positive"></span>Tickmill-Demo
      <span> / </span> USD <span> / </span> ${t('Снимок','Snapshot')} ${snap}</div>
      <div class="tools">${go('audit',icon('source')+t('Баланс совпал','Balance matched'),'verified')}
      <button class="tool" data-k="lang">${en?'RU':'EN'}</button>
      <button class="tool" data-k="theme" aria-label="${t('Тема','Theme')}">${icon(light?'moon':'sun')}</button></div></header>
    <div class="workspace"><div class="title"><div><h1>${title}</h1>
      <p>${studying()?t('Фиксированные учебные серии','Fixed training series'):current||page==='audit'?snap:displayDate(state.start)+' — '+displayDate(state.end)+' · MT5'} · Tickmill-Demo</p></div>
      ${page==='audit'?'':go('audit','Balance '+amount(H.balance)+' &nbsp; / &nbsp; Equity '+amount(H.equity)+' USD','accountline')}</div>
      ${returnLink()}
      ${orderTabs}
      ${page==='audit'?audit():studying()?shiftReport():ledgerTabs+monthTabs+filters()+groupChips(cohort||selected,current)+(cohort?orderReport(cohort):grid?dayGrid(list,grid):current?(live.length?positions(live):empty):!list.length?empty:
        (page==='deals'?dealView():cards(list,stats,groups)+(page==='months'?months(list):(page==='home'?charts(list,stats,groups):'')+ranking(groups))))}
      <footer><span>${t('Доступная история MT5 · без онлайн-обновлений · полнота независимо не подтверждена','Available MT5 history · offline snapshot · coverage not independently verified')}</span>
      <span>${t('Снимок счёта','Account snapshot')} · ${snap}</span></footer>
    </div></main>`;
  if(page==='home'&&list.length)bindCurve(list,Date.parse(state.start),Date.parse(state.end)+day,state.mode);
}
document.addEventListener('click',e=>{
  const b=e.target.closest('[data-k]'); if(!b)return;
  const {k,v}=b.dataset;
  if(k==='position')return detail(v,b.dataset.order);
  if(k==='close')return panel.close();
  if(k==='bin')state.bin=state.bin===v?'all':v;
  if(k==='interval')state.interval=v;
  if(k==='series'){state.series=v;state.block=v==='isolated'?'1':'2';}
  if(k==='block'||k==='orderView')state[k]=v;
  if(!['next','prev','lang','theme','bin'].includes(k))state.bin='all';
  const origin=k==='page'?trail.findLastIndex(s=>s.page===v):-1;
  if(k==='returnView'||origin>=0){
    if(origin>=0)trail.length=origin+1;
    const {scroll,...previous}=trail.pop();
    state=previous;
    render();window.scrollTo(0,scroll);return;
  }
  if(k==='page'||k==='reset'||k==='directory')trail.length=0;
  if(k==='inspect')remember();
  if(k==='allMagic')state.ea='';
  if(k==='dayDeals'){
    remember();
    Object.assign(state,{page:'deals',ledger:'fills',bucket:'closed',start:v,end:v,period:'custom',back:0,exit:'',offset:0});
  }
  if(k==='focusMonth'){state.monthView='days';state.focusMonth=v;}
  if(['older','newer','current','period'].includes(k))state.focusMonth='';
  if(k==='monthDeals'||k==='monthRank')drillMonth(v,k==='monthDeals'?'deals':'rank');
  if(k==='next'||k==='prev')state.offset+=k==='next'?25:-25;
  else if(k!=='theme'&&k!=='lang')state.offset=0;
  if(k==='theme')light=!light;
  if(k==='lang')en=!en;
  if(k==='reset')state={...init(),page:state.page};
  if(k==='inspect'){state.scope=v==='manual'?'manual':'ea';state.ea=v==='manual'?'':v;state.page='deals';state.exit='';state.ledger='fills';}
  if(k==='scope'){state.scope=v;state.ea='';state.selected=[];}
  if(k==='period')choosePeriod(v);
  if(k==='current')choosePeriod(state.period);
  if(k==='older'||k==='newer')choosePeriod(state.period,state.back+(k==='older'?1:-1));
  if(k==='directory')return directoryPanel();
  if(k==='group'){
    state.selected=state.selected.includes(v)?state.selected.filter(id=>id!==v):[...state.selected,v];
    if(state.selected.length)state.scope='ea';
  }
  if(k==='positionSort'){state.positionDir=state.positionSort===v?-state.positionDir:-1;state.positionSort=v;}
  if(k==='bucket'||k==='ledger')state[k]=v;
  if(['ledger','group','allMagic','period','older','newer','current','scope','inspect'].includes(k))state.bucket='closed';
  if(k==='sort'){state.dir=state.sort===v?-state.dir:-1;state.sort=v;}
  if(['mode','page','rank','monthView'].includes(k))state[k]=v;
  if((k==='page'||k==='reset')&&state.period==='all')choosePeriod('all');
  render();
  if(['page','inspect','reset','monthDeals','monthRank','dayDeals'].includes(k))window.scrollTo(0,0);
  if(k==='focusMonth'&&b.closest('.monthly'))window.scrollTo(0,0);
  if(['next','prev'].includes(k))document.querySelector('.book')?.scrollIntoView();
  if(k==='bin'){
    const target=document.querySelector(state.bin==='all'?'.order-summary':'.book .heading');
    if(target){target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:'start'});}
  }
});
root.addEventListener('change',e=>{
  const field=e.target.dataset.filter;
  if(!field)return;
  if(field==='start'||field==='end'){
    if(!e.target.value||!e.target.validity.valid)return render();
    state[field]=e.target.value;state.period='custom';state.back=0;state.focusMonth='';
    if(state.start>state.end)state[field==='start'?'end':'start']=state[field];
  }else state[field]=e.target.value;
  state.bucket='closed';
  state.bin='all';
  state.offset=0;
  render();
});
render();
