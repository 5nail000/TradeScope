const root=document.querySelector('#app'),panel=document.querySelector('#panel');
const initial=()=>({account:'Lab A',days:30,groups:[],route:'overview',curve:'cash',breakdown:'ea',
  page:0,sort:'time',dir:-1,result:'all',ea:null,symbol:null,version:null,config:null,magic:null,
  strategy:null,side:null,group:null,focusEA:null,issue:null,query:'',riskSymbol:null,riskMetric:'mae'});
let state=initial(), data, byOrder, view, visible, drill, origin, distributionRows;
const filterKeys=['ea','symbol','version','config','magic','strategy','side'];
const orderKey=(a,id)=>JSON.stringify([a,id]);
function lagFor(r) {
  const ms=byOrder.get(orderKey(r.account,r.order))?.registered;
  return ms==null || ms>r.time?null:r.time-ms;
}
const tabs=(action,items,current)=>`<div class="tabs">${items.map(([id,label])=>
  `<button data-action="${action}" data-value="${id}" aria-pressed="${id===current}">${label}</button>`).join('')}</div>`;
const option=(id,label,current)=>`<option value="${esc(id)}" ${id===current?'selected':''}>${esc(label)}</option>`;
const tool=(key,label,glyph)=>`<button data-action="${key}" title="${label}" aria-label="${label}" class="tool">${icon(glyph)}</button>`;
function emptyState() {
  return `<section class="card empty"><h2>${t('Для этих фильтров нет операций','No transactions match these filters')}</h2>
  <p>${t('Попробуйте другой период или состав групп.','Try another period or group selection.')}</p>
  <button data-action="reset" class="primary">${t('Сбросить фильтры','Reset filters')}</button></section>`;
}
function boot() {
  root.innerHTML=`<div class="empty" role="status">${t('Собираем сводку…','Preparing your overview…')}</div>`;
  try {
    data=Trace.model(applyGroups(Market.generate(),custom));
    byOrder=new Map(data.orders.map(o=>[orderKey(o.account,o.id),o]));
    render();
  } catch(e) {
    console.error(e);
    root.innerHTML=`<div class="empty" role="alert"><h2>${t('Не удалось собрать сводку','Cannot load the overview')}</h2><button class="primary" data-action="retry">${t('Повторить','Try again')}</button></div>`;
  }
}
function refreshView() {
  view=Trace.select(data,{...Object.fromEntries(filterKeys.map(k=>[k,state[k]])),
    account:state.account,start:Market.end-state.days*Market.day,end:Market.end,groups:state.groups});
  distributionRows=view.rows.filter(r=>(!state.group||r.groups.includes(state.group))&&(!state.focusEA||r.ea===state.focusEA)
    &&(state.result==='all'||(state.result==='wins'?r.cash>0:r.cash<0))
    &&(!state.issue||(state.issue==='shift'?r.kind==='shift':lagFor(r)==null))
    &&(state.window==null||r.window===state.window)
    &&[r.id,r.ea,r.symbol,r.magic,r.order,r.position].some(x=>String(x).toLowerCase().includes(state.query.toLowerCase().trim())));
  visible=state.route==='activity' && state.bucket!=null?
    distributionRows.filter(d=>Execution.bucket(lagFor(d))===state.bucket):distributionRows;
}
let returnView=null;
function locationOf(el) {
  if(!el || !root.contains(el)) return null;
  return {id:el.id,action:el.dataset.action,value:el.dataset.value,
    bars:root.querySelector('.bars')?.scrollTop,scroll:root.querySelector('.scroll')?.scrollLeft};
}
function restoreLocation(loc) {
  if(!loc) return;
  const bars=root.querySelector('.bars'),scroll=root.querySelector('.scroll');
  if(bars && loc.bars!=null) bars.scrollTop=loc.bars;
  if(scroll && loc.scroll!=null) scroll.scrollLeft=loc.scroll;
  let target=loc.id?document.getElementById(loc.id):[...root.querySelectorAll('[data-action]')].find(
    el=>el.dataset.action===loc.action && el.dataset.value===loc.value);
  if(target?.disabled && ['previous','next'].includes(loc.action)) target=root.querySelector('.pages button:enabled');
  (target || root.querySelector('h1'))?.focus({preventScroll:true});
}
function render(loc=locationOf(document.activeElement)) {
  document.documentElement.lang=pref.lang;
  document.documentElement.dataset.theme=pref.theme;
  refreshView();
  const nav=[['overview',t('Обзор','Overview')],['deal',t('Операции','Transactions')],
             ['advisor',t('Риск','Risk')],['activity',t('Исполнение','Execution')],['source',t('Источники','Sources')]];
  const title=nav.find(x=>x[0]===state.route)[1];
  const count=state.groups.length+filterKeys.filter(k=>state[k]!=null).length;
  const desc=[...state.groups.map(groupName),...filterKeys.filter(k=>state[k]!=null).map(k=>
    (k==='version'?'V':k==='magic'?'Magic ':'')+(k==='strategy'?groupName(state[k]):state[k])),
    state.group?groupName(state.group):'',state.focusEA,state.issue==='shift'?'45 → 980 '+t('мс','ms'):
    state.issue==='gap'?t('Нет регистрации','No registration'):null].filter(Boolean);
  root.innerHTML=`<aside class="nav"><div class="logo">${logo}TradeScope</div><small>${t('Рабочее место','Workspace')}</small>
    <nav>${nav.map(([key,label])=>`<button data-action="nav" data-value="${key}" aria-current="${key===state.route?'page':'false'}">${icon(key)}<span>${label}</span></button>`).join('')}</nav>
    <div class="foot"><b>DEMO</b><span>SYNTHETIC DATA</span></div></aside>
    <main><header><div class="compact">${logo}<div>TradeScope<small>DEMO / SYNTHETIC DATA</small></div></div><div class="topline">${icon('calendar')} ${dateLabel(view.filter.start)} — ${dateLabel(view.filter.end-1,false,true)} · UTC+3</div>
    <div class="tools"><select id="account" aria-label="${t('Счёт','Account')}">${['Lab A','Lab B'].map(k=>option(k,k+' · USD',state.account)).join('')}</select>
    <button class="tool" data-action="lang" aria-label="${t('English','Русский')}">${t('EN','RU')}</button>
    ${tool('theme',t('Сменить тему','Switch theme'),pref.theme==='dark'?'sun':'moon')}</div></header>
    <div class="workspace"><div class="title"><div><h1 tabindex="-1">${title}</h1>
    <small>${t('Фиксированный срез','Frozen snapshot')} · ${dateLabel(view.filter.end-1,true,true)} UTC+3</small></div>
    <div class="tools">${tabs('days',[1,7,30,120].map(k=>[k,k+t(' д',' D')]),state.days)}
    <button data-action="filter" class="filter">${icon('filter')} ${t('Фильтры','Filters')}${count?' · '+count:''}</button>
    ${state.route==='overview'&&view.rows.length?tool('export',t('Отчёт для друзей','Shareable report'),'download'):''}</div></div>
    ${state.route!=='overview' && returnView?`<div><button class="filter" data-action="return-view">${icon('back')} ${t('К сводке','Back to overview')}${returnView.state.days!==state.days?' · '+returnView.state.days+t(' д',' D'):''}</button></div>`:''}
    ${desc.length?`<div class="chips">${desc.map(s=>`<span>${esc(s)}</span>`).join('')}<button data-action="reset">${t('Сбросить','Reset')}</button></div>`:''}
    ${state.groupDeleted?`<div class="heading" role="status">${t('Группа удалена. Остальные фильтры сохранены.','Group deleted. Other filters retained.')}<button data-action="dismiss">${t('Закрыть','Dismiss')}</button></div>`:''}
    ${persisted?'':'<p role="alert">'+t('Группы доступны только до закрытия страницы.','Groups are available only until this page is closed.')+'</p>'}
    ${state.route==='overview'?snapshotBar():''}
    ${state.route==='advisor'?riskPage():view.rows.length ? section() : emptyState()}
    <footer>TradeScope · DEMO / SYNTHETIC DATA · ${t('Автономная версия','Offline edition')}
    <button class="filter" data-action="cases">${icon('info')}${t('22 сценария','22 scenarios')}</button></footer></div></main>`;
  bindCurve(view.rows,view.filter.start,view.filter.end,state.curve);
  const search=document.querySelector('#search');
  if(search) search.oninput=()=>{
    state.page=0; state.query=search.value; refreshView();
    document.querySelector('.query strong').textContent=t('Выбор','Selection')+' · '+amount(sumCash(visible),true)+' USD';
    document.querySelector('#results').innerHTML=table(visible,15);
    if(state.route==='source') document.querySelector('#source-counts').textContent=sourceCounts();
    if(state.route==='activity') document.querySelector('#execution-summary').innerHTML=executionSummary();
  };
  restoreLocation(loc);
}
function sourceCounts() {
  const ids=new Set(visible.map(d=>d.id));
  const counts={A:0,B:0};
  for(const o of data.observations) {
    if(o.account===state.account && ids.has(o.deal)) counts[o.source]++;
  }
  return t('В отборе','In selection')+' · A '+counts.A+' · B '+counts.B+' · '+t('операций','transactions')+' '+visible.length;
}
function section() {
  if(state.route==='overview') return overview(view)+table(visible,6);
  const gap=view.rows.filter(d=>lagFor(d)===null);
  const intro=state.route==='activity'?executionPanel():
    state.route==='source'?`<section class="card detail"><h2>${t('Наблюдения за операциями','Trade observations')}</h2>
    <p id="source-counts" aria-live="polite">${sourceCounts()}</p>
    <p>${t('Несколько источников подтверждают одну проводку.','Multiple sources can confirm one transaction.')}</p>
    ${gap.length||state.issue==='gap'?`<button class="link" data-action="gap-toggle" aria-pressed="${state.issue==='gap'}">${state.issue==='gap'?t('Все операции периода','All transactions in period'):t('Без регистрации за период','Missing registration in period')} · ${state.issue==='gap'?view.rows.length:gap.length} ${icon('arrow')}</button>`:''}</section>`:'';
  return `${intro}<div class="query"><label>${icon('search')}<input type="search" id="search" value="${esc(state.query)}" placeholder="${t('Советник, символ, Magic или ID','Advisor, symbol, Magic or ID')}" aria-label="${t('Поиск','Search')}"></label><strong>${t('Выбор','Selection')} · ${amount(sumCash(visible),true)} USD</strong></div><div id="results">${table(visible,15)}</div>`;
}
function showPanel(title,body,back=false) {
  panel.innerHTML=`<small>DEMO / SYNTHETIC DATA</small><div class="heading">${back?tool('back',t('Назад','Back'),'back'):''}<h2 id="dialog-title">${title}</h2>${tool('close',t('Закрыть','Close'),'close')}</div>${body}`;
  if(!panel.open) panel.showModal();
  panel.querySelector('button').focus();
}
function filters() {
  const labels=[t('Советник','Advisor'),t('Символ','Symbol'),t('Версия на выходе','Version at exit'),t('SET на выходе','SET at exit'),'Magic',t('Стратегия','Strategy'),t('Направление','Side')];
  const source=data.deals.filter(r=>r.account===state.account);
  const groups=[...new Set(source.flatMap(r=>r.groups))];
  showPanel(t('Фильтры','Filters'),`<form id="filters"><p>${t('Объединение групп без повторов','Group union without duplicates')}</p>
    <div class="checks">${groups.map(g=>`<label><input name="groups" type="checkbox" value="${g}" ${state.groups.includes(g)?'checked':''}>${esc(groupName(g))}</label>`).join('')}</div>
    <button type="button" class="link" data-action="edit-group">+ ${t('Своя группа','Custom group')}</button>
    ${custom.filter(g=>g.account===state.account).map(g=>`<button type="button" class="link" data-action="edit-group" data-value="${g.id}">${t('Изменить','Edit')} · ${esc(g.name)}</button>`).join('')}
    ${filterKeys.map((key,i)=>`<label>${labels[i]}<select name="${key}">${option('',t('Все','All'),state[key]??'')}
    ${[...new Set(source.map(r=>r[key]))].sort().map(v=>option(v,key==='strategy'?groupName(v):v,state[key])).join('')}</select></label>`).join('')}
    <div class="tools"><button type="button" data-action="reset">${t('Сбросить','Reset')}</button><button class="primary">${t('Применить','Apply')}</button></div></form>`);
  panel.querySelector('form').onsubmit=e=>{
    e.preventDefault();
    const f=new FormData(e.target);
    clearList(); returnView=null; state.riskSymbol=null; state.groups=f.getAll('groups');
    for(const k of filterKeys) state[k]=f.get(k)?(['magic','version'].includes(k)?Number(f.get(k)):f.get(k)):null;
    panel.close(); render(locationOf(origin));
  };
}
function assignmentNote(r) {
  if(!data.deals.some(d=>d.account===r.account && d.ea===r.ea && d.version===2)) return '';
  const row=Versions.timeline(data,r.account,r.ea,'initial').items.find(d=>d.id===r.id);
  return row.mixed?`<p class="warn">${t('Смешанная позиция · исходный срез','Mixed position · original cut')} · V${row.entry} ${row.before} → V${row.exit} ${row.after}</p>`:'';
}
function showDrill() {
  const a=drill.stack.at(-1), item=Trace.detail(data,view,a.id), r=item.deal;
  const pair=(title,value)=>`<div class="pair"><span>${title}</span><b>${esc(value)}</b></div>`;
  const link=(key,id,label)=>`<button class="link" data-action="${key}" data-value="${esc(id)}">${esc(label)} ${icon('arrow')}</button>`;
  let body=`<p>${r.account} · ${r.ea} · ${r.symbol} · ${r.side}</p>`;
  const title=({position:t('Позиция','Position')+' '+r.position,order:t('Ордер','Order')+' '+r.order,
    fill:t('Исполнение','Fill')+' '+r.id,source:t('Наблюдение','Observation')})[a.kind];
  if(a.kind==='position') {
    body+=pair(t('Вход','Entry'),dateLabel(r.opened,true))+pair(t('Закрытие','Exit'),dateLabel(r.time,true))+
      pair(t('Объём, лоты','Size, lots'),amount(r.volume))+pair(t('На выходе','At exit')+' · Magic · V · SET',r.magic+' · V'+r.version+' · '+r.config)+
      assignmentNote(r)+
      pair(t('До комиссии','Before commission'),amount(r.gross,true))+pair(t('Комиссия','Commission'),amount(r.commission,true))+
      pair(t('Итог, USD','Net, USD'),amount(r.cash,true))+(item.order?link('order',r.id,t('Ордер закрытия ','Exit order ')+r.order):'N/A')+
      link('replay-open',r.id,'Trade Replay')+riskPath(Risk.path(data,r));
  } else if(a.kind==='order') {
    body+=pair(t('Регистрация UTC','Registration UTC'),item.order.registered==null?'N/A':new Date(item.order.registered).toISOString())+
      pair(t('Пинг','Ping'),latency(item.order.ping))+
      item.fills.filter(d=>view.rows.includes(d)).map(f=>link('fill',f.id,f.id+' · '+latency(lagFor(f)))).join('');
  } else if(a.kind==='fill') {
    body+=pair('UTC',new Date(r.time).toISOString())+pair(t('Регистрация → сделка','Registration → fill'),latency(item.elapsed))+
      pair(t('До ответа','Response time'),latency(item.response))+
      `<p>${t('Нет метки ответа отправителю.','No sender response timestamp.')}</p>`+
      (item.elapsed==null?`<p>${t('Нет времени регистрации.','Registration time missing.')}</p>`:'')+
      item.observations.map(o=>link('source',o.key,t('Источник ','Source ')+o.source+' · '+o.session)).join('')+
      tradeCost(item,pair);
  } else {
    const o=item.observations.find(x=>x.key===a.source);
    body+=pair(t('Источник','Source'),o.source)+pair(t('Сеанс','Session'),o.session)+pair('ID',o.id)+
      pair(t('Получено UTC','Received UTC'),new Date(o.received).toISOString())+
      pair(t('Качество','Quality'),o.quality==='partial'?t('Частично','Partial'):t('Наблюдалось','Observed'))+
      pair(t('Срез','Snapshot'),view.revision.split('+')[0]);
  }
  showPanel(title,body,drill.stack.length>2);
}
function clearList() {
  Object.assign(state,{page:0,group:null,focusEA:null,issue:null,window:null,bucket:null,result:'all',query:''});
}
panel.onclose=()=>{pauseReplay();panel.classList.remove('wide');if(origin?.isConnected) origin.focus({preventScroll:true});};
document.addEventListener('click',e=>{
  let b=e.target.closest('[data-action]');
  if(!b && e.target.closest('tr[data-row]')) b=e.target.closest('tr').querySelector('.rowOpen');
  if(!b || b.disabled) return;
  const k=b.dataset.action, v=b.dataset.value;
  if(k==='retry') return boot();
  if(k==='close') return panel.close();
  if(k==='return-view' && returnView){
    const saved=returnView;
    returnView=null;
    if(saved.revision!==data.revision) {
      state.route='overview';
      clearList();
      return render();
    }
    state=saved.state;
    render(saved.location);
    window.scrollTo(0,saved.y);
    return;
  }
  if(k==='snapshot') {origin=b;return snapshotDetail();}
  if(k==='cases') {origin=b;return casePanel();}
  if(k.startsWith('case-')) return caseAction(k,v);
  if(k==='export') {origin=b;return exportPanel();}
  if(k==='export-profile') return exportPanel(v);
  if(k==='download') return downloadReport(v);
  if(k.startsWith('replay-')) return replayAction(k,v);
  if(k==='versions') {origin=b;return versionsPanel();}
  const versionKey=({vt:'tab',vw:'window',ve:'ea',vr:'revision',vf:'role',vv:'version'})[k];
  if(versionKey) {
    versions[versionKey]=['vw','vv'].includes(k)?Number(v):v;
    return versionsPanel();
  }
  if(k==='grid') {origin=b;gridState={mode:'base',index:3,tab:'basket'};return gridReplay();}
  if(k.startsWith('grid-')) {
    if(k==='grid-mode') gridState.mode=v;
    if(k==='grid-tab') gridState.tab=v;
    if(k==='grid-step') gridState.index=Number(v);
    if(k==='grid-next') gridState.index++;
    if(k==='grid-prev') gridState.index--;
    gridReplay();
    const active=panel.querySelector('[data-action="grid-step"][aria-pressed=true]');
    active.focus({preventScroll:true});return;
  }
  if(k==='risk-example') {
    origin=b;return showPanel('SELL · TEST-MAE-001',riskPath(Risk.example(),true));
  }
  if(k==='active-risk') {
    origin=b;const active=Risk.active(data,view.filter,Market.end-1)[0];
    return showPanel(active.ea+' · '+active.symbol,riskPath(active.risk));
  }
  if(k==='filter') {if(!panel.open) origin=b;return filters();}
  if(k==='edit-group') return groupEditor(v);
  if(k==='remove-group') {
    saveGroupList(custom.filter(g=>g.id!==v || g.account!==state.account));
    returnView=null;
    state.groups=state.groups.filter(id=>id!==v);
    if(state.group===v) state.group=null;
    state.page=0;
    state.groupDeleted=true;
    panel.close();return render();
  }
  if(k==='position') {
    origin=b;
    drill=Trace.navigate(data,view,{stack:[]},{kind:'list',group:state.group});
  }
  if(['position','order','fill','source','back'].includes(k)) {
    drill=Trace.navigate(data,view,drill,{kind:k,id:k==='source'?undefined:v,source:k==='source'?v:undefined});
    return showDrill();
  }
  if(k==='theme'||k==='lang') {
    pref[k]=k==='lang'?t('en','ru'):pref.theme==='dark'?'light':'dark';
    savePreference(k,pref[k]);
  } else if(k==='reset') {
    returnView=null;
    panel.close();
    state={...initial(),account:state.account,days:state.days,route:state.route};
  } else if(k==='dismiss') state.groupDeleted=false;
  else if(k==='gap-toggle') {state.issue=state.issue==='gap'?null:'gap';state.page=0;}
  else if(k==='reset-table') {state.result='all';state.query='';state.page=0;state.bucket=null;}
  else if(k==='sort') {
    state.dir=state.sort===v?-state.dir:-1; state.sort=v; state.page=0;
  } else if(k==='next'||k==='previous') state.page+=k==='next'?1:-1;
  else if(k==='result') {state.result=v; state.page=0;}
  else if(k==='bucket') {state.bucket=v==='all'||state.bucket===Number(v)?null:Number(v);state.page=0;}
  else if(k==='curve'||k==='breakdown'||k==='riskMetric') state[k]=v;
  else if(k==='dd') state.curve='drawdown';
  else if(k==='days') {
    if(state.days===Number(v)) return;
    state.days=Number(v);
    state.page=0;
  }
  else {
    if(k==='nav') returnView=null;
    else if(state.route==='overview'){
      returnView={revision:data.revision,state:structuredClone(state),y:window.scrollY,location:locationOf(b)};
    }
    clearList(); state.route='deal';
    if(k==='nav') state.route=v;
    if(k==='execution'||k==='shift') state.route='activity';
    if(k==='shift') state.issue='shift';
    if(k==='window') {state.route='activity';state.issue='shift';state.window=Number(v);}
    if(k==='quality') {state.route='source'; if(view.rows.some(r=>lagFor(r)==null)) state.issue='gap';}
    if(k==='group') state.group=v;
    if(k==='ea') state.focusEA=v;
    if(k==='winners') state.result='wins';
    window.scrollTo(0,0);
  }
  render(locationOf(b));
});
root.addEventListener('change',e=>{
  if(e.target.id==='risk-symbol') {state.riskSymbol=e.target.value;render();return;}
  if(e.target.id==='account') {
    returnView=null;
    state={...initial(),account:e.target.value,days:state.days,route:state.route}; render();
  }
});
boot();
