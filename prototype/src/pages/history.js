/* Private snapshot. All chart coordinates use the unshifted source clock. */
const root=document.querySelector('#app'),panel=document.querySelector('#detail');
const H=historyData, Market={day:86400000}, day=Market.day;
const labPage=H.synthetic===true&&H.labPage===true;
const dayComparison=labPage&&H.archiveDay?.comparison;
const correctedDay=dayComparison?.current==='corrected';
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
const imported=!H.synthetic&&H.importedDays;
const lastTrade=rows.at(-1).ts.slice(0,10);
const first=imported?Object.keys(imported)[0]:iso(rows[0].time);
const last=imported?Object.values(H.timing||{}).reduce((date,o)=>o.setup?.slice(0,10)>date?o.setup.slice(0,10):date,
  Object.keys(imported).at(-1)):H.captured.slice(0,10);
const orders=HistoryOrders.index(H.timing||{},rows);
const hasStops=!!(H.synthetic&&H.timing&&H.stops);
const hasTrace=!!(H.synthetic&&H.timing&&H.responseLab);
const viewingTrace=()=>hasTrace&&state.page==='orders'&&state.orderView==='trace';
const hasStudy=!!(H.synthetic&&H.studies&&H.timing);
const hasSpreads=!!(hasStudy&&H.spreadCases);
const hasPrices=!!(hasSpreads&&H.spreadCases.price);
const hasExcursions=!!(H.synthetic&&H.timing&&H.excursions&&Object.keys(H.excursions).length);
const hasOpenRisk=!!(H.synthetic&&H.timing&&H.openExcursions&&H.cutoff);
const hasQuotes=!!(H.synthetic&&H.timing&&H.quotes&&Object.keys(H.quotes).length);
const viewingQuotes=()=>hasQuotes&&state.page==='orders'&&state.orderView==='quotes';
const shiftOrders=hasStudy||hasTrace?new Map(orders.map(r=>[r.id,r])):null;
const caseOrders=hasSpreads?Object.fromEntries(Object.entries(H.spreadCases).map(([key,scenario])=>
  [key,HistoryOrders.quoteIndex(shiftOrders,H.studies.shift.windows,scenario)])):null;
const studying=()=>hasStudy&&state.page==='orders'&&state.orderView==='study';
const orderStart=orders.reduce((min,r)=>r.setup&&r.setup.slice(0,10)<min?r.setup.slice(0,10):min,first);
const init=()=>({page:'home',sourceCase:'quiet',sourceOpen:false,traceMode:'history',readCase:'recent',profilesOpen:false,winnerMetric:'amount',compareBy:'magic',compareMetric:'booked',riskRange:'',finalExit:'',orderView:'distribution',series:'shift',block:'2',windowOrders:'current.all',spreadCase:hasPrices?'price':'wide',
  quoteId:hasQuotes?(H.previewQuote||Object.keys(H.quotes)[0]):'',
  interval:'first_ms',bin:'all',leg:'',direction:'',volume:'',outcome:'',scope:'ea',monthView:'summary',focusMonth:'',ledger:'fills',bucket:'closed',positionSort:'time',positionDir:-1,period:'all',back:0,selected:[],ea:'',sym:'',exit:'',start:first,end:last,mode:'cash',rank:'best',sort:'cash',dir:-1,offset:0});
