let playback=null,ticker=null;
function pauseReplay() {
  clearInterval(ticker);
  ticker=null;
}
function startReplay() {
  pauseReplay();
  const item=Trace.detail(data,view,drill.stack.at(-1).id),path=Risk.path(data,item.deal);
  playback={item,path,steps:Replay.sequence(item,path),index:0};
  const r=item.deal;
  const jump=(label,id)=>{
    const step=id?playback.steps.findIndex(s=>s.id===id):-1;
    return step<0?'':`<button class="filter" data-action="replay-jump" data-value="${step}">${label}</button>`;
  };
  showPanel('Trade Replay · '+r.position,`
    <p>${r.ea} · ${r.symbol} · ${r.side} · ${r.account}</p>
    <div id="frame" aria-live="polite"></div>
    <input id="scrub" type="range" min="0" max="${playback.steps.length-1}" step="1" value="0" aria-label="${t('Шаг воспроизведения','Replay step')}">
    <div class="heading"><button data-action="replay-prev">‹ ${t('Назад','Previous')}</button>
      <button class="primary" data-action="replay-play"></button>
      <button data-action="replay-next">${t('Далее','Next')} ›</button></div>
    <div class="chips">
      ${jump('MAE',path.low?.id)}${jump('MFE',path.high?.id)}
      ${jump(t('Опора','Reference'),path.points.find(x=>x.referenceFor===r.id)?.id)}
      ${jump(t('Пропуск','Gap'),path.points.find(x=>x.net==null)?.id)}
    </div>
    <p>${t('Один кадр на событие. Реальный интервал показан временем UTC.','One frame per event. UTC timestamps show actual elapsed time.')}</p>
    <button class="link" data-action="replay-return">${t('К позиции','Back to position')}</button>`);
  panel.querySelector('#scrub').oninput=e=>{pauseReplay();playback.index=Number(e.target.value);paintReplay();};
  paintReplay();
}
function paintReplay(){
  const {steps,index,path}=playback;
  const s=steps[index];
  const kind=({entry:t('Вход','Entry'),register:t('Регистрация выхода','Exit registered'),
    mark:(s.referenceFor===playback.item.deal.id?t('Опора исполнения','Execution reference'):t('Котировка','Quote'))+' · '+path.quote,gap:t('Пропуск котировки','Missing quote'),
    fill:t('Исполнение выхода','Exit fill'),receipt:t('Получено источником','Received by source')+' '+s.source})[s.kind];
  const pair=(title,value)=>`<div class="pair"><span>${title}</span><b>${esc(value)}</b></div>`;
  panel.querySelector('#frame').innerHTML=`<h2>${index+1} / ${steps.length} · ${kind}</h2>
    ${pair('UTC',new Date(s.time).toISOString())}
    ${pair('ID',s.id)}
    ${s.kind==='mark'?pair(path.quote+' · '+s.source,pointsLabel(s.price))+pair(t('Движение, пункты','Move, points'),pointsLabel(s.move)):''}
    ${pair(t('Переоценка, USD','Floating, USD'),amount(s.mark,true))}
    ${pair(t('Проведено, USD','Posted, USD'),amount(s.posted,true))}
    ${pair(t('Получено наблюдений','Observations received'),s.seen)}
    ${!s.complete?`<p class="warn">${t('Путь неполный. Денежная проводка проверяется отдельно.','Incomplete path. Posted cash is assessed independently.')}</p>`:''}
    ${s.kind==='receipt'?`<button class="link" data-action="replay-source">${t('Открыть источник','Inspect source')} · ${s.session} ${icon('arrow')}</button>`:''}`;
  panel.querySelector('#scrub').value=index;
  panel.querySelector('[data-action="replay-prev"]').disabled=index===0;
  panel.querySelector('[data-action="replay-next"]').disabled=index===steps.length-1;
  panel.querySelector('[data-action="replay-play"]').textContent=ticker?t('Пауза','Pause'):
    index===steps.length-1?t('Сначала','Restart'):t('Пуск','Play');
}
function replayAction(k,v) {
  if(k==='replay-open') return startReplay();
  const playing=!!ticker;
  pauseReplay();
  if(k==='replay-return') return showDrill();
  if(k==='replay-source'){
    const s=playback.steps[playback.index];
    for(const action of [{kind:'order'},{kind:'fill'},{kind:'source',source:s.key}]) {
      drill=Trace.navigate(data,view,drill,action);
    }
    return showDrill();
  }
  if(k==='replay-jump') playback.index=Number(v);
  if(k==='replay-prev') playback.index--;
  if(k==='replay-next') playback.index++;
  if(k==='replay-play'&&!playing){
    if(playback.index===playback.steps.length-1) playback.index=0;
    ticker=setInterval(()=>{
      if(!panel.open || !panel.querySelector('#frame')) return pauseReplay();
      playback.index++;
      if(playback.index===playback.steps.length-1) pauseReplay();
      paintReplay();
    },750);
  }
  paintReplay();
}
