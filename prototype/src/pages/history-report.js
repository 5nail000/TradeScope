/* Synthetic-only profiles. The preview and saved file use the same immutable output. */
function previewHistoryReport(input,broad=false){
  const key='tradescope.synthetic.day.issued.v1';
  const read=()=>{
    const entries=JSON.parse(localStorage.getItem(key)??'[]');
    if(!Array.isArray(entries)||!entries.every(x=>Array.isArray(x.positions)&&x.positions.length&&
      x.positions.every(id=>typeof id==='string'&&id.length)&&x.actor==='local-demo'&&
      x.result==='prepared'&&typeof x.time==='string'&&new Date(x.time).toISOString()===x.time))
      throw Error('Invalid local history');
    return entries;
  };
  panel.innerHTML=panelHeader(t('Отчёт HTML','HTML report'))+`<div>
    <button class="report-detail ${broad?'':'primary'}" aria-pressed="${!broad}">${t('Подробный с псевдонимами','Pseudonymized detail')}</button>
    <button class="report-broad ${broad?'primary':''}" aria-pressed="${broad}">${t('Обобщённая сводка','Aggregate summary')}</button></div>`;
  panel.querySelector('.report-detail').onclick=()=>previewHistoryReport(input);
  panel.querySelector('.report-broad').onclick=()=>previewHistoryReport(input,true);
  if(!panel.open)panel.showModal();
  panel.scrollTop=0;
  try{
    const positions=input.selection.items.map(p=>p.pid);
    const prior=new Set(read().flatMap(e=>e.positions));
    const preview=broad?HistoryReport.aggregate(input,en,prior):HistoryReport.render(input,en);
    const overlap=positions.filter(id=>prior.has(id)).length;
    const pairs=new Map();
    for(const row of input.selection.items)for(const d of row.postings){
      const signature=JSON.stringify([d.ts,d.cash]);
      pairs.set(signature,(pairs.get(signature)||0)+1);
    }
    const unique=[...pairs.values()].filter(count=>count===1).length;
    panel.insertAdjacentHTML('beforeend',`<p class="warn">${t('Точное время, суммы и разность итогов двух файлов могут раскрыть операцию. Скачанную копию нельзя отозвать.',
      'Exact times, amounts and differences between report totals can identify a transaction. Downloads cannot be revoked.')}</p>
      <p class="report-unique">${t('Уникальные пары времени и суммы','Unique time and amount pairs')} · ${unique}</p>
      <p class="report-history">${t('Общих позиций с известными локальными выгрузками','Positions shared with known local exports')} · ${overlap}</p>
      <small>${t('Проверены только известные выгрузки этого браузера. История может быть неполной. Анонимность не гарантируется.',
        'Only known local exports were checked. History may be incomplete. Anonymity is not guaranteed.')}</small>`);
    if(preview.blocked){
      const reason=preview.blocked==='small'
        ?t('Для сводки нужно хотя бы пять операций.','Summary requires at least five transactions.')
        :t('В выборке есть позиции из прошлых выгрузок. Сводка заблокирована.',
          'Summary blocked. Positions overlap with earlier exports.');
      panel.insertAdjacentHTML('beforeend',`<p role="alert">${reason}</p>`);
      return;
    }
    panel.insertAdjacentHTML('beforeend',`<p>${t('Содержимое файла','File contents')}</p>
      <div class="report-preview">${preview.body}</div>
      <button type="button" class="primary save-report">${t('Сохранить HTML','Save HTML')}</button>
      <p role="status"></p>`);
    const button=panel.querySelector('.save-report'),status=panel.querySelector('[role=status]');
    button.onclick=()=>{
      button.disabled=true;
      try{
        const entries=read();
        if(broad&&entries.some(e=>e.positions.some(id=>positions.includes(id)))){
          previewHistoryReport(input,true);
          return;
        }
        entries.push({positions,time:new Date().toISOString(),actor:'local-demo',result:'prepared',profile:broad?'broad':'detail'});
        const file=new Blob([preview.html],{type:'text/html;charset=utf-8'});
        localStorage.setItem(key,JSON.stringify(entries));
        const link=document.createElement('a');
        link.href=URL.createObjectURL(file);
        link.download=broad?'TradeScope-Summary.html':'TradeScope-Selection.html';
        link.click();
        setTimeout(()=>URL.revokeObjectURL(link.href),30000);
        status.textContent=t('Файл передан браузеру для сохранения.','File sent to browser for saving.');
      }catch{
        status.textContent=t('Не удалось подготовить файл или записать историю.','Could not prepare file or record local history.');
      }
    };
  }catch{
    panel.insertAdjacentHTML('beforeend',`<p role="alert">${t('Экспорт недоступен. Проверьте состав и локальную историю.',
      'Export unavailable. Check selection and local history.')}</p>`);
  }
}