let state=init(),en=false,light=false;
function lastTradingDay(){
  return {period:lastTrade===last?'day':'custom',start:lastTrade,end:lastTrade,back:0,offset:0,followTrade:true};
}
if(imported)Object.assign(state,{scope:'all'},lastTradingDay());
if(H.synthetic&&H.previewOrders&&H.timing)Object.assign(state,{page:'orders',scope:'all',start:orderStart});
if(H.synthetic&&H.previewCoverage)state.scope='all';
if(hasPrices&&H.previewOverview)Object.assign(state,{period:'custom',end:first});
if(hasTrace)Object.assign(state,{orderView:'trace',leg:'entry'});
if(hasStudy)state.orderView='study';
if(hasQuotes)state.orderView='quotes';
if(hasExcursions&&H.previewExcursions)Object.assign(state,{page:'deals',ledger:'closed',sym:H.previewSymbol||''});
if(hasExcursions&&H.previewWinners&&H.moneyPaths)state.bucket='winners';
if(hasOpenRisk&&H.previewOpen)state.page='open';
if(hasOpenRisk&&H.previewDay){
  state.page='home';
  choosePeriod('day');
}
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
const usdFormats=['ru-RU','en-US'].map(code=>new Intl.NumberFormat(code,{minimumFractionDigits:2,maximumFractionDigits:2}));
const amount=(v,sign=false)=>v==null?'N/A':(sign&&v>0?'+':'')+(v<0?'−':'')+
  usdFormats[+en].format(Math.abs(v)/100);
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
const dayViewKey=imported?settingsKey+'.overview.v1':hasOpenRisk&&H.previewDay?'tradescope.synthetic.day.view.v1'+(correctedDay?'.corrected':''):null;
const assignments=dayViewKey&&H.assignment?assignmentEditor(H.assignment):null;
let viewError='',viewStorage=true,previousView=null;
function restoreOverview(){
  if(!dayViewKey)return;
  try{previousView=localStorage.getItem(dayViewKey);}
  catch{viewStorage=false;return;}
  if(previousView===null)return;
  try{
    const saved=JSON.parse(previousView);
    en=saved?.en===true;
    light=saved?.light===true;
    const follow=imported&&saved?.period==='lastTrade';
    if(imported&&saved?.compareMetric==='value')throw Error('invalid');
    const restored=HistoryTools.restoreDayView(follow?{...saved,period:'day'}:saved,
      {ids,symbols,groups:directory.groups,directoryKey:settingsKey,first,last});
    Object.assign(state,restored.state,follow?lastTradingDay():{followTrade:false});
  }catch(error){viewError=error.message||'invalid';}
}
function saveOverview(){
  if(!dayViewKey||!viewStorage||state.page!=='home')return;
  const follow=imported&&state.followTrade&&state.start===lastTrade&&state.end===lastTrade;
  const next=JSON.stringify(HistoryTools.dayView(follow?{...state,period:'lastTrade'}:state,en,light,settingsKey));
  if(next===previousView)return;
  try{localStorage.setItem(dayViewKey,next);previousView=next;}
  catch{viewStorage=false;}
}
function resetOverview(){
  viewError='';
  state=init();
  if(imported)Object.assign(state,{scope:'all'},lastTradingDay());
  else choosePeriod('day');
  trail.length=0;
  if(!imported)en=light=false;
  render();
}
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
  const path=imported?HistoryTools.bookingPath(list):null;
  if(path){run=path.net;dd=path.dd;}
  else for(const d of list){run+=d.cash;peak=Math.max(peak,run);dd=Math.min(dd,run-peak);}
  return {cash:run,dd,path,gross:sum(list,'gross'),commission:sum(list,'commission'),swap:sum(list,'swap'),fee:sum(list,'fee')};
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
    day:imported?t('Предыдущий день','Previous day'):t('Вчера','Yesterday'),week:t('Прошлая неделя','Last week'),month:t('Прошлый месяц','Last month'),
    quarter:t('Прошлый квартал','Last quarter'),year:t('Прошлый год','Last year')
  }[state.period];
  const min=earliest.slice(0,4)+'-01-01';
  return `<section class="calendar">
    ${tabs('period',[['day',t('День','Day')],['week',t('Неделя','Week')],['month',t('Месяц','Month')],
      ['quarter',t('Квартал','Quarter')],['year',t('Год','Year')],['all',t('Всё','All')]])}
    ${fixed?`<div class="ranges">
       <button data-k="older" ${prev?'disabled':''}>‹ ${earlier}</button>
       <button data-k="current" aria-pressed="${!state.back}">${imported?t('Конец истории','Latest period'):state.period==='day'?t('Сегодня','Today'):t('Текущий период','Current period')}</button>
       <button data-k="newer" ${next?'disabled':''}>${t('Вперёд','Forward')} ›</button></div>`:''}
    <div class="dates"><input aria-label="${t('С','From')}" type="date" min="${min}" max="${last}" data-filter="start" value="${state.start}">–<input aria-label="${t('По включительно','Through')}" type="date" min="${min}" max="${last}" data-filter="end" value="${state.end}"></div>
    ${state.page!=='orders'&&state.start<first?`<small class="warn">${t('Первая сделка в снимке','First deal in snapshot')} · ${displayDate(first)}</small>`:''}
  </section>`;
}
function choosePeriod(unit,back=0){
  const range=unit==='all'?{start:state.page==='orders'?orderStart:first,end:last}:HistoryTools.period(last,unit,back);
  if(imported)state.followTrade=false;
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
function checkLabel(status){
  return status==='mismatch'?t('Расхождение','Mismatch'):
    status==='missing'?t('Неполные данные','Missing inputs'):t('Суммы совпали','Matched');
}
function periodReconciliation({external,balance,equity,status}){
  const drift=status==='mismatch';
  const line=(key,title,signed=true)=>`<div class="floating-row" data-check="${key}">
    <span>${title}</span>${[balance,equity].map(x=>
      `<b class="${key==='residual'&&x[key]?'warn':''}">${amount(x[key],signed)}</b>`).join('')}</div>`;
  return `<details class="period-check" ${drift?'open':''}>
    <summary>${t('Сверка счёта за период','Account reconciliation')} · <b class="${drift?'warn':''}">${checkLabel(status)}</b></summary>
    <div class="floating-row"><span>USD</span><b>Balance</b><b>Equity</b></div>
    ${line('before',t('На начало','Opening'),false)}
    ${line('after',t('На конец','Closing'),false)}
    ${line('observed',t('По снимкам','Observed change'))}
    ${line('expected',t('По расчёту','Expected change'))}
    ${line('residual',t('Расхождение','Residual'))}
    <p>${t('Ввод и вывод','Net deposits and withdrawals')} · <b class="external-flow">${amount(external,true)} USD</b></p>
    <small>${t('Balance учитывает проводки всего счёта и движение средств. Equity дополнительно учитывает изменение плавающего итога.',
      'Balance includes all bookings and cash flows. Equity also includes the change in floating P/L.')}</small>
  </details>`;
}
function contributionList(items,expanded=false){
  if(!items.length)return '';
  const rows=items.map(p=>{
    const active=state.end===last;
    return `<details class="position-value" data-pid="${esc(p.pid)}">
      <summary><span>${esc(p.sym)} #${esc(p.pid)}</span>${money(p.booked)}${money(p.change)}${money(p.value)}</summary>
      <div class="contribution-detail">
        <small>${esc(owner(p.ea))} · ${t('Плавающий на начало и конец','Opening and closing floating P/L')} · ${amount(p.before,true)} → ${amount(p.after,true)}</small>
        ${p.postings.length?p.postings.map(d=>`<div><span>${esc(d.ts)} · #${esc(d.id)}</span>${money(d.cash)}</div>`).join(''):
          `<small>${t('Нет проводок за период','No postings in this period')}</small>`}
        ${active?button('position',p.pid,t('Вся позиция','Full position')):''}
      </div>
    </details>`;
  }).join('');
  return `<details class="contributions" ${expanded?'open':''}>
    <summary>${t('Вклад по позициям','Contribution by position')} · ${num(items.length)}</summary>
    <small>${t('Проводки плюс изменение плавающего итога. Ввод и вывод исключены.',
      'Bookings plus the change in floating P/L. Deposits and withdrawals excluded.')} · period-value-v1</small>
    <div class="contribution-heading"><span>USD</span><span>${t('Проведено','Booked')}</span>
      <span>${t('Переоценка','Δ floating')}</span><span>${t('Вклад','Value')}</span></div>
    ${rows}
  </details>`;
}
function revisionComparison(){
  if(!dayComparison||state.start!==H.archiveDay.day||state.end!==H.archiveDay.day)return '';
  const {original,corrected,ticket,delta}=dayComparison;
  const row=(key,title,signed=true)=>`<div class="floating-row" data-correction-field="${key}">
    <span>${title}</span>${[original,corrected].map(r=>`<b>${amount(r[key],signed)}</b>`).join('')}</div>`;
  return `<details class="day-revisions" ${location.hash.endsWith('-compare')?'open':''}>
    <summary>${t('Правка комиссии','Commission correction')} #${esc(ticket)} · <span>${money(delta)} USD</span></summary>
    <small>${t('Весь счёт до','Whole account through')} ${esc(H.cutoff)} LAB-UTC</small>
    <div class="floating-row"><span>USD</span><b>${t('Исходная','Original')}</b><b>${t('Исправленная','Corrected')}</b></div>
    ${row('commission',t('Комиссия','Commission')+' #'+esc(ticket))}
    ${row('booked',t('Проведено','Booked'))}
    ${row('value',t('Вклад','Contribution'))}
    ${row('balance','Balance',false)}
    ${row('equity','Equity',false)}
    <div class="floating-row"><span>${t('Срез','Snapshot')}</span>
      <small>${esc(original.snapshot.slice(0,12))}</small><small>${esc(corrected.snapshot.slice(0,12))}</small></div>
    <button class="more" data-k="archiveBooking" data-v="${esc(ticket)}">${t('К проводке','View booking')} #${esc(ticket)}</button>
    ${revisionLink()}
  </details>`;
}
function revisionLink(){
  return `<a class="revision-link" href="${correctedDay?'day.html':'day-corrected.html'}#${en?'en':'ru'}-${light?'light':'dark'}-compare">
    ${correctedDay?t('Открыть исходную','Open original'):t('Открыть исправленную','Open corrected')} →</a>`;
}
function periodProof(){
  const ledger=labPage&&H.archiveDay;
  return ledger&&[ledger,...ledger.periods].find(p=>p.start===state.start&&p.end===state.end);
}
function periodQuotes(){
  return state.end===last?H.openExcursions:periodProof()?.openExcursions;
}
function cutoffBooking(pid){
  const proof=periodProof();
  if(!proof?.openExcursions?.[pid])return null;
  return byPosition.get(pid)?.findLast(d=>proof.versions.some(([id])=>id===d.id))?.id;
}
function postedDetails(postings,selection,account,funds){
  const chosen=selection.items.flatMap(p=>p.postings);
  const selected=new Set(chosen);
  const left=HistoryTools.postedBreakdown(chosen,selection.booked);
  const right=HistoryTools.postedBreakdown(postings,account.booked);
  const proof=periodProof();
  const versions=new Map(proof?.versions||[]);
  const matched=proof&&right.status==='matched'&&right.net===proof.booked&&
    account.after===proof.after&&account.change===proof.change&&account.value===proof.value&&
    proof.funds.length===funds.length&&proof.funds.every(([ts,cash],i)=>ts===funds[i][0]&&cash===funds[i][1])&&
    versions.size===postings.length&&postings.every(d=>versions.has(d.id));
  const archive=proof?`<div class="archive-day">${t('Учебный архив · весь счёт','Synthetic archive · account')} ·
    ${matched?`${t('Сверено проводок','Verified bookings')} · ${versions.size} · ${t('Проведено','Booked')} ${money(proof.booked)} USD · ${t('Вклад','Contribution')} ${money(proof.value)} USD
      ${proof.reason==='missing_opening_mark'?`<small class="warn">${t('Нет начального снимка для расчёта вклада.','Missing opening snapshot for contribution.')}</small>`:''}
      ${proof.funds.map(([ts,cash])=>`<div class="archive-funding">
        ${t('Движение средств вне торгового итога','Cash flow excluded from bookings')} · ${money(cash)} USD
        <small>${esc(ts)} LAB-UTC</small></div>`).join('')}
      <small>${t('Срез','Snapshot')} ${esc(proof.snapshot.slice(0,12))} · ${esc(proof.methods.join(' · '))}</small>`:
      `<span class="warn">N/A · ${t('Расхождение с архивом','Archive mismatch')}</span>`}</div>`:'';
  const fields=[['gross',t('До издержек','Gross')],['commission',t('Комиссия','Commission')],
    ['swap',t('Своп','Swap')],['fee',t('Сборы','Fees')]];
  const row=([key,title])=>`<div class="floating-row" data-cost="${key}">
    <span>${title}</span>${money(left[key])}${money(right[key])}</div>`;
  const check=r=>r.status==='matched'?t('Совпало','Matched'):r.status==='missing'?
    t('Нет компонента','Missing component'):t('Расхождение','Mismatch');
  const issues=new Set([...left.issues,...right.issues].map(x=>x.id));
  const source=d=>`<details class="cost-source" data-booking="${esc(d.id)}">
    <summary>${esc(d.ts)} · #${esc(d.id)} · ${esc(d.sym)} · ${d.entry===0?t('Вход','Entry'):d.entry===1?t('Выход','Exit'):'N/A'} ${money(d.cash)}
      ${issues.has(d.id)?`<span class="warn">${t('Проверить','Check')}</span>`:''}</summary>
    ${matched?`<small class="archive-version">${t('Версия проводки','Booking revision')} · ${esc(versions.get(d.id))}</small>`:''}
    ${fields.map(([key,title])=>pair(title,money(Number.isSafeInteger(d[key])?d[key]:null))).join('')}
    ${imported?`<button class="rowOpen" data-k="bookingFill" data-v="${esc(d.pid)}" data-deal="${esc(d.id)}">
      ${t('К исполнению','Go to fill')} #${esc(d.id)} · ${t('Вся позиция','Full position')} #${esc(d.pid)}</button>`:''}
    ${matched?button('positionAt',esc(d.id),t('Позиция на конец периода','Position at period end')+' #'+esc(d.pid)):''}
    ${!imported&&state.end===last?button('costPosition',esc(d.pid),t('Вся позиция','Full position')+' #'+esc(d.pid)):''}
  </details>`;
  const outside=postings.filter(d=>!selected.has(d));
  // Large exports can span tens of thousands of rows. Create details on demand.
  const sources=items=>imported?items.slice(0,25).map(source).join('')+
    (items.length>25?`<button class="more" data-k="moreBookings" data-v="25">${t('Ещё проводки','More bookings')}</button>`:''):
    items.map(source).join('');
  if(imported)moreBookings=button=>{
    const items=button.closest('.cost-outside')?outside:postings.filter(d=>selected.has(d));
    const start=Number(button.dataset.v);
    button.insertAdjacentHTML('beforebegin',items.slice(start,start+25).map(source).join(''));
    button.dataset.v=start+25;
    if(start+25>=items.length)button.remove();
  };
  return `<details class="posted-details">
    <summary>${t('Состав проведённой суммы','Booked breakdown')} · USD</summary>
    <div class="floating-row"><small>posted-usd-v2</small><small>${t('Выбор','Selection')}</small><small>${t('Счёт','Account')}</small></div>
    ${fields.map(row).join('')}${row(['net',t('Итого по строкам','Verified net')])}
    <div class="floating-row"><span>${t('Сверка','Check')}</span><span>${check(left)}</span><span>${check(right)}</span></div>
    ${archive}
    <small>${t('Торговые проводки с исходными знаками. Спред и отклонение цены отдельно не вычитаются.',
      'Signed trade bookings. Spread and price deviation are not deducted again.')}</small>
    <details class="cost-selected"><summary>${t('Проводки выбора','Selected bookings')} · ${chosen.length}</summary>
      ${sources(postings.filter(d=>selected.has(d)))}</details>
    ${outside.length?`<details class="cost-outside"><summary>${t('Остальные проводки счёта','Other account bookings')} · ${outside.length}</summary>
      ${sources(outside)}</details>`:''}
  </details>`;
}
let moreBookings;
function importedOverview(list,from,until){
  const postings=rows.filter(d=>d.time>=from&&d.time<until);
  const days=Object.entries(imported).filter(([date])=>date>=state.start&&date<=state.end).map(([,v])=>v);
  const funds=H.funds.filter(([ts])=>ts.slice(0,10)>=state.start&&ts.slice(0,10)<=state.end);
  const account={booked:sum(days,'booked')},external=sum(days,'external');
  const selection={booked:sum(list),items:[{postings:list}]};
  const matched=postings.length===sum(days,'count')&&account.booked===sum(postings)&&
    external===funds.reduce((v,f)=>v+f[1],0);
  const match=HistoryTools.matcher(directory.groups,state.selected,openedOn);
  const active=opened.filter(p=>belongs(p)&&(!state.selected.length||match(p).length));
  const amountRow=(key,name,a,b)=>`<div class="floating-row" data-value="${key}">
    <span>${name}</span>${money(a)}${money(b)}</div>`;
  return `<section class="card floating-period imported-period">
    <div class="heading"><h2>${t('Проводки за период','Period bookings')} · USD</h2>
      <button class="more" data-k="latestTrade">${t('Последний торговый день','Last trading day')} · ${lastTrade}</button></div>
    <div class="floating-row"><small>MT5</small><small>${t('Выбор','Selection')}</small><small>${t('Счёт','Account')}</small></div>
    ${amountRow('booked',t('Торговый итог','Trading net'),list.length?selection.booked:null,postings.length?account.booked:null)}
    <small class="${matched?'':'warn'}">${matched?t('Состав сверен с выгрузкой','Checked against export'):t('Расхождение с выгрузкой','Export mismatch')} ·
      ${t('Исполнений','Fills')} ${num(list.length)} / ${num(postings.length)}</small>
    ${funds.length?`<details class="posted-details imported-funds"><summary>${t('Движение средств вне торгового итога','Cash flows excluded from trading net')} · ${money(external)} USD</summary>
      ${funds.map(([ts,cash])=>pair(esc(ts),amount(cash,true))).join('')}</details>`:''}
    ${postings.length?postedDetails(postings,selection,account,funds):`<small>${t('Выгрузка не содержит исполнений за этот период.','No fills in the export for this period.')}</small>`}
    <div class="heading"><h2>${t('Открыто на момент снимка','Open at capture')}</h2>
      ${go('open',t('Открытые позиции','Open positions')+' · '+num(active.length),'more')}</div>
    ${amountRow('snapshot',t('Плавающий итог со свопом','Floating P/L incl. swap'),sum(active),sum(opened))}
    <small>${esc(H.captured.slice(0,19).replace('T',' '))} UTC · ${t('Снимок не меняется при выборе дат. Вклад с переоценкой за период — N/A, нет снимков на обеих границах.',
      'Snapshot is independent of selected dates. Period contribution including revaluation is N/A without both boundary snapshots.')}</small>
  </section>`;
}
function floatingOverview(from,until,timing){
  function boundary(date){
    if(date===last)return opened;
    const marks=H.floatingSnapshots[date];
    if(!marks)return null;
    return Object.entries(marks).map(([pid,cash])=>{
      const {ea,sym}=byPosition.get(pid)[0];
      return {pid,ea,sym,cash};
    });
  }
  const start=boundary(iso(from-day)),end=boundary(iso(until-day));
  const postings=rows.filter(d=>d.time>=from&&d.time<until);
  const match=HistoryTools.matcher(directory.groups,state.selected,openedOn);
  const chosen=d=>belongs(d)&&(!state.selected.length||match(d).length>0);
  const account=HistoryTools.periodValue(postings,start,end);
  const funds=H.funds.filter(([ts])=>stamp(ts)>=from&&stamp(ts)<until);
  const check=HistoryTools.accountPeriod(H,last,state.start,state.end,account,funds.map(([,cash])=>cash));
  const selection=HistoryTools.contributions(postings,start,end,chosen);
  const metric=(key,name)=>`<div class="floating-row" data-value="${key}">
    <span>${name}</span>${money(selection[key])}${money(account[key])}</div>`;
  const inventory=end?.filter(chosen);
  const report=H.synthetic&&H.previewDay&&selection.items.length?{selection,inventory,timing}:null;
  const floating=`<section class="card floating-period">
    <div class="heading"><h2>${t('Результат за период','Period results')} · USD</h2>
      ${report?`<button class="more review-report">${t('Отчёт HTML','HTML report')}</button>`:''}</div>
    <div class="floating-row"><small>${t('Показатель','Metric')}</small><small>${t('Выбор','Selection')}</small><small>${t('Счёт','Account')}</small></div>
    ${metric('booked',t('Проведено','Booked'))}
    ${metric('before',t('Плавающий на начало','Opening floating P/L'))}
    ${metric('after',t('Плавающий на конец','Closing floating P/L'))}
    ${metric('change',t('Изменение плавающего','Floating P/L change'))}
    ${metric('value',t('Вклад от торговли','Trading contribution'))}
    <small>${state.end===last?t('Конец по снимку','Closing snapshot')+' · '+esc(H.cutoff):t('На конец дня','End of day')+' · '+esc(state.end)} · MT5</small>
    ${start&&end?'':`<small class="warn">${t('Для изменения и вклада нужны оба снимка на границах периода.','Change and contribution require both boundary snapshots.')}</small>`}
    ${revisionComparison()}
    ${postedDetails(postings,selection,account,funds)}
    ${contributionList(selection.items)}
    ${periodReconciliation(check)}
  </section>${riskSnapshot(inventory,state.end===last)}`;
  const quality=qualityOverview(start,inventory,timing,postings.filter(chosen));
  return {floating:floating+dailyDrawdown(check)+quality+(assignments?.overview(postings.filter(chosen))||''),comparison:selection.items.length?comparisonChart(selection):'',check,report};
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
// The private export may contain years of fills. Keep totals over the complete
// selection, but create position markup only when a breakdown is opened.
const breakdowns=new Map();
let nextBreakdown=0;
function positionPages(items,format,label=t('Ещё позиции','More positions')){
  if(!imported)return items.map(format).join('');
  const id=String(nextBreakdown++);
  let start=0;
  breakdowns.set(id,container=>{
    const batch=items.slice(start,start+25);
    start+=batch.length;
    container.insertAdjacentHTML('beforeend',batch.map(format).join('')+(start<items.length?
      `<button class="more" data-k="morePositions" data-v="${id}">${label} · ${num(start)} / ${num(items.length)}</button>`:''));
  });
  return `<div data-breakdown="${id}"></div>`;
}
root.addEventListener('toggle',e=>{
  if(!e.target.open||!imported)return;
  for(const container of e.target.querySelectorAll('[data-breakdown]:empty')){
    if(container.closest('details')===e.target)breakdowns.get(container.dataset.breakdown)?.(container);
  }
},true);
function bookingLink(d){
  return `<button class="rowOpen" data-k="bookingFill" data-v="${esc(d.pid)}" data-deal="${esc(d.id)}">#${esc(d.id)}</button>`;
}
function costList(items){
  const labels=[['commission',t('Комиссия','Commission')],['swap',t('Своп','Swap')],['fee',t('Сборы','Fees')]];
  const signed=v=>money(Number.isSafeInteger(v)?v:null);
  const cell=r=>labels.map(([key])=>signed(r[key])).join('');
  const incomplete=items.some(p=>p.costs==null);
  const totals=Object.fromEntries(labels.map(([key])=>[key,incomplete?null:items.reduce((sum,p)=>sum+p.components[key],0)]));
  return `<div class="cost-list">
    <div class="cost-line"><span>USD</span>${labels.map(([,title])=>`<span>${title}</span>`).join('')}</div>
    <div class="cost-line"><span>${t('Итого','Total')}</span>${cell(totals)}</div>
    ${positionPages(items,p=>`<details data-pid="${esc(p.pid)}">
      <summary>${esc(p.sym)} #${esc(p.pid)} · ${esc(owner(p.ea))} ${money(p.costs)}</summary>
      ${p.costs==null?`<small class="warn">${t('N/A · Проверьте состав проводок','N/A · Check booking components')}</small>`:''}
      ${p.postings.length?p.postings.map(d=>`<div class="cost-line">
        <span>${imported?bookingLink(d):'#'+esc(d.id)} · ${d.entry===0?t('Вход','Entry'):d.entry===1?t('Выход','Exit'):'N/A'}<br>${esc(d.ts)}</span>${cell(d)}</div>`).join(''):
        `<small>${t('Нет проводок за период','No bookings in this period')}</small>`}
      ${imported||state.end===last?button('costPosition',esc(p.pid),t('Вся позиция','Full position')):''}
    </details>`)}
  </div>`;
}
function comparisonItems(items){
  if(imported&&state.compareMetric==='booked')return `<div class="cost-list">
    ${positionPages(items,p=>`<details data-pid="${esc(p.pid)}"><summary>${esc(p.sym)} #${esc(p.pid)} · ${esc(owner(p.ea))} ${money(p.booked)}</summary>
      ${p.postings.map(d=>`<div class="pair">${bookingLink(d)} <span>${esc(d.ts)}</span> ${money(d.cash)}</div>`).join('')}
    </details>`)}</div>`;
  return state.compareMetric==='costs'?costList(items):contributionList(items,true);
}
function overlapDetails({shared,barTotal,extra},unique){
  if(!shared.length)return '';
  return `<details class="overlap-details">
    <summary class="warn compare-overlap">${t('Позиций в нескольких группах','Positions in multiple groups')} · ${num(shared.length)}.
      ${t('Как учтены повторы','How duplicates are counted')}</summary>
    <div class="pair"><span>${t('Сумма столбцов','Sum of bars')}</span>${money(barTotal)}</div>
    <div class="pair"><span>${t('В том числе повторы','Of which repeated')}</span>${money(extra)}</div>
    <div class="pair"><span>${t('Итог без повторов','Unique total')}</span>${money(unique)}</div>
    <small>${t('Из суммы столбцов вычитаем повторы с учётом знака. В итоге каждая позиция учитывается один раз.',
      'Subtract signed repeats from the sum of bars. Each position counts once in the total.')}</small>
    ${positionPages(shared,({item,groups,extra})=>`<div class="overlap-item">
      <div class="pair"><span>${esc(item.sym)} #${esc(item.pid)} · ${t('повторы','repeats')} × ${groups.length-1}</span>${money(extra)}</div>
      <small>${groups.map(g=>esc(g.name??g.id)).join(' · ')}</small>
      ${imported?button('costPosition',esc(item.pid),t('Вся позиция','Full position')):comparisonItems([item])}
    </div>`)}
  </details>`;
}
function symbolOwners(symbol){
  const {rows}=HistoryTools.compareContributions(symbol.items,[],[],openedOn,'magic',state.compareMetric,state.rank);
  return `<div class="symbol-owners"><small>${t('По владельцу входа','By entry owner')} · ${num(rows.length)}</small>
    ${rows.map(row=>`<details data-owner="${esc(row.id)}" data-symbol="${esc(symbol.id)}">
      <summary><span>${esc(owner(row.id))}</span>${money(row.amount)}</summary>
      ${comparisonItems(row.items)}
      ${row.items.some(p=>p.postings.length)?`<button class="rowOpen" data-k="inspect" data-v="${esc(row.id)}"
        data-symbol="${esc(symbol.id)}">${t('К сделкам','View deals')} · ${esc(symbol.id)}</button>`:
        `<small>${t('Нет проводок за период','No bookings in this period')}</small>`}
    </details>`).join('')}</div>`;
}
let overviewSelection=null;
function comparisonChart(selection){
  const symbols=state.compareBy==='symbol';
  const grouped=state.compareBy==='group',value=state.compareMetric==='value',costs=state.compareMetric==='costs';
  if(costs&&!Object.hasOwn(selection,'costs'))selection=HistoryTools.costSelection(selection);
  if(imported)overviewSelection=selection;
  const comparison=HistoryTools.compareContributions(selection.items,directory.groups,
    state.selected,openedOn,state.compareBy,state.compareMetric,state.rank);
  const {rows}=comparison;
  const max=Math.max(1,...rows.map(row=>Math.abs(row.amount??0)));
  const heading=symbols?(costs?t('Издержки по символам','Costs by symbol'):
    value?t('Вклад по символам','Contribution by symbol'):t('Проводки по символам','Bookings by symbol')):
    costs?(grouped?t('Издержки групп','Group costs'):t('Издержки по Magic','Costs by magic ID')):
    grouped?(value?t('Вклад групп','Group contribution'):t('Проводки групп','Group bookings')):
    (value?t('Вклад по Magic','Contribution by magic ID'):t('Проводки по Magic','Bookings by magic ID'));
  const info=costs?t('Комиссии, свопы и сборы по сделкам со знаком. Списания со знаком минус. Уже включены в проводки.',
    'Signed deal commissions, swaps and fees. Charges are negative. Already included in bookings.'):value?t('Проводки + изменение переоценки','Bookings + change in floating P/L'):
    t('Проведено с учётом издержек','Bookings including costs');
  const label=row=>symbols?row.id:grouped?(row.name??t('Вне групп','Ungrouped')):owner(row.id);
  return `<section class="card contribution value-compare">
    <div class="heading"><h2>${heading} <small>USD</small></h2>
      ${tabs('rank',[['best',t('Лучшие','Top')],['worst',t('Худшие','Bottom')]])}</div>
    <div class="compare-controls">
      ${tabs('compareBy',[['magic','Magic'],['group',t('Группы','Groups')],['symbol',t('Символы','Symbols')]])}
      ${tabs('compareMetric',[['booked',t('Проводки','Booked')],...imported?[]:[['value',t('Вклад','Value')]],['costs',t('Издержки','Costs')]])}
    </div>
    <small>${info} · ${value?'period-value-v1':'posted-usd-v2'}</small>
    <div class="pair compare-total"><span>${t('Выбор без повторов','Unique selection')}</span>${money(selection[state.compareMetric])}</div>
    ${value&&selection.value==null?`<small class="warn">${t('N/A · Нужны оба снимка','N/A · Both snapshots required')}</small>`:''}
    ${costs&&selection.costs==null?`<small class="warn">${t('N/A · Не все проводки сверены','N/A · Some bookings are unverified')}</small>`:''}
    ${overlapDetails(comparison,selection[state.compareMetric])}
    <div class="bars">${rows.map(row=>`<details class="compare-row" data-key="${esc(row.id)}">
      <summary class="bar"><span class="ea-label" title="${esc(label(row))}">${esc(label(row))}</span>
        <span class="meter">${row.amount==null?'':`<i class="${tone(row.amount)}" style="width:${Math.abs(row.amount)*100/max}%"></i>`}</span>
        ${money(row.amount)}</summary>
      ${symbols?symbolOwners(row):comparisonItems(row.items)}
      ${grouped||symbols?'':button('inspect',row.id,t('К сделкам','View deals'))}
    </details>`).join('')}</div>
    <div class="contribution-links">${grouped&&state.scope!=='manual'?
      button('directory','',t('Имена и группы','Names & groups')):go('rank',t('Весь рейтинг','Full ranking')+icon('arrow'),'more')}${clearMagic()}</div>
  </section>`;
}
function bookedDecline(list,path){
  const e=path.episode;
  if(!e)return `<small>${t('На наблюдаемых точках снижения нет.','No decline at the observed points.')}</small>`;
  const line=(key,title,point,absent)=>`<div class="pair" data-stage="${key}"><span>${title}</span>
    <span>${point?esc(list[point.first].ts):absent}</span>${money(point?.net??(key==='high'?0:null))}</div>`;
  const fills=list.slice(e.high?.after??0,e.low.after);
  const contributions=group(fills).sort((a,b)=>a.cash-b.cash);
  return `<details class="booked-decline"><summary>${t('От пика до минимума','Peak to trough')} · ${num(fills.length)}
    ${t('исполнений','fills')}</summary>
    <small>${t('Накопленный результат выбора','Cumulative selection result')} · MT5 · USD</small>
    ${line('high',t('Пик','Peak'),e.high,t('Начало периода','Period start'))}
    ${line('low',t('Минимум','Trough'),e.low)}
    ${line('recovery',t('Возврат','Recovery'),e.recovery,t('Не наблюдался в периоде','Not seen in this period'))}
    <small>${t('Изменение после пика до минимума включительно','Change after peak through trough')}</small>
    ${contributions.map(g=>`<details class="decline-owner" data-owner="${esc(g.ea)}">
      <summary>${esc(owner(g.ea))} · ${num(g.count)} ${money(g.cash)}</summary>
      ${positionPages(g.items,d=>`<div class="pair">${bookingLink(d)}<span>${esc(d.ts)} · ${esc(d.sym)}</span>${money(d.cash)}</div>`,
        t('Ещё исполнения','More fills'))}</details>`).join('')}
  </details>`;
}
function charts(list,stats,groups,comparison){
  const ordered=[...groups].sort((a,b)=>state.rank==='best'?b.cash-a.cash:a.cash-b.cash).slice(0,6);
  const max=Math.max(1,...ordered.map(x=>Math.abs(x.cash)));
  const series=state.mode==='fees'?stats.commission:state.mode==='cash'?stats.cash:stats.dd;
  return `<div class="split">
    <section class="card curve"><div class="heading"><h2>${t('Динамика','Performance')} <small>USD</small></h2>
      ${tabs('mode',[['cash',t('Итог','Net')],['drawdown',t('Просадка','Drawdown')],['fees',t('Комиссии','Commissions')]])}</div>
      <div class="caption">${money(series)} ${state.mode==='drawdown'?t('Снижение по проводкам без плавающей переоценки','Booked decline excluding floating P/L'):t('Накопительно по сделкам','Cumulative by deal')}</div>
      ${curve(stats.path?.points??list,Date.parse(state.start),Date.parse(state.end)+day,state.mode,0)}
      ${stats.path?`<small class="stamp-count">${t('Точек по времени MT5','MT5 timestamps')} · ${num(stats.path.points.length)}
        · ${t('С несколькими исполнениями','Multiple fills')} · ${num(stats.path.tied)}
        · ${t('Разные знаки','Mixed signs')} · ${num(stats.path.mixed)}.
        ${t('Исполнения одной миллисекунды объединены.','Fills in the same millisecond are combined.')}</small>`:''}
      ${stats.path&&state.mode==='drawdown'?bookedDecline(list,stats.path):''}
    </section>
    ${comparison||`<section class="card contribution"><div class="heading"><h2>${t('Проводки по Magic','Bookings by magic ID')} <small>USD</small></h2>
      ${tabs('rank',[['best',t('Лучшие','Top')],['worst',t('Худшие','Bottom')]])}</div>
      <div class="bars">${ordered.map(g=>`<button class="bar" data-k="inspect" data-v="${g.ea}">
        <span class="ea-label" title="${esc(owner(g.ea))}">${esc(owner(g.ea))}</span><span class="meter"><i class="${tone(g.cash)}" style="width:${Math.abs(g.cash)*100/max}%"></i></span>
        ${money(g.cash)}</button>`).join('')}</div>
      <div class="contribution-links">${go('rank',t('Весь рейтинг','Full ranking')+icon('arrow'),'more')}${clearMagic()}</div>
    </section>`}</div>`;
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
    `<small class="note">${imported?t('¹ Снижение со знаком минус по итогам миллисекунд MT5, без переоценки. Magic может объединять несколько версий советника.',
      '¹ Negative change from peak at MT5 millisecond boundaries, excluding floating P/L. A magic ID can cover multiple EA versions.'):t('¹ От пика проведённого результата внутри периода, без плавающей переоценки. Magic может объединять несколько версий советника.',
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
  const options=[['closed',t('Все закрытые','All closed')],['earlier',t('Вход до периода','Opened earlier')],['pending',t('Открыты с проводками','Open with postings')]];
  let exitFilter='';
  const exitLabel=x=>x==='ambiguous'?t('Порядок неизвестен','Unknown order'):reasonName(x);
  if(imported||hasExcursions){
    Object.assign(report,HistoryExcursions.closedGroups(report,byPosition,state.finalExit));
    if(closed.length)exitFilter=select('finalExit',t('Все причины закрытия','All final exits'),
      [...new Set(report.reasons.values())].sort(),x=>t('Закрытие · ','Final exit · ')+exitLabel(x));
    options.splice(1,0,['winners',t('Прибыльные','Profitable')],['losers',t('Убыточные','Losing')],['flatRows',t('В ноль','Flat')]);
  }
  const pendingMode=state.bucket==='pending',groupRows=report[state.bucket];
  const switcher=`<div class="report-tabs">${tabs('bucket',options.map(([id,name])=>[id,name+' · '+num(report[id].length)]))}${pendingMode?'':exitFilter}</div>`;
  const showRisk=hasExcursions&&!pendingMode;
  const risk=showRisk&&groupRows.length?excursionOverview(groupRows):null;
  const items=risk?.selected||groupRows;
  const ranking=showRisk&&H.moneyPaths&&state.bucket==='winners'&&items.length?
    winnerRisk(items,risk.label):'';
  const subtotal=imported&&!pendingMode?`<div class="closed-subtotal">
    <span>${t('В списке · за всю жизнь позиций','Listed positions · lifetime net')} · ${num(items.length)} · USD ${money(items.length?sum(items):null)}</span>
    <small>${t('Сверка выше включает все причины и результаты закрытия.','Reconciliation above includes all exit reasons and outcomes.')}</small></div>`:'';
  const top=overview+switcher+subtotal+ranking+(risk?.html||'');
  if(!items.length)return top+`<section class="card empty">${t('В этой группе нет позиций','No positions in this group')}</section>`;
  const col=state.positionSort,dir=state.positionDir;
  const when=r=>pendingMode?r.entry:r.exit;
  const value=r=>col==='time'?when(r).time:pendingMode?r.periodCash:r.cash;
  const head=(key,title)=>`<button data-k="positionSort" data-v="${key}">${title}${col===key?(dir>0?' ↑':' ↓'):''}</button>`;
  items.sort((a,b)=>dir*(value(a)-value(b))||when(b).time-when(a).time);
  const heads=[head('time',pendingMode?t('Вход · MT5','Entry · MT5'):t('Выход · MT5','Exit · MT5')),
    t('Владелец входа','Entry owner'),t('Символ','Symbol'),t('Вход','Side'),t('Лоты','Lots')];
  if(showRisk)heads.splice(3,0,t('MAE / MFE · пт','MAE / MFE · pts'));
  if(imported&&!pendingMode)heads.splice(3,0,t('Причина закрытия','Final exit'));
  if(pendingMode)heads.push(head('cash',t('За период','In period')));
  else heads.push(t('До периода','Earlier'),t('За период','In period'),head('cash',t('Чистыми','Net')));
  const title=options.find(([k])=>k===state.bucket)[1]+(risk?.label?' · '+esc(risk.label):'')+' · USD';
  const clear=risk?.label?`<button class="more" data-k="riskRange" data-v="">${t('К распределению','Back to distribution')}</button>`:'';
  return top+table(title,heads,
    sliced(items).map(r=>`<tr data-k="position" data-v="${r.pid}">
      <td>${button('position',r.pid,when(r).ts.slice(0,19))}</td>
      <td>${esc(owner(r.entry.ea))}</td><td>${esc(r.entry.sym)}</td>
      ${showRisk?excursionCell(r.pid):''}
      ${imported&&!pendingMode?`<td>${esc(exitLabel(report.reasons.get(r.pid)))}</td>`:''}
      <td><span class="tag ${side(r.entry.side)}">${side(r.entry.side)}</span></td>
      <td>${lotLabel(Number(r.entry.lots))}</td>
      ${pendingMode?'':`<td>${amount(r.prior,true)}</td>`}
      <td>${money(r.periodCash)}</td>${pendingMode?'':`<td>${money(r.cash)}</td>`}</tr>`).join(''),items.length,clear);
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
function inventoryOverview(list){
  const groups=HistoryTools.inventoryGroups(list);
  const line=(key,label)=>`<div class="floating-row" data-open-total="${key}">
    <span>${label}</span>${money(sum(groups,key))}${money(sum(opened,key))}</div>`;
  const max=Math.max(1,...groups.map(g=>Math.abs(g.cash)));
  const row=g=>`<details class="inventory-group" data-owner="${esc(g.ea)}" data-symbol="${esc(g.sym)}" data-side="${side(g.side)}">
    <summary>
      <span class="inventory-label">${esc(owner(g.ea))} · ${esc(g.sym)} <b class="tag ${side(g.side)}">${side(g.side)}</b>
        <small>${t('Позиций','Positions')} ${num(g.items.length)} · ${lotLabel(g.lots)} ${t('лота','lots')}</small></span>
      <span class="inventory-track" aria-hidden="true"><i class="${tone(g.cash)}" style="width:${50*Math.abs(g.cash)/max}%"></i></span>
      <span class="inventory-value">${money(g.cash)}<small>${t('Своп','Swap')} ${amount(g.swap,true)}</small></span>
    </summary>
    <div class="inventory-items">
      ${pair(t('Без свопа · USD','Excluding swap · USD'),amount(g.profit,true))}
      ${g.items.map(p=>`<button class="rowOpen" data-k="costPosition" data-v="${esc(p.pid)}">
        <span>#${esc(p.pid)} · ${esc(p.lots)} ${t('лота','lots')}</span>
        <span>${t('Своп','Swap')} ${amount(p.swap,true)}</span>${money(p.cash)}</button>`).join('')}
    </div></details>`;
  return `<section class="card floating-period inventory-overview">
    <h2>${t('Открытые позиции на момент снимка','Open positions at capture')} · USD</h2>
    <div class="floating-row"><small>${num(list.length)} / ${num(opened.length)}</small>
      <small>${t('Выбор','Selection')}</small><small>${t('Весь счёт','Account')}</small></div>
    ${line('profit',t('Без свопа','Excluding swap'))}
    ${line('swap',t('Накопленный своп','Accrued swap'))}
    ${line('cash',t('Плавающий итог','Floating P/L'))}
    <small>${sum(opened)===H.equity-H.balance?t('По счёту сверено с Equity − Balance.','Account total matches Equity − Balance.'):
        t('Расхождение с Equity − Balance.','Mismatch with Equity − Balance.')}
      ${t('Своп уже включён в итог. Даты обзора на снимок не влияют.','Swap is included. Overview dates do not change this snapshot.')}</small>
    <details class="inventory-groups"><summary>${t('По владельцу входа, символу и направлению','By entry owner, symbol and side')} · ${num(groups.length)}</summary>
      <small>${t('Сначала худший итог. Группировка не подтверждает принадлежность к одной сетке.',
        'Worst P/L first. Grouping does not establish a shared grid.')}</small>
      ${groups.map(row).join('')}</details></section>`;
}
function positions(list){
  return (imported?inventoryOverview(list):hasOpenRisk?openOverview(list):'')+table(t('Открытые позиции','Open positions'),[t('Владелец входа','Entry owner'),t('Символ','Symbol'),t('Тип','Side'),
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
  const live=active&&hasOpenRisk?H.openExcursions[active.pid]:null;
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
    ${pair(t('Удержание по часам MT5','Holding time on MT5 clock'),live?elapsed(live.spanMs):active?'N/A':elapsed(life.spanMs))}
    <small>${live?t('Время до учебного среза · часы MT5 и UTC совмещены.','Elapsed to synthetic cutoff · MT5 clock aligned to UTC.'):
      active?t('Нельзя сопоставить время снимка UTC и входа MT5 без смещения сервера.','Cannot compare UTC snapshot and MT5 entry without server offset.'):
       t('Разность меток MT5 без поправки на смену часового пояса.','Difference of MT5 timestamps without clock offset adjustments.')}</small>
    <div class="unmeasured">
      ${live||hasExcursions&&!active?'':`<small>${t('MAE/MFE недоступны · в снимке нет тиков','MAE/MFE unavailable · no ticks in snapshot')}</small>`}
      <small>${hasTrace?t('Данные отправителя показаны отдельно у входов','Sender evidence is shown separately for entries'):H.timing?t('Отправка и ответ советнику неизвестны · пинг не измерен','Sender request and reply unknown · ping unavailable'):
        t('Интервалы недоступны · нет времени регистрации ордера','Intervals unavailable · no order setup time')}</small>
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
        ${hasStops&&H.stops[id]?stopDetail(H.stops[id]):timingBar(r)}
        ${fields?pair(t('Регистрация · MT5','Setup · MT5'),r.setup)+
          pair(t('До первого исполнения','To first fill'),ms(r.first_ms))+
          pair(t('До полного исполнения','To full fill'),ms(r.full_ms))+
          pair(t('Между первым и последним','First to last fill'),ms(r.span_ms))+
          pair(r.status==='cancelled'?t('До отмены остатка','To cancellation'):t('До завершения','To completion'),ms(r.done_ms)):''}
        ${hasTrace?traceFields(id):''}
        ${hasSpreads?caseOrders[state.spreadCase].has(id)?quoteDetail(id,H.spreadCases[state.spreadCase].quotes,id===focus):
          `<small>${t('N/A · Нет связанных котировок учебной серии','N/A · No linked quotes in this synthetic series')}</small>`:
          hasQuotes?quoteDetail(id,H.quotes):''}
      </div>`;
    }).join('')}
  </section>`;
}
function positionAtPanel(ticket,showLow=false){
  const proof=periodProof(),deal=rows.find(r=>r.id===ticket);
  if(!proof||!deal||!proof.versions.some(([id])=>id===ticket))return;
  const pid=deal.pid,current=state.end===last;
  const cutoff=current?H.cutoff:state.end+' 23:59:59.999';
  const title=panelHeader(t('Позиция','Position')+' #'+esc(pid));
  let life;
  try{
    const active=current?liveById.get(pid):Object.hasOwn(proof.openLots,pid)?
      {pid,lots:proof.openLots[pid],cash:H.floatingSnapshots[state.end]?.[pid]}:null;
    life=HistoryTools.positionAt(byPosition.get(pid),active,Date.parse(state.start),stamp(cutoff)+1,ticket);
  }catch{
    panel.innerHTML=title+`<p class="warn">N/A · ${t('Проводки и остаток не удалось сверить.','Could not reconcile bookings and inventory.')}</p>`;
    panel.showModal();
    return;
  }
  const open=life.remaining>0;
  const excursion=open?periodQuotes()?.[pid]:null;
  const path=excursion?.moneyPath;
  const metric=(key,label,cents)=>`<div class="pair" data-cutoff="${key}"><span>${label}</span>${money(cents)}</div>`;
  panel.innerHTML=title+`<section class="position-cutoff">
    <p>${esc(deal.sym)} · ${side(life.steps[0].row.side)} · <strong>${open?t('Открыта','Open'):t('Закрыта','Closed')}</strong><br>
    ${esc(cutoff)} LAB-UTC · USD</p>
    ${pair(t('Остаток, лоты','Remaining lots'),lotLabel(life.remaining))}
    ${metric('period',t('Проводки за период','Period bookings'),life.periodCash)}
    ${metric('booked',t('Проводки с открытия','Bookings since entry'),life.booked)}
    ${open?metric('floating',t('Плавающий итог','Floating P/L'),life.floating):''}
    ${metric('total',t('Итог позиции на срез','Position P/L at cutoff'),life.total)}
    ${open&&life.floating==null?`<small class="warn">N/A · ${t('Нет оценки остатка.','Missing open position mark.')}</small>`:''}
    <small>${t('Итог с открытия включает переоценку остатка.','P/L since entry includes the open position mark.')} · position-path-v1</small>
    <h3>${t('Исполнения до среза','Fills through cutoff')} · ${life.steps.length}</h3>
    ${life.steps.map(({row:r,remaining,partial,inPeriod})=>`<article data-fill="${esc(r.id)}" class="${r.id===ticket?'selected-fill':''}">
      <b>${partial?t('Частичный выход','Partial exit'):r.entry?t('Выход','Exit'):t('Вход','Entry')} #${esc(r.id)}</b> ${money(r.cash)}
      ${r.id===ticket?`<small>${t('Выбранная проводка','Selected booking')}</small>`:''}
      <small>${esc(r.ts)}${inPeriod?'':t(' · до периода',' · before period')}</small>
      <small>${t('Ордер','Order')} #${esc(r.order)} · ${lotLabel(Number(r.lots))} × ${esc(r.price)} · ${t('остаток','left')} ${lotLabel(remaining)}</small>
    </article>`).join('')}
    ${path?moneyCard(path,life.steps[0].row):''}
    ${open?excursionCard(life.steps[0].row,excursion,true):''}
    ${button('fullFromCutoff',esc(ticket),current?t('Вся позиция','Full position'):
      t('Вся история, включая период после среза','Full history including later activity'))}
  </section>`;
  if(path)bindMoneyPath(path);
  if(!panel.open)panel.showModal();
  panel.scrollTop=0;
  if(showLow&&path?.summary?.lowIndex!=null){
    selectMoneyEvent(panel.querySelector('.path-step'),path.summary.lowIndex);
  }else panel.querySelector('[data-k=close]').focus({preventScroll:true});
}
function detail(pid,focus,showLow=false,episode=false,cutoffTicket=''){
  const items=byPosition.get(pid), d=items[0],active=liveById.get(pid);
  const path=active?(hasOpenRisk&&H.openExcursions[pid]?.moneyPath):(hasExcursions&&H.moneyPaths?.[pid]);
  const life=HistoryTools.lifecycle(items,active,Date.parse(state.start),Date.parse(state.end)+day);
  const tag=step=>{
    if(cutoffTicket&&step.row.time>=Date.parse(state.end)+day)return t('После среза','After cutoff');
    if(cutoffTicket&&step.row.id===cutoffTicket)return t('Выбранная проводка','Selected booking');
    if(studying()||viewingQuotes())return step.row.order===focus?t('Выбранный ордер','Selected order'):'';
    if(focus&&step.row.order===focus)return step.inPeriod?t('Выбранный ордер','Selected order'):t('Выбранный ордер · вне периода','Selected order · outside period');
    if(state.page!=='deals')return '';
    if(!step.inPeriod)return t('Вне периода','Outside period');
    if(!matchesExit(step.row))return t('Вне фильтра','Filtered out');
    return `<span class="matched">${t('В выборке','In selection')}</span>`;
  };
  panel.innerHTML=`<div class="heading"><h2>${esc(d.sym)} · ${esc(owner(d.ea))}</h2><button aria-label="${t('Закрыть','Close')}" data-k="close">${icon('close')}</button></div>
    ${cutoffTicket?button('positionAt',esc(cutoffTicket),t('← К срезу позиции','← Back to position cutoff')):''}
    <p>${t('Вся позиция','Full position')} #${pid} · ${active?t('открыта','open'):t('закрыта','closed')}</p>
    ${active?(hasOpenRisk?excursionCard(d,H.openExcursions[pid]):''):hasExcursions?excursionCard(d,H.excursions[pid]):''}
    ${path?moneyCard(path,d):''}
    ${positionSummary(life,active)}
    ${assignments?.detailCard(pid)||''}
    ${hasOpenRisk&&H.positionLevels?positionLevels(H.positionLevels[pid],items,active):''}
    ${orderTiming(items,focus)}
    <h2>${t('Исполнения','Executions')} · ${life.steps.length}</h2>
    ${life.steps.map(({row:r,remaining,partial},i)=>`<section class="execution" data-deal="${esc(r.id)}"><h2><span class="tag ${side(r.side)}">${side(r.side)}</span> ${partial?t('Частичный выход','Partial exit'):r.entry?t('Выход','Exit'):t('Вход','Entry')} · ${reasonName(r.reason)}</h2>
      <p class="when">${r.ts} MT5 <small>${tag(life.steps[i])}</small></p>
      ${pair(t('Сделка / ордер','Deal / order'),r.id+' / '+r.order)}
      ${pair(t('Magic исполнения','Execution magic'),r.magic)}
      ${pair(t('Лоты × цена','Lots × price'),lotLabel(Number(r.lots))+' × '+esc(r.price))}
      ${hasOpenRisk&&H.fillQuotes?fillQuoteDetail(r):''}
      ${pair(t('Остаток после сделки, лоты','Remaining lots'),lotLabel(remaining))}
      ${pair(t('Брутто','Gross'),amount(r.gross))}
      ${pair(t('Комиссия / своп / сбор','Commission / swap / fee'),[r.commission,r.swap,r.fee].map(x=>amount(x)).join(' / '))}
      ${pair(t('Чистыми · USD','Net · USD'),money(r.cash))}</section>`).join('')}`;
  if(path)bindMoneyPath(path);
  panel.showModal();panel.scrollTop=0;
  if(showLow||episode){
    const slider=panel.querySelector('.path-step'),s=path?.summary;
    const low=episode?s?.longestStart:s?.lowIndex;
    if(episode&&s)panel.querySelector('.path-summary details').open=true;
    if(slider&&low!=null)selectMoneyEvent(slider,low);
    else panel.querySelector('.money-path')?.scrollIntoView({block:'start'});
  }
  if(focus)panel.querySelector('.focused-order')?.scrollIntoView({block:hasSpreads||hasStops?'start':'center'});
}
function captureAge(){
  const ms=Date.now()-Date.parse(H.captured);
  if(!Number.isFinite(ms)||ms<0)return t('Проверьте часы устройства','Check device clock');
  if(ms<60000)return t('Меньше минуты назад','Less than a minute ago');
  const [unit,scale]=ms>=day?['day',day]:ms>=3600000?['hour',3600000]:['minute',60000];
  return new Intl.RelativeTimeFormat(en?'en':'ru').format(-Math.floor(ms/scale),unit);
}
function observedChange(a){
  const line=(key,label,value)=>`<div class="pair" data-delta="${key}"><span>${label}</span>${money(value)}</div>`;
  const parts=a.positions.map(p=>{
    const entry=byPosition.get(p.pid)[0];
    return `<div class="booking-change">
      ${button('costPosition',p.pid,esc(entry.sym)+' · '+esc(owner(entry.ea))+' · #'+esc(p.pid))} ${money(p.net)}
      <small>${t('Проводки','Bookings')} ${amount(p.booked,true)} · ${t('Переоценка без свопа','Floating change excl. swap')} ${amount(p.profit,true)}
      · Δ ${t('свопа в остатке','open swap')} ${amount(p.openSwap,true)}</small></div>`;
  }).join('');
  return `<section class="observed-change">
    <small>${t('Весь счёт между снимками, независимо от выбранных дат и фильтров. Включены и поздно поступившие проводки.',
      'Whole account between snapshots, independent of dates and filters. Includes late postings.')}</small>
    ${line('booked',t('Торговые проводки','Trading bookings'),a.booked)}
    ${line('external',t('Движение средств','Cash flow'),a.external)}
    ${line('balance','Δ Balance',a.balance)}
    ${line('profit',t('Изменение плавающего итога без свопа','Floating change excl. swap'),a.profit)}
    ${line('openSwap',t('Изменение свопа открытых позиций','Change in open swap'),a.openSwap)}
    ${line('equity','Δ Equity',a.equity)}
    ${line('net',t('Изменение Equity без движения средств','Equity change excluding cash flow'),a.net)}
    <details><summary>${t('В том числе своп','Of which swap')} ${money(a.bookedSwap+a.openSwap)}</summary>
      ${line('bookedSwap',t('Своп в проводках','Swap in bookings'),a.bookedSwap)}
      <small>${t('При переносе позиции в новые отчётные сутки своп меняет открытый остаток. При закрытии он переходит в проводки. Сумма уже учтена. Точное время начисления по двум снимкам неизвестно.',
        'Rollover changes open swap. On close it moves to bookings. Already included. Two snapshots cannot establish the exact posting time.')}</small></details>
    ${parts?`<details class="observed-positions"><summary>${t('Вклад позиций','Position contributions')} · ${num(a.positions.length)}</summary>${parts}</details>`:''}
  </section>`;
}
function observationSummary(a){
  if(!a)return '';
  const utc=s=>esc(s.slice(0,19).replace('T',' '))+' UTC';
  const line=(k,title)=>`<div class="pair" data-observed="${k}"><span>${title}</span>${money(a[k])}</div>`;
  return `<details class="observation-summary">
    <summary>${t('С первого снимка','Since first snapshot')} · ${t('Новых исполнений','New fills')} <b data-count>${num(a.tickets.length)}</b>
      · ${t('Δ Equity без движения средств','Δ Equity excluding cash flow')} ${money(a.net)} USD</summary>
    <small>${utc(a.start)} → ${utc(a.end)} · ${t('Весь счёт, включая поздние поступления. Фильтры страницы здесь не действуют.',
      'Entire account, including late arrivals. Page filters do not apply.')}</small>
    ${line('booked',t('Торговые проводки','Trading bookings'))}
    ${line('profit',t('Изменение плавающего итога без свопа','Floating change excl. swap'))}
    ${line('openSwap',t('Изменение свопа открытых позиций','Change in open swap'))}
    ${line('external',t('Движение средств','Cash flow'))}
    ${line('equity','Δ Equity')}
    <small>${t('Своп уже учтён','Swap already included')} ${money(a.bookedSwap+a.openSwap)}
      · ${t('из него в проводках','of which booked')} ${money(a.bookedSwap)}</small>
    <div class="observation-fills"></div>
  </details>`;
}
function bindObservationFills(){
  const group=root.querySelector('.observation-summary');
  if(!group||!H.changes.sinceFirst.tickets.length)return;
  const target=group.querySelector('.observation-fills');
  group.ontoggle=()=>{
    if(!group.open||target.childElementCount)return;
    const ids=new Set(H.changes.sinceFirst.tickets);
    const fills=rows.filter(d=>ids.has(d.id)).reverse();
    const size=25;
    function show(start){
      const end=Math.min(start+size,fills.length);
      target.innerHTML=`<div class="pair">${num(start+1)}–${num(end)} / ${num(fills.length)}
        <button data-step="-1" ${start?'':'disabled'}>${t('Назад','Previous')}</button>
        <button data-step="1" ${end<fills.length?'':'disabled'}>${t('Далее','Next')}</button></div>`+
        fills.slice(start,end).map(d=>`<button class="rowOpen" data-k="bookingFill" data-v="${esc(d.pid)}" data-deal="${esc(d.id)}">
          ${esc(d.ts)} MT5 · ${esc(d.sym)} · ${d.entry?t('Выход','Exit'):t('Вход','Entry')} ${side(d.side)}
          · ${esc(d.lots)} ${t('лот','lots')} · #${esc(d.id)} · ${money(d.cash)} USD</button>`).join('');
      target.querySelectorAll('[data-step]').forEach(b=>b.onclick=()=>show(start+Number(b.dataset.step)*size));
    }
    show(0);
  };
}
function recentUpdates(updates){
  if(!updates?.length)return '';
  const total=updates.reduce((n,u)=>n+(u.fills||0),0);
  return `<details class="recent-updates"><summary>${t('Последние обновления','Recent updates')} · ${num(updates.length)}
    · ${t('Новых исполнений','New fills')} ${num(total)}</summary>
    <small>${t('Весь счёт. Время снимка в UTC, время сделки по MT5. Поздние поступления включены.',
      'Entire account. Snapshot time in UTC, fill time in MT5. Includes late arrivals.')}</small>
    ${[...updates].reverse().map(u=>`<div class="pair" data-update="${esc(u.captured)}">
      <time>${esc(u.captured.slice(0,19).replace('T',' '))} UTC</time>
      ${u.review?`<span class="warn">${t('Версия отложена для сверки','Held for review')}</span>`:`
        <span>${t('Новых исполнений','New fills')} <b>${num(u.fills)}</b> ·
        ${t('Открыто позиций','Open positions')} ${num(u.openPositions)} ·
        ${t('Изменился вклад','Changed contributions')} ${num(u.changedPositions)}</span>
        ${u.links.map(([ts,id,pid])=>`<button class="rowOpen" data-k="bookingFill" data-deal="${esc(id)}" data-v="${esc(pid)}">
          ${esc(ts)} MT5 · ${t('К исполнению','Go to fill')} #${esc(id)}</button>`).join('')}
        ${u.fills>u.links.length?`<small>${t('Показаны последние 25 исполнений','Showing the latest 25 fills')}</small>`:''}`}
    </div>`).join('')}</details>`;
}
function bookingChanges(){
  const c=H.changes;
  if(!c)return '';
  const labels={added:t('Новые','New'),revised:t('Изменены','Revised'),missing:t('Нет в новой выгрузке','Missing from new export')};
  const entry=e=>e?`${esc(e.time)} · ${e.kind==='cash'?t('Средства','Cash'):t('Исполнение','Fill')} ${money(e.amount)}`:'—';
  function item([ticket,change]){
    const active=c.pending?change.before:change.after;
    const fields=Object.entries(change.fields||{}).map(([key,[a,b]])=>
      `<small>${esc(key)}${['profit','commission','swap','fee'].includes(key)?' · USD '+amount(a)+' → '+amount(b):' '+esc(a)+' → '+esc(b)}</small>`).join('');
    return `<div class="booking-change"><b>#${esc(ticket)} · ${labels[change.status]}</b>
      <div>${entry(change.before)} → ${entry(change.after)}</div>${fields}
      ${active?.position?`<button class="rowOpen" data-k="bookingFill" data-v="${esc(active.position)}" data-deal="${esc(ticket)}">
        ${c.pending?t('Открыть прежнее исполнение','Open previous fill'):t('К исполнению','Go to fill')}</button>`:''}</div>`;
  }
  const dates=Object.keys(c.days).sort().reverse();
  return observationSummary(c.sinceFirst)+recentUpdates(c.recent)+`<details class="export-changes${c.pending?' disputed':''}" ${c.pending?'open':''}>
    <summary>${c.pending?t('Требуется сверка · показан прежний снимок','Review required · showing previous snapshot'):
      dates.length?t('Изменения по счёту','Account changes'):t('За последнее обновление проводки не изменились','Bookings unchanged since previous snapshot')}
      · ${dates.length?Object.keys(labels).map(k=>labels[k]+' '+num(c[k])).join(' · '):'MT5'}
      ${c.account?' · Δ Equity '+money(c.account.equity)+' USD':''}</summary>
    <small>${esc(c.previous.slice(0,19).replace('T',' '))} → ${esc(c.current.slice(0,19).replace('T',' '))} UTC · USD</small>
    ${c.account?observedChange(c.account):''}
    ${c.pending?`<p>${t('Ни одно изменение не применено. Отсутствие строки не подтверждает отмену. Ниже разница между файлами.',
      'No changes applied. A missing row does not confirm cancellation. Differences between files are shown below.')}</p>`:''}
    ${dates.map(date=>{
      const d=c.days[date];
      return `<details class="change-day"><summary>${esc(date)} MT5 · ${t('Торговля','Trading')} ${money(d.booked)}
        · ${t('Движение средств','Cash flow')} ${money(d.external)}</summary>
        ${Object.entries(d.items).map(item).join('')}</details>`;
    }).join('')}</details>`;
}
function orderCoverage(){
  const c=H.orderCoverage,m=c.measured;
  const line=(key,label,n)=>`<div class="pair" data-coverage="${key}"><span>${label}</span><b>${n==null?'N/A':num(n)}</b></div>`;
  const outcomes=orderOutcomes();
  const without=Object.entries(c.withoutFills||{}).filter(([,n])=>n>0);
  return `<section class="order-coverage"><b>${t('Ордеры во всей выгрузке','All orders in export')} · ${m?'v2':'v1'}</b>
    ${line('orders',t('По счётчику MT5','MT5 order count'),c.orders)}
    ${line('linked',t('Разных ордеров в исполнениях','Distinct orders referenced by fills'),c.linked)}
    ${line('multiple',t('С несколькими исполнениями','With multiple fills'),c.multiple)}
    ${c.unlinkedFills?line('unlinked',t('Исполнений без номера ордера','Fills without an order ID'),c.unlinkedFills):''}
    ${line('difference',m?t('Без исполнений в выгрузке','Without fills in export'):t('Разница со счётчиком','Difference from MT5 count'),c.difference)}
    ${without.length?`<small>${t('Статусы MT5 у ордеров без исполнений в выгрузке','MT5 states for orders without fills in this export')}</small>
      ${without.map(([key,n])=>`<details class="unfilled-orders" data-status="${key}">
        <summary data-coverage="unfilled-${key}">${outcomes[key]} · <b>${num(n)}</b></summary>
        <div></div></details>`).join('')}
      ${c.withoutFills.filled?`<small class="warn">${t('Есть статус «Исполнен» без связанной сделки. Проверьте охват истории.',
        'Filled orders lack linked deals. Check history coverage.')}</small>`:''}`:''}
    ${m?`${line('undated',t('Без даты регистрации','Missing setup date'),c.undated)}
      ${line('first',t('Измерено до первого исполнения','Measured to first fill'),m.first_ms)}
      ${line('full',t('Измерено до полного исполнения','Measured to full fill'),m.full_ms)}
      ${line('span',t('Измерено между первым и последним исполнениями','Measured from first to last fill'),m.span_ms)}
      ${line('done',t('Измерено до завершения ордера','Measured to order completion'),m.done_ms)}`:
      `<small>${t('Статусы ордеров неизвестны. Разница не доказывает отмены или пропуски. Время до исполнения · N/A, для регистрации ордера нужна выгрузка v2.',
        'Order states are unknown. The difference does not establish cancellations or gaps. Time to fill is N/A. A v2 export is required for setup times.')}</small>`}
    </section>`;
}
function exportStatus(snap){
  return `<details class="export-status"><summary>${t('Локальный снимок','Local snapshot')} · <time datetime="${esc(H.captured)}">${captureAge()}</time>
    <span>${t('Какие данные доступны','Data availability')}</span></summary>
    <div><p>${t('Собрано','Captured')} ${snap} · ${t('Последнее исполнение','Last fill')} ${esc(rows.at(-1).ts)} MT5</p>
    <p>${location.href==='about:srcdoc'?t('Обзор обновляется из файла. В открытой карточке или форме обновление отложено.',
      'The overview follows a local file. Updates wait while a dialog is open.'):
      t('Файл не получает сделки из терминала. После новой выгрузки и сборки обновите вкладку.',
      'This file receives no live trades. Reload after exporting and rebuilding the dashboard.')}</p>
    <p>${t('Проводки по счёту','Account bookings')} · ${num(Object.keys(imported).length)} ${t('дат с операциями','dates with activity')} ·
      ${num(rows.length)} ${t('исполнений','fills')} · ${t('Полнота истории независимо не подтверждена.','Coverage has no independent confirmation.')}</p>
    ${orderCoverage()}
    <p>MAE/MFE · ${t('N/A · нет тиков за время жизни позиции.','N/A · no ticks covering the position lifetime.')}</p>
    <p>${t('Переоценка за период · N/A · нужны оценки на обеих границах периода.',
      'Period revaluation · N/A · marks are required at both boundaries.')}</p>
    ${H.changes?'':`<p>${t('Сравнение проводок · N/A · нет предыдущего снимка с подтверждённой привязкой к этому источнику.',
      'Booking comparison · N/A · no previous snapshot linked to this source.')}</p>`}
    ${state.page==='home'&&viewStorage?`<p>${t('Вид обзора сохранён в этом браузере.','Overview saved in this browser.')}
      <button class="more" data-k="resetOverview">${t('Сбросить вид','Reset view')}</button></p>`:''}</div></details>`;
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
      t('N/A · нет времени регистрации','N/A · no setup times'))}
    ${pair(t('Позиций / открыто','Positions / open'),num(byPosition.size)+' / '+num(opened.length))}
    ${pair(t('Magic отличается от входа','Magic differs from EA entry'),num(mismatch))}
    <p>${t('Результат отнесён к Magic открытия по идентификатору позиции. Включены частичные выходы, комиссии, свопы и сборы. Ручные входы учтены отдельно.',
    'P/L follows the entry magic via position ID. Partial exits, commissions, swaps and fees are included. Manual entries are separate.')}</p>
    <p>${t('Суммы сверены с Balance и Equity в снимке. Независимого подтверждения полноты истории нет. Время операций дано по шкале MT5.',
    'Totals match the snapshot balance and equity. Coverage has no independent confirmation. Deal times use the MT5 clock.')}</p>
    <h2>${t('Балансовые операции','Balance operations')}</h2>${H.funds.map(([s,v])=>pair(s.slice(0,19),money(v))).join('')}</section></div>
    ${H.synthetic&&H.drawdownLab?drawdownLab(H.drawdownLab):''}`;
}
function render(){
  const previousLookup=imported&&root.querySelector('.ticket-lookup[open]');
  breakdowns.clear();
  overviewSelection=null;
  document.documentElement.lang=en?'en':'ru';
  document.documentElement.dataset.theme=light?'light':'dark';
  const labLink=labPage?`<a class="lab-link" href="index.html#${en?'en':'ru'}-${light?'light':'dark'}">
    ← ${t('Все примеры','All examples')} · DEMO / SYNTHETIC DATA</a>
    ${dayComparison?`<div class="revision-nav"><b>${correctedDay?t('Исправленная сводка','Corrected overview'):
      t('Исходная сводка','Original overview')}</b>${revisionLink()}</div>`:''}`:'';
  if(viewError){
    const reason=viewError==='magic'?t('Сохранённый Magic недоступен.','Saved magic ID unavailable.'):
      viewError==='symbol'?t('Сохранённый символ недоступен.','Saved symbol unavailable.'):
      viewError==='group'?t('Сохранённые группы недоступны для этого снимка.','Saved groups unavailable for this snapshot.'):
      t('Не удалось восстановить настройки.','Could not restore preferences.');
    root.innerHTML=`<main><div class="workspace">${labLink}<h1>TradeScope · DEMO</h1>
      <p role="alert">${reason} ${t('Сводка скрыта до сброса выбора.','Overview hidden until you reset the selection.')}</p>
      <button class="primary" data-k="resetOverview">${imported?t('Открыть последний торговый день','Open the last trading day'):
        t('Сбросить вид и открыть сегодня','Reset view and open today')}</button></div></main>`;
    return;
  }
  saveOverview();
  const page=state.page, current=page==='open',appName=logo+'TradeScope';
  const snap=H.captured.slice(0,16).replace('T',' ')+' UTC';
  const grid=page==='months'&&state.monthView==='days'?calendarMonth():null;
  const from=Date.parse(grid?.focus.from??state.start),until=Date.parse(grid?.focus.through??state.end)+day;
  const base=page==='orders'?[]:rows.filter(d=>d.time>=from&&d.time<until&&belongs(d)
    &&(page!=='deals'||matchesExit(d)));
  const selected=HistoryTools.select(current?opened.filter(belongs):base,directory.groups,state.selected,openedOn);
  const lesson=studying()||viewingQuotes()||viewingTrace();
  const cohort=page==='orders'&&!lesson?HistoryOrders.select(orders,from,until,state,
    HistoryTools.matcher(directory.groups,state.selected,openedOn)):null;
  const timing=page==='home'&&H.timing?HistoryOrders.overview(orders,from,until,state,
    HistoryTools.matcher(directory.groups,state.selected,openedOn),hasPrices?H.studies.shift:null):null;
  const execution=timing?executionOverview(timing)+(hasStops?stopOverview(from,until):''):'';
  const {floating='',comparison='',check,report}=page==='home'&&hasOpenRisk&&H.floatingSnapshots?floatingOverview(from,until,timing):
    page==='home'&&imported?{floating:importedOverview(selected.included,from,until),
      comparison:selected.included.length?comparisonChart(HistoryTools.contributions(selected.included,null,null)):''}:{};
  const badge=imported&&H.changes?.pending?go('audit',t('Прежний баланс','Previous balance'),'warn'):check?`<button class="verified ${check.status}" data-k="periodCheck">
    ${icon('source')}${checkLabel(check.status)}</button>`:go('audit',icon('source')+t('Баланс совпал','Balance matched'),'verified');
  const closeLabel=state.end===last?H.cutoff:t('Конец дня','End of day')+' '+state.end;
  const accountLine=check?`<button class="accountline period-account" data-k="periodCheck">
    <small>${esc(closeLabel)} · MT5</small>
    <span>Balance ${amount(check.balance.after)} / Equity ${amount(check.equity.after)} USD</span>
    ${check.balance.after==null||check.equity.after==null?`<small class="warn">${t('Нет полного снимка счёта','Missing account snapshot')}</small>`:''}
  </button>`:go('audit','Balance '+amount(H.balance)+' &nbsp; / &nbsp; Equity '+amount(H.equity)+' USD','accountline');
  const list=current?[]:selected.included,live=current?selected.included:[],stats=totals(list),groups=group(list);
  const winners=page==='home'&&hasExcursions&&H.moneyPaths?winnerOverview(list,from,until):'';
  const monthTabs=page==='months'?`<div class="report-tabs">${tabs('monthView',[
    ['summary',t('Сводка','Summary')],['days',t('Календарь','Calendar')]])}</div>`:'';
  const ledgerTabs=page==='deals'?`<div class="report-tabs">${tabs('ledger',[
    ['fills',t('Исполнения','Deals')],['closed',t('Закрытые позиции','Closed positions')]])}</div>`:'';
  const dealView=()=>state.ledger==='closed'?closedView(list,from,until):deals(list);
  const orderTabs=page==='orders'&&(hasStudy||hasQuotes||hasTrace)?`<div class="report-tabs">${tabs('orderView',[
    ...(hasTrace?[['trace',t('Запрос и ответ','Request and reply')]]:[]),
    ...(hasStudy?[['study',hasPrices?t('Задержка и цена','Latency and price'):hasSpreads?t('Задержка и спред','Latency and spread'):t('Сдвиг медианы','Median shift')]]:[]),
    ...(hasQuotes?[['quotes',t('Котировки','Quotes')]]:[]),
    ['distribution',t('Распределение','Distribution')]])}</div>`:'';
  const title=page==='home'?t('Результаты торговли','Trading results'):nav().find(n=>n[0]===page)[2];
  const empty=`<section class="card empty"><h2>${t('Нет операций по выбору','No matching operations')}</h2><p>${t('Проверьте период, Magic и символ.','Check period, magic and symbol.')}</p>
    <button class="primary" data-k="reset">${t('Сбросить фильтры','Reset filters')}</button>${clearMagic()}</section>`;
  root.innerHTML=`<aside class="nav"><div class="logo">${appName}</div>
    <small>${t('Аналитика','Analytics')}</small><nav>${nav().map(([id,i,name,short])=>`<button data-k="page" data-v="${id}" aria-label="${name}" aria-current="${id===page?'page':'false'}">${icon(i)}${short&&H.timing?`<span class="long-label">${name}</span><span class="short-label">${short}</span>`:name}</button>`).join('')}</nav>
    <div class="foot"><b>TICKMILL · DEMO</b><span>${t('Локальный снимок','Local snapshot')}</span><small>${snap}</small></div></aside>
    <main><header><div class="compact">${appName}</div><div class="topline">${imported?'':'<span class="dot positive"></span>'}Tickmill-Demo
      <span> / </span> USD <span> / </span> ${t('Снимок файла','File snapshot')} ${snap}</div>
      <div class="tools">${badge}
      ${dayViewKey&&!imported&&page==='home'?`<button class="tool" data-k="resetOverview">${t('Сбросить вид','Reset view')}</button>`:''}
      <button class="tool" data-k="lang">${en?'RU':'EN'}</button>
      <button class="tool" data-k="theme" aria-label="${t('Тема','Theme')}">${icon(light?'moon':'sun')}</button></div></header>
    <div class="workspace">${labLink}<div class="title"><div><h1>${title}</h1>
      <p>${lesson?t('Фиксированные учебные серии','Fixed training series'):current||page==='audit'?snap:displayDate(state.start)+' — '+displayDate(state.end)+' · MT5'} · Tickmill-Demo</p></div>
      ${page==='audit'?'':accountLine}</div>
      ${imported?`<div class="snapshot-tools">${exportStatus(snap)}${lookupForm()}</div>`+
        (page==='home'||H.changes?.pending?bookingChanges():''):''}
      ${!viewStorage?`<p class="warn" role="status">${t('Вид не сохраняется. Хранилище браузера недоступно.','View not saved. Browser storage unavailable.')}</p>`:''}
      ${page==='home'&&hasOpenRisk&&H.previewDay&&H.monitoring?sourceOverview():''}
      ${returnLink()}
      ${H.synthetic&&H.labPage&&H.rolloverExample&&page==='deals'&&state.ledger==='closed'?
        button('rolloverExample','',t('Пример · Своп за двое суток','Example · Two overnight swaps')):''}
      ${orderTabs}
      ${page==='audit'?audit():viewingTrace()?responseReport():viewingQuotes()?quoteReport():studying()?shiftReport():ledgerTabs+monthTabs+filters()+groupChips(cohort||selected,current)+floating+(cohort?orderReport(cohort):grid?dayGrid(list,grid):current?(live.length?positions(live):empty):!list.length?comparison+winners+execution+(comparison?'':empty):
        (page==='deals'?dealView():cards(list,stats,groups)+winners+execution+(page==='months'?months(list):(page==='home'?charts(list,stats,groups,comparison):'')+ranking(groups))))}
      <footer><span>${t('Доступная история MT5 · без онлайн-обновлений · полнота независимо не подтверждена','Available MT5 history · offline snapshot · coverage not independently verified')}</span>
      <span>${t('Снимок счёта','Account snapshot')} · ${snap}</span></footer>
    </div></main>`;
  if(imported){
    bindLookup(previousLookup);
    bindUnfilledOrders();
    bindObservationFills();
  }
  assignments?.bind();
  const monitor=root.querySelector('.source-monitor');
  if(monitor)monitor.ontoggle=()=>{if(monitor.isConnected)state.sourceOpen=monitor.open;};
  const profiles=root.querySelector('.execution-profiles');
  if(profiles)profiles.ontoggle=()=>{if(profiles.isConnected)state.profilesOpen=profiles.open;};
  if(report)root.querySelector('.review-report').onclick=()=>{
    const inventory=report.inventory;
    const reports=periodQuotes();
    const q=HistoryTools.snapshotQuality(null,inventory,reports);
    const risk=HistoryTools.openRisk(inventory,reports);
    const quoteStatus=new Map((risk?.items||[]).map(({p,status})=>[p.pid,status]));
    const swapIssues=new Map((risk?.items||[]).filter(r=>r.swapIssue).map(({p,swapIssue})=>[p.pid,swapIssue]));
    previewHistoryReport({selection:report.selection,timing:report.timing,quoteStatus,swapIssues,start:state.start,end:state.end,
      cutoff:H.cutoff,scope:state.scope,magic:!!state.ea,symbol:!!state.sym,groups:state.selected.length,
      quotes:q.points==null?null:{n:q.points,total:inventory.length}});
  };
  if(page==='home'&&list.length)bindCurve(stats.path?.points??list,Date.parse(state.start),Date.parse(state.end)+day,state.mode);
}
document.addEventListener('click',e=>{
  const b=e.target.closest('[data-k]'); if(!b)return;
  const {k,v}=b.dataset;
  if(k==='resetOverview'&&dayViewKey)return resetOverview();
  if(k==='archiveBooking'&&dayComparison){
    const row=[...root.querySelectorAll('.cost-source')].find(el=>el.dataset.booking===v);
    if(row){
      for(let section=row;section;section=section.parentElement.closest('details'))section.open=true;
      row.querySelector('summary').focus({preventScroll:true});
      row.scrollIntoView({block:'center'});
    }
    return;
  }
  if(k==='basisTick'){
    const tick=panel.querySelectorAll('.excursion-card .tick-row')[Number(v)];
    if(tick){
      tick.closest('details').open=true;
      tick.tabIndex=-1;
      tick.focus({preventScroll:true});
      tick.scrollIntoView({block:'center'});
    }
    return;
  }
  if(k==='moreBookings')return moreBookings(b);
  if(k==='morePositions'){
    const container=b.parentElement;
    b.remove();
    return breakdowns.get(v)?.(container);
  }
  // These controls affect only the comparison. A full render invalidates the
  // selection when filters, groups, locale, period or the active page change.
  if(overviewSelection&&['rank','compareBy','compareMetric'].includes(k)&&b.closest('.value-compare')){
    const card=b.closest('.value-compare');
    for(const slot of card.querySelectorAll('[data-breakdown]'))breakdowns.delete(slot.dataset.breakdown);
    state[k]=v;
    saveOverview();
    card.outerHTML=comparisonChart(overviewSelection);
    root.querySelector('.value-compare [data-k="'+k+'"][aria-pressed=true]')?.focus({preventScroll:true});
    return;
  }
  if(k==='latestTrade'){
    Object.assign(state,lastTradingDay());
    render();return;
  }
  if(k==='levelFill'||k==='fillQuote'||k==='bookingFill'){
    if(k!=='levelFill')detail(v);
    const deal=k!=='levelFill'?b.dataset.deal:v;
    const row=[...panel.querySelectorAll('.execution')].find(el=>el.dataset.deal===deal);
    if(row){
      row.tabIndex=-1;
      row.focus({preventScroll:true});
      row.scrollIntoView({block:'center'});
    }
    return;
  }
  if(k==='ddPoint')return focusDrawdownPoint(b);
  if(k==='periodCheck'){
    const panel=root.querySelector('.period-check');
    panel.open=true;
    panel.querySelector('summary').focus({preventScroll:true});
    panel.scrollIntoView({block:'center'});
    return;
  }
  if(k==='winners'){
    remember();
    Object.assign(state,{page:'deals',ledger:'closed',bucket:'winners',winnerMetric:'amount',riskRange:'',finalExit:'',exit:'',offset:0});
    render();
    const target=root.querySelector('.winner-risk');
    if(target){target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:'start'});}
    return;
  }
  if(k==='openSelection'){
    remember();
    Object.assign(state,{page:'open',offset:0});
    render();window.scrollTo(0,0);return;
  }
  if(k==='winnerMetric'){
    state.winnerMetric=v;
    render();
    root.querySelector('.winner-risk [aria-pressed=true]')?.focus({preventScroll:true});
    return;
  }
  if(k==='position')return detail(v,b.dataset.order,b.hasAttribute('data-low'),b.hasAttribute('data-episode'));
  if(k==='costPosition')return detail(v);
  if(k==='positionAt')return positionAtPanel(v,b.hasAttribute('data-low'));
  if(k==='rolloverExample')return showRollover();
  if(k==='fullFromCutoff'){
    const deal=rows.find(r=>r.id===v);
    if(deal)return detail(deal.pid,null,false,false,v);
    return;
  }
  if(k==='close')return panel.close();
  if(k==='sourceCase'){
    Object.assign(state,{sourceCase:v,sourceOpen:true});
    render();
    root.querySelector('[data-k="sourceCase"][aria-pressed=true]')?.focus({preventScroll:true});
    return;
  }
  if(k==='traceMode'||k==='readCase'){
    state[k]=v;
    render();
    root.querySelector('[data-k="'+k+'"][aria-pressed=true]')?.focus({preventScroll:true});
    return;
  }
  if(k==='windowOrders'){
    state.windowOrders=v;
    state.offset=0;
    render();
    const heading=root.querySelector('.book .heading h2');
    heading.tabIndex=-1;
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'start'});
    return;
  }
  if(['block','series','execution'].includes(k))state.windowOrders='current.all';
  if(k==='execution'){
    remember();
    Object.assign(state,{page:'orders',orderView:v==='study'?'study':'distribution',
      leg:['entry','exit','unknown'].includes(v)?v:'',direction:'',volume:'',outcome:'',
      interval:'first_ms',bin:HistoryOrders.thresholds.has(v)||v.startsWith('reason-')?v:'all',offset:0});
    if(b.hasAttribute('data-leg'))Object.assign(state,HistoryOrders.profileFilters(b.dataset));
    if(v==='study')Object.assign(state,{series:'shift',block:b.dataset.block});
    render();
    window.scrollTo(0,0);
    if(state.bin!=='all'){
      const heading=document.querySelector('.book .heading');
      if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});heading.scrollIntoView({block:'start'});}
    }
    return;
  }
  if(k==='spreadCase'&&state.orderView==='distribution'){
    state.spreadCase=v;
    render();
    root.querySelector('.order-stream [aria-pressed=true]')?.focus({preventScroll:true});
    return;
  }
  if(k==='bin')state.bin=state.bin===v?'all':v;
  if(k==='riskRange')state.riskRange=state.riskRange===v?'':v;
  else if(!['next','prev','lang','theme','positionSort'].includes(k))state.riskRange='';
  if(!['riskRange','bucket','next','prev','lang','theme','positionSort'].includes(k))state.finalExit='';
  if(k==='interval')state.interval=v;
  if(k==='series'){state.series=v;state.block=v==='isolated'?'1':'2';}
  if(k==='block'||k==='orderView'||k==='quoteId'||k==='spreadCase')state[k]=v;
  if(!['next','prev','lang','theme','bin'].includes(k))state.bin='all';
  const origin=k==='page'?trail.findLastIndex(s=>s.page===v):-1;
  if(k==='returnView'||origin>=0){
    if(origin>=0)trail.length=origin+1;
    const {scroll,expandedOwner,...previous}=trail.pop();
    state=previous;
    render();
    if(expandedOwner){
      const row=[...root.querySelectorAll('.symbol-owners details[data-owner]')].find(el=>
        el.dataset.symbol===expandedOwner.symbol&&el.dataset.owner===expandedOwner.id);
      if(row){
        row.closest('.compare-row').open=true;
        row.open=true;
        row.querySelector('[data-k="inspect"]')?.focus({preventScroll:true});
      }
    }
    window.scrollTo(0,scroll);return;
  }
  if(k==='page'||k==='reset'||k==='directory')trail.length=0;
  if(k==='inspect'){
    remember();
    if(b.dataset.symbol){
      trail.at(-1).expandedOwner={symbol:b.dataset.symbol,id:v};
      state.sym=b.dataset.symbol;
    }
  }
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
  if(['mode','page','rank','monthView','compareBy','compareMetric'].includes(k))state[k]=v;
  if((k==='page'||k==='reset')&&state.period==='all')choosePeriod('all');
  render();
  if(['page','inspect','reset','monthDeals','monthRank','dayDeals'].includes(k))window.scrollTo(0,0);
  if(k==='focusMonth'&&b.closest('.monthly'))window.scrollTo(0,0);
  if(['next','prev'].includes(k))document.querySelector('.book')?.scrollIntoView();
  if(k==='bin'||k==='riskRange'){
    const reset=k==='bin'?state.bin==='all':!state.riskRange;
    const target=document.querySelector(reset?(k==='bin'?'.order-summary':'.excursion-summary'):'.book .heading');
    if(target){target.tabIndex=-1;target.focus({preventScroll:true});target.scrollIntoView({block:'start'});}
  }
});
root.addEventListener('change',e=>{
  if(e.target.id==='dd-omit'){state.drawdownGap=e.target.checked;return;}
  const field=e.target.dataset.filter;
  if(!field)return;
  if(field==='start'||field==='end'){
    if(!e.target.value||!e.target.validity.valid)return render();
    if(imported)state.followTrade=false;
    state[field]=e.target.value;state.period='custom';state.back=0;state.focusMonth='';
    if(state.start>state.end)state[field==='start'?'end':'start']=state[field];
  }else state[field]=e.target.value;
  if(field!=='finalExit'){state.bucket='closed';state.finalExit='';}
  state.riskRange='';
  state.bin='all';
  state.offset=0;
  render();
});
restoreOverview();
if(imported)setInterval(()=>{
  const age=root.querySelector('.export-status time');
  if(age)age.textContent=captureAge();
},60000);
if(labPage&&/^#(en|ru)-(light|dark)(-compare)?$/.test(location.hash)){
  en=location.hash.startsWith('#en');
  light=location.hash.includes('-light');
  if(dayComparison&&location.hash.endsWith('-compare'))choosePeriod('day');
}
render();
if(dayComparison&&location.hash.endsWith('-compare')){
  root.querySelector('.day-revisions')?.scrollIntoView({block:'center'});
}
