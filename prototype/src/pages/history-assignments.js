/* Synthetic installation only. Edits are metadata, never terminal configuration. */
function assignmentEditor(spec){
  const A=HistoryAssignments,key='tradescope.synthetic.assignment.v1.'+spec.instance;
  let raw=null,log=[],bad=false,available=true,opened=false,role='all',version='v1',revision=null;
  try{raw=localStorage.getItem(key);}catch{available=false;}
  try{log=A.parseLog(raw);}catch{bad=true;}
  const latest=()=>log.at(-1)||A.initial;
  const selected=()=>revision===null?latest():revision===0?A.initial:log[revision-1];
  const time=ms=>new Date(ms).toISOString().slice(0,19);
  const show=ms=>time(ms).replace('T',' ');
  const label=code=>({v1:'V1 / SET A',v2:'V2 / SET B',gap:t('Без назначения','Unassigned'),
    unknown:t('Не подтверждено','Unconfirmed'),mixed:t('Смена периода','Mixed periods'),
    conflict:t('Конфликт','Conflict')})[code];
  function position(pid){
    const path=byPosition.get(pid),first=path[0],active=liveById.has(pid);
    if(!spec.positions.includes(pid)||first.ea!==spec.magic||!spec.symbols.includes(first.sym))return null;
    const end=active?stamp(H.cutoff):path.at(-1).time;
    return {...A.attribute(selected(),first.time,end),active,first};
  }
  function describe(r){
    const end=r.active?t('Срез','Cutoff'):t('Выход','Exit');
    return `<span>${t('Вход','Entry')} · ${label(r.entry)} → ${end} · ${label(r.exit)}</span>
      <b class="${A.matches(r,'unclear')?'warn':''}">${label(r.status)}</b>`;
  }
  function detailCard(pid){
    if(bad)return '';
    const r=position(pid);
    if(!r)return '';
    return `<section class="assignment-path">
      <h3>${t('Периоды сопровождения','Deployment periods')} · ${esc(spec.instance)} · #${revision??log.length}</h3>
      ${describe(r)}
      ${r.periods.map(p=>`<small>${show(p.at)} → ${show(p.end)} · ${label(p.status)}</small>`).join('')}
      <small>LAB-UTC · ${t('Правая граница периода исключена. Версия при выходе не доказывает, кто его инициировал.',
        'Period end is exclusive. The active version at exit does not establish who initiated it.')}</small>
    </section>`;
  }
  function overview(postings){
    const title=t('Версии и SET','Versions and SET');
    if(bad)return `<p class="warn">${title} · ${t('Невозможно прочитать журнал. Атрибуция приостановлена.','Unreadable log. Attribution suspended.')}</p>`;
    const item=selected(),active=revision??log.length;
    const group=new Map();
    for(const d of postings)group.set(d.pid,(group.get(d.pid)||0)+d.cash);
    const positions=[...group].map(([pid,cash])=>({pid,cash,r:position(pid)})).filter(x=>x.r);
    const filtered=positions.filter(({r})=>!(role==='exit'&&r.active)&&A.matches(r,role,version));
    const choices=[['all',t('Все позиции','All positions')],['entry',t('При входе','At entry')],['exit',t('При выходе','At exit')],
      ['whole',t('Весь период','Whole period')],['mixed',label('mixed')],['unclear',t('Нужна проверка','Needs review')]];
    const reason=key=>key==='applied'?t('Применение','Activation'):t('Уточнение','Correction');
    const warning=item.from<item.until?t('Назначения пересекаются','Overlapping assignments'):
      item.from>item.until?t('Есть период без назначения','Unassigned period'):!item.confirmed?label('unknown'):'';
    return `<details class="card assignment-editor" ${opened?'open':''}>
      <summary>${title} · ${esc(spec.product)} · Magic ${spec.magic} · ${t('Редакция','Revision')} #${active}</summary>
      <p>DEMO · ${esc(spec.account)} · ${esc(spec.instance)} · ${t('Наблюдатель','Observer')} A · LAB-UTC</p>
      <small>${t('Только учебная установка. Сделки, сводка и настройки терминала не меняются. Время применения указано по учебной шкале.',
        'Training installation only. Trades, overview and terminal settings are unchanged. Activation times use the training clock.')}</small>
      <div class="assignment-form">
        <label>${t('V1 / SET A до','V1 / SET A until')}<input id="assign-until" type="datetime-local" step="1" value="${time(item.until)}"></label>
        <label>${t('V2 / SET B с','V2 / SET B from')}<input id="assign-from" type="datetime-local" step="1" value="${time(item.from)}"></label>
        <label>${t('Основание','Reason')}<select id="assign-reason"><option value="correction">${reason('correction')}</option><option value="applied">${reason('applied')}</option></select></label>
        <label class="confirmed"><input type="checkbox" id="assign-confirmed" ${item.confirmed?'checked':''}>${t('V2 и SET B подтверждены','V2 and SET B confirmed')}</label>
      </div>
      <button class="primary" data-assign="save">${t('Добавить редакцию','Add revision')}</button>
      <small class="assign-message warn" role="status">${!available?t('Правки только до перезагрузки','Changes last until reload'):warning}</small>
      <div class="assignment-log"><b>${t('История правок','Revision history')}</b>
      ${[A.initial,...log].map((r,i)=>`<button data-revision="${i}" aria-pressed="${active===i}">
        #${i} · ${i?reason(r.reason)+' · local-demo · '+esc(r.saved):t('Исходная запись','Initial record')}
        <small>V1 → ${show(r.until)} · V2 ← ${show(r.from)} · ${r.confirmed?'SET B':label('unknown')}</small></button>`).join('')}</div>
      <small>${t('Выбор редакции восстанавливает её разметку. Сохранение добавляет запись. Журнал остаётся в этом браузере.',
        'Select a revision to review its assignments. Saving appends a record. The log stays in this browser.')}</small>
      <div class="assignment-filters">
        <select id="assign-role" aria-label="${t('Отбор по периоду','Period filter')}">${choices.map(([k,l])=>`<option value="${k}" ${role===k?'selected':''}>${l}</option>`).join('')}</select>
        <select id="assign-version" aria-label="${t('Версия','Version')}" ${['whole','entry','exit'].includes(role)?'':'disabled'}>
        ${['v1','v2'].map(k=>`<option value="${k}" ${version===k?'selected':''}>${label(k)}</option>`).join('')}</select>
      </div>
      <div class="assignment-total">${t('Позиции с проводками в выборе','Positions with selected bookings')} · ${filtered.length} / ${positions.length}
        · ${t('Проведено за период','Booked in period')} ${money(sum(filtered))} USD</div>
      ${filtered.map(({r,pid,cash})=>`<button data-k="position" data-v="${esc(pid)}" class="assignment-item">
        <span>${esc(r.first.sym)} · #${esc(pid)} · ${money(cash)}</span>${describe(r)}</button>`).join('')}
    </details>`;
  }
  function bind(){
    const el=root.querySelector('.assignment-editor');
    if(!el)return;
    const get=sel=>el.querySelector(sel);
    const note=text=>{get('.assign-message').textContent=text;};
    const refresh=sel=>{
      opened=true;
      render();
      root.querySelector('.assignment-editor '+sel)?.focus({preventScroll:true});
    };
    el.ontoggle=()=>{if(el.isConnected)opened=el.open;};
    get('#assign-role').onchange=e=>{role=e.target.value;refresh('#assign-role');};
    get('#assign-version').onchange=e=>{version=e.target.value;refresh('#assign-version');};
    for(const b of el.querySelectorAll('[data-revision]'))b.onclick=()=>{
      revision=Number(b.dataset.revision);
      refresh('[aria-pressed=true]');
    };
    get('[data-assign=save]').onclick=()=>{
      const record={from:A.input(get('#assign-from').value),until:A.input(get('#assign-until').value),
        confirmed:get('#assign-confirmed').checked,actor:'local-demo',reason:get('#assign-reason').value,saved:new Date().toISOString()};
      if(!A.valid(record))return note(t('Проверьте время внутри 1–2 января 2024 LAB-UTC.','Use a time within January 1–2, 2024 LAB-UTC.'));
      if(['until','from','confirmed'].every(k=>record[k]===latest()[k]))return note(t('Изменений нет','No changes'));
      const next=JSON.stringify([...log,record]);
      if(available){
        try{
          if(localStorage.getItem(key)!==raw)return note(t('Журнал изменён в другой вкладке. Перезагрузите страницу.','Log changed in another tab. Reload the page.'));
          localStorage.setItem(key,next);
          raw=next;
        }catch{return note(t('Запись не сохранена. Проверьте хранилище браузера.','Record not saved. Check browser storage.'));}
      }
      log.push(record);
      revision=null;
      refresh('[data-assign=save]');
    };
  }
  return {overview,detailCard,bind};
}
