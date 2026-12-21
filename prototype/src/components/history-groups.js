/* Snapshot-specific browser preferences. No alias is written to the source file. */
function makeCatalog(source){
  const combinations=new Map();
  for(const row of source){
    if(row.ea!=='manual'&&!row.entry)combinations.set(HistoryTools.key(row),{ea:row.ea,sym:row.sym});
  }
  return new Map([...combinations].sort((a,b)=>a[1].ea.localeCompare(b[1].ea,'en',{numeric:true})||
    a[1].sym.localeCompare(b[1].sym)));
}
let directorySaved=true,versions=[];
function readDirectory(){
  try{
    const local=JSON.parse(localStorage.getItem(settingsKey)||'[]');
    const text=v=>typeof v==='string'&&v.trim().length&&v.length<=48;
    const validDate=v=>v===''||(/^\d{4}-\d\d-\d\d$/.test(v)&&iso(Date.parse(v))===v);
    if(!Array.isArray(local)||!local.every(d=>Array.isArray(d.groups)&&d.names&&
      Object.entries(d.names).every(([k,v])=>ids.includes(k)&&k!=='manual'&&text(v))&&
      new Set(d.groups.map(g=>g.id)).size===d.groups.length&&d.groups.every(g=>
        /^g\d+$/.test(g.id)&&text(g.name)&&Array.isArray(g.members)&&g.members.length&&
        g.members.every(m=>catalog.has(m))&&validDate(g.from)&&validDate(g.until)&&
        (!g.from||!g.until||g.from<g.until))))throw Error('Invalid settings');
    versions=local;
  }catch{directorySaved=false;}
  return versions.at(-1)||{names:{},groups:[]};
}
function saveDirectory(next){
  directory=next;versions.push(next);
  try{
    if(directorySaved)localStorage.setItem(settingsKey,JSON.stringify(versions));
  }catch{directorySaved=false;}
  state.selected=state.selected.filter(id=>next.groups.some(g=>g.id===id));
  state.offset=0;
  render();
}
function nameOf(id){
  const name=directory.names[id];
  return name?name+' · '+id:'Magic '+id;
}
function groupChips(selection,current){
  if(state.scope==='manual')return '';
  const count=selection.overlap,byOrder=state.page==='orders';
  const notice=directorySaved?'':`<small class="warn">${t('Настройки доступны только до закрытия страницы','Settings only available until this page is closed')}</small>`;
  if(!directory.groups.length)return notice;
  return `<section class="group-tags">${directory.groups.map(g=>{
    const active=state.selected.includes(g.id);
    return `<button data-k="group" data-v="${g.id}" aria-pressed="${active}">${active?'✓ ':''}${esc(g.name)}
      ${active&&!byOrder?money(selection.totals.get(g.id)):''}</button>`;
  }).join('')}
  ${state.selected.length?`<small>${t('По дате входа','By entry date')} · ${byOrder?t('Ордера','Orders'):(current?t('Открытые позиции','Open positions'):t('Проводки','Postings'))+' · USD'}</small>`:''}
  ${count?`<small class="warn">${t('В нескольких группах, учтено один раз','In multiple groups, counted once')} · ${num(count)}</small>`:''}
  ${notice}</section>`;
}
function panelHeader(title){
  return `<div class="heading"><h2>${title}</h2><button type="button" aria-label="${t('Закрыть','Close')}" data-k="close">${icon('close')}</button></div>`;
}
function directoryPanel(pick=state.ea){
  const available=ids.filter(id=>id!=='manual');
  panel.innerHTML=panelHeader(t('Имена и группы','Names & groups'))+`
    <p>${!directorySaved?t('Хранение недоступно. Правки действуют до закрытия страницы.','Storage unavailable. Edits last until you close this page.'):
      settingsKey.startsWith('tradescope.history.source.')?t('Настройки сохраняются в этом браузере для следующих выгрузок того же источника и формата.','Saved in this browser for future exports from this source and format.'):
      t('Настройки хранятся в этом браузере для этого снимка.','Saved in this browser for this snapshot.')}</p>
    <form id="aliases">
      <label>Magic<select name="magic">${available.map(id=>`<option value="${id}" ${pick===id?'selected':''}>${esc(owner(id))}</option>`).join('')}</select></label>
      <label>${t('Название для этого Magic на всех символах','Label for this magic ID across all symbols')}<input maxlength="48" name="name" autocomplete="off"></label>
      <div class="tools"><button class="primary">${t('Сохранить имя','Save label')}</button></div>
    </form>
    <div class="heading"><h2>${t('Группы','Groups')}</h2><button type="button" id="create-group" class="primary">+ ${t('Создать','Create')}</button></div>
    ${directory.groups.map(g=>`<button class="link" data-edit="${g.id}"><span>${esc(g.name)} · ${g.members.length}</span>${icon('arrow')}</button>`).join('')}
    <p>${t('Один советник может состоять в нескольких группах. Итог выбора исключает повторы.','One advisor can belong to multiple groups. The combined total excludes duplicates.')}</p>
    ${versions.length>1?`<form id="restore"><label>${t('Сохранённые редакции','Saved revisions')}
      <select name="revision">${versions.map((v,i)=>`<option value="${i}">#${i+1} · ${t('Групп','Groups')} ${v.groups.length} · ${t('Имён','Names')} ${Object.keys(v.names).length}</option>`).reverse().join('')}</select></label>
      <button>${t('Восстановить редакцию','Restore revision')}</button></form>`:''}`;
  const form=panel.querySelector('#aliases'),f=form.elements;
  f.magic.onchange=()=>{f.name.value=directory.names[f.magic.value]||'';};
  f.magic.onchange();
  form.onsubmit=e=>{
    e.preventDefault();
    const names={...directory.names},name=f.name.value.trim();
    if(name)names[f.magic.value]=name;else delete names[f.magic.value];
    saveDirectory({...directory,names});directoryPanel(f.magic.value);
  };
  panel.querySelector('#create-group').onclick=()=>groupEditor();
  panel.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>groupEditor(b.dataset.edit));
  const restore=panel.querySelector('#restore');
  if(restore)restore.onsubmit=e=>{
    e.preventDefault();
    saveDirectory(versions[Number(restore.elements.revision.value)]);
    directoryPanel();
  };
  if(!panel.open)panel.showModal();
  panel.scrollTop=0;
}
function groupEditor(id){
  const g=directory.groups.find(x=>x.id===id);
  panel.innerHTML=panelHeader(g?t('Изменить группу','Edit group'):t('Новая группа','New group'))+`
    <form id="edit-group">
    <label>${t('Название группы','Group name')}<input name="name" required maxlength="48" autocomplete="off" value="${esc(g?.name||'')}"></label>
    <p>${t('Даты входа по MT5, включительно. Оставьте даты пустыми для всей истории.','MT5 entry dates, inclusive. Leave both blank for all history.')}</p>
    <div class="dates"><input type="date" name="from" aria-label="${t('Начало','From')}" value="${g?.from||''}">–
      <input type="date" name="through" aria-label="${t('Конец','Through')}" value="${g?.until?iso(Date.parse(g.until)-day):''}"></div>
    <label>${t('Найти по названию, Magic или символу','Search by label, magic or symbol')}<input name="search" type="search" autocomplete="off"></label>
    <div class="tools"><button type="button" id="mark-visible">${t('Выбрать найденные','Select matches')}</button>
      <button type="button" id="unmark-visible">${t('Снять отметки','Clear matches')}</button></div>
    <div class="members">${[...catalog].map(([key,row])=>`<label>
      <input name="members" type="checkbox" value="${esc(key)}" ${g?.members.includes(key)?'checked':''}>
      <span>${esc(owner(row.ea))}</span><b>${esc(row.sym)}</b></label>`).join('')}</div>
    <p id="member-summary"></p><p role="alert" class="warn"></p>
    <div class="tools"><button type="button" id="cancel-group">${t('Назад','Back')}</button>
      ${g?`<button type="button" class="down" id="delete-group">${t('Удалить','Delete')}</button>`:''}
      <button class="primary">${t('Сохранить','Save')}</button></div></form>`;
  const form=panel.querySelector('form'),f=form.elements;
  const checks=[...form.querySelectorAll('[name=members]')];
  const others=directory.groups.filter(x=>x.id!==id);
  // Clock values can repeat. Reserve one ID for the whole edit, including previews.
  const used=new Set(versions.flatMap(version=>version.groups.map(group=>group.id)));
  let serial=Date.now();
  while(used.has('g'+serial))serial++;
  const draftId=id||'g'+serial;
  const draft=()=>({id:draftId,name:f.name.value.trim(),from:f.from.value,
    until:f.through.value?iso(Date.parse(f.through.value)+day):'',
    members:checks.filter(c=>c.checked).map(c=>c.value)});
  const preview=()=>{
    const next=draft(),lookup=HistoryTools.matcher([...others,next],[...others,next].map(x=>x.id),openedOn);
    let common=0,live=0;
    for(const [pid,entries] of byPosition){
      const hits=lookup(entries[0]);
      if(hits.includes(next)){
        if(hits.length>1)common++;
        if(opened.some(p=>p.pid===pid))live++;
      }
    }
    form.querySelector('#member-summary').textContent=t('Выбрано','Selected')+' '+next.members.length+
      ' · '+t('Общих позиций','Shared positions')+' '+common+' · '+t('Открыто','Open')+' '+live;
  };
  f.search.oninput=()=>{
    const term=f.search.value.trim().toLowerCase();
    for(const c of checks)c.parentElement.hidden=!c.parentElement.textContent.toLowerCase().includes(term);
  };
  function mark(enabled){
    for(const c of checks)if(!c.parentElement.hidden)c.checked=enabled;
    preview();
  }
  panel.querySelector('#mark-visible').onclick=()=>mark(true);
  panel.querySelector('#unmark-visible').onclick=()=>mark(false);
  form.onchange=preview;
  form.onsubmit=e=>{
    e.preventDefault();
    const next=draft();
    if(!next.name||!next.members.length||others.some(x=>x.name.toLowerCase()===next.name.toLowerCase())||
       (next.from&&next.until&&next.from>=next.until)){
      form.querySelector('[role=alert]').textContent=t('Проверьте даты, уникальное название и состав группы.','Check dates, unique group name and membership.');return;
    }
    saveDirectory({...directory,groups:[...others,next]});
    panel.close();
  };
  panel.querySelector('#cancel-group').onclick=()=>directoryPanel();
  if(g)panel.querySelector('#delete-group').onclick=()=>{
    if(!confirm(t('Удалить группу? Сделки сохранятся.','Delete this group? Deals will be kept.')))return;
    saveDirectory({...directory,groups:others});directoryPanel();
  };
  preview();panel.scrollTop=0;f.name.focus();
}
