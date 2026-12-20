/* A local workspace overlay. User labels never enter the source ledger. */
const customKey='tradescope.demo.groups.v1';
function readGroups() {
  try {
    const saved=JSON.parse(localStorage.getItem(customKey) || '[]');
    if (!Array.isArray(saved) || new Set(saved.map(g=>g.id)).size!==saved.length) return [];
    return saved.filter(g=>/^user[0-9]+$/.test(g.id) && ['Lab A','Lab B'].includes(g.account)
       && typeof g.name==='string' && g.name.length<=36 && g.name.trim() &&
       Array.isArray(g.members) && g.members.length && g.members.every(m=>Market.advisors.some(([a])=>a===m)));
  } catch {return [];}
}
let custom=readGroups(),persisted=true;
function applyGroups(raw,groups) {
  if(!groups.length) return raw;
  return {...raw,revision:raw.revision+'+'+JSON.stringify(groups.map(g=>[g.account,g.id,g.members])),
    deals:raw.deals.map(d=>({...d,groups:d.groups.concat(groups.filter(g=>g.account===d.account &&
      g.members.includes(d.ea)).map(g=>g.id))}))};
}
function saveGroupList(next) {
  custom=next;
  try {localStorage.setItem(customKey,JSON.stringify(next));persisted=true;} catch {persisted=false;}
  data=Trace.model(applyGroups(Market.generate(),custom));
}
function groupEditor(id) {
  const found=custom.find(g=>g.id===id&&g.account===state.account);
  const names=[...new Set(data.deals.filter(r=>r.account===state.account).map(r=>r.ea))].sort();
  showPanel(found?t('Изменить группу','Edit group'):t('Новая группа','New group'),
   `<form id="group-form"><p>${state.account} · ${t('Состав на дату отчёта. Советник может входить в несколько групп.','Membership at report cutoff. An advisor may belong to multiple groups.')}</p>
   <label>${t('Название','Name')}<input name="name" required maxlength="36" value="${esc(found?.name||'')}"></label>
   <div class="checks">${names.map(n=>`<label><input name="members" type="checkbox" value="${esc(n)}" ${found?.members.includes(n)?'checked':''}>${esc(n)}</label>`).join('')}</div>
   <p role="alert"></p><div class="tools"><button type="button" data-action="filter">${t('Отмена','Cancel')}</button>
   ${found?`<button type="button" data-action="remove-group" data-value="${found.id}">${t('Удалить','Delete')}</button>`:''}
   <button class="primary">${t('Сохранить','Save')}</button></div></form>`);
  panel.querySelector('form').onsubmit=e=>{
    e.preventDefault();
    const f=new FormData(e.target), name=String(f.get('name')).trim(), members=f.getAll('members');
    const others=custom.filter(g=>g.id!==id);
    const reserved=['Золото','Gold','Скальперы','Scalpers','Тренд','Trend','Сетки','Grids','Автор Orion','Orion team',
                     ...others.filter(g=>g.account===state.account).map(g=>g.name)];
    if(!name || !members.length || reserved.some(n=>n.toLowerCase()===name.toLowerCase())) {
      panel.querySelector('[role=alert]').textContent=t('Укажите уникальное название и хотя бы одного советника.','Choose a unique name and at least one advisor.');
      return;
    }
    const key=found?.id ?? 'user'+Date.now();
    saveGroupList([...others,{id:key,account:state.account,name,members}]);
    clearList();returnView=null;state.groupDeleted=false;state.riskSymbol=null;state.groups=[key];state.breakdown='groups';state.route='overview';
    panel.close();render();
  };
}
