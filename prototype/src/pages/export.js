/* Local demo. No server, recipient or network. */
const historyKey='tradescope.demo.issued.587005';
function readIssued() {
  try {
    const list=JSON.parse(localStorage.getItem(historyKey)||'[]');
    return Array.isArray(list)&&list.every(k=>typeof k==='string')?list:null;
  } catch {return null;}
}
function shareSelection(profile,history) {
  return Report.project(view.rows,profile,history||[],d=>d.kind==='gap'||!Risk.path(data,d).complete);
}
function exportPanel(profile='broad'){
  const history=readIssued();
  const choice=shareSelection(profile,history);
  const isDetail=profile==='detail', d=choice.public;
  const blocked=choice.blocked||!history;
  const scope=[...state.groups.map(groupName),...filterKeys.filter(k=>state[k]!=null).map(k=>
    k==='version'?'V'+state[k]:k==='magic'?'Magic '+state[k]:k==='strategy'?groupName(state[k]):state[k])];
  showPanel(t('Отчёт для друзей','Shareable report'),`<p>DEMO / SYNTHETIC DATA</p>
   ${tabs('export-profile',[['broad',t('Сводка','Summary')],['detail',t('Подробный','Detailed')]],profile)}
   <p>${state.account} · ${dateLabel(view.filter.start)} – ${dateLabel(view.filter.end-1,false,true)} · UTC+3</p>
   <p>${scope.length?esc(scope.join(' · ')):t('Весь счёт','Full account')}</p>
   <small>${t('Все страницы по верхним фильтрам. Переключатель исхода в таблице не влияет на файл.','All pages matching the top filters. The table outcome switch does not affect the file.')}</small>
   <div class="pair"><span>${t('Операции','Transactions')}</span><b>${view.rows.length} · ${amount(view.cash,true)} USD</b></div>
   <div class="pair"><span>${t('Уникальные время, символ, объём','Unique time, asset, size')}</span><b>${choice.risks.unique}</b></div>
   <div class="pair"><span>${t('Уже выгружено в этом браузере','Previously exported here')}</span><b>${history?choice.risks.overlap:'N/A'}</b></div>
   <p>${t('Проверяются только известные локальные выдачи. Сопоставление файлов может раскрыть отдельную сделку.','Only locally recorded exports are checked. Comparing reports can identify a transaction.')}</p>
   <h2>${t('Получатель увидит','Recipient sees')}</h2>
   <p>${isDetail?t('Точный итог, период, время, псевдонимы EA, инструмент, сторону, объём, чистый результат и пробелы.','Exact net, period, time, advisor aliases, asset, side, size, net results and gaps.'):
    `${d.count}–${d.count+4} · [${amount(d.low)}, ${amount(d.low+50000)}) USD`}</p>
   ${blocked?`<p class="warn">${!history?t('Локальная история недоступна. Экспорт отключён.','Local history unavailable. Export disabled.'):t('Сводка недоступна при числе строк меньше пяти или пересечении.','Summary requires five rows and no overlap.')}</p>`:
     `<button data-action="download" data-value="${profile}" class="primary">${t('Сохранить HTML','Save HTML')}</button>`}
   <p role="status"></p>`);
}
function downloadReport(profile) {
  const prior=readIssued();
  const choice=shareSelection(profile,prior);
  if(choice.blocked || !prior) return exportPanel(profile);
  const html=Report.html(choice,pref.lang,view.filter.start,view.filter.end);
  try {
    localStorage.setItem(historyKey,JSON.stringify([...new Set([...(prior||[]),...choice.keys])]));
  } catch {
    panel.querySelector('[role=status]').textContent=t('Недоступна запись истории. Файл не создан.','Cannot record export. No file generated.');
    return;
  }
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));
  link.download='TradeScope-'+profile+'.html';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  panel.close();
}
