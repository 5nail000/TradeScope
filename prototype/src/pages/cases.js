let lesson=1,alt=0;
function casePanel(){
  const titles=t(['Небольшой MAE','Высокая доля побед','Риск сетки','Ролловер','Пробой и цена','Обновление и риск',
    'Версии и SET','Смешанная позиция','Частичное исполнение','Расширение спреда','Возможная активация SL',
    'Потеря связи','Два наблюдателя','Пропуск тиков','Тестер','Массовый выход','Открытый риск',
    'Отмена и возврат','Конвертация','Переход часов','Повторная миграция','Сдвиг задержки'],
    ['Low MAE','High win rate','Grid exposure','Rollover','Breakout pricing','Update and risk',
    'Versions and SET','Mixed position','Partial fills','Wide spread','Potential stop trigger',
    'Disconnection','Two observers','Missing ticks','Backtest','Mass exit','Open risk',
    'Reversal and refund','Conversion','Clock change','Repeat migration','Latency shift']);
  const pair=(label,value)=>`<div class="pair"><span>${label}</span><b>${esc(value)}</b></div>`;
  const text=(ru,en)=>`<p>${t(ru,en)}</p>`;
  const modes=(ru,en)=>tabs('case-alt',t(ru,en).map((name,i)=>[i,name]),alt);
  const target=(key,label)=>`<button class="link" data-action="case-target" data-value="${key}">${label} ${icon('arrow')}</button>`;
  const link=target('advisor',t('Открыть риск','Inspect risk'));
  const all=data.deals.filter(r=>r.account==='Lab A');
  const current=[1,2,3,4,5,6,13,14,17,22].includes(lesson);
  let body='';
  if(lesson<=6){
    const ea=['Gold Scalper','Range Trader','Gold Grid','Night Pulse','Breakout Pro','Trend Line'][lesson-1];
    const rows=all.filter(r=>r.ea===ea);
    const group=(list,label)=>{
      const s=stats(list);
      const mae=list.map(d=>Risk.path(data,d).mae).filter(x=>x!=null);
      const fills=list.map(d=>Execution.metrics(d,byOrder.get(orderKey(d.account,d.order))));
      return `<section class="card"><h2>${label}</h2>
        ${pair(t('Выходов','Exits'),list.length)}
        ${pair(t('Выигрыши','Wins'),s.wins+' / '+list.length)}
        ${pair(t('Чистый итог, USD','Net, USD'),amount(s.total,true))}
        ${pair(t('В среднем за выход','Mean per exit'),amount(Math.round(s.total/list.length),true))}
        ${pair('Max MAE · '+t('пункты','points'),mae.length?pointsLabel(Math.max(...mae)):'N/A')}
        ${mae.length<list.length?pair(t('Полных путей','Complete paths'),mae.length+' / '+list.length):''}
        ${pair(t('Медиана интервала','Median duration'),latency(Execution.summary(fills.map(x=>x.elapsed)).p50))}
        ${pair(t('Медиана отклонения, пт','Median deviation, pt'),Execution.summary(fills.map(x=>x.adverse)).p50)}
        ${pair(t('Медиана спреда, пт','Median spread, pt'),Execution.summary(fills.map(x=>x.spread)).p50)}
      </section>`;
    };
    if(lesson===4) body='<div class="lanes">'+group(rows.filter(r=>r.kind==='normal'),t('Обычные часы','Regular'))+
      group(rows.filter(r=>r.kind==='rollover'),t('Ролловер','Rollover'))+'</div>';
    else if(lesson===5) {
      body=text('Breakout Pro · серии разделены по типу эксперимента. Отсчёт отклонения от котировки перед регистрацией.',
        'Breakout Pro · separate experiment types. Deviation from the quote before registration.')+
        '<div class="lanes">'+group(rows.filter(r=>r.kind==='normal'),t('Обычные выходы','Regular exits'))+
        group(rows.filter(r=>r.kind==='shift'),t('Тест задержки','Latency test'))+'</div>'+
        target('shift',t('Разобрать три окна','Inspect three windows'));
    } else if(lesson===6) {
      const timeline=Versions.timeline(data,'Lab A',ea,'initial');
      const subset=(role,v)=>{
        const ids=new Set(Versions.select(timeline,role,v).rows.map(r=>r.id));
        return rows.filter(r=>ids.has(r.id));
      };
      const mixed=subset('mixed',2);
      const role=alt?'exit':'whole';
      body=text('Trend Line · исходный срез. Различия не доказывают влияние версии.',
        'Trend Line · original cut. Differences do not establish a version effect.')+
        modes(['Вся жизнь','На выходе'],['Whole life','At exit'])+
        '<div class="lanes">'+group(subset(role,1),'Trend Line V1')+group(subset(role,2),'Trend Line V2')+'</div>'+
        pair(t('Смешанные позиции','Mixed positions'),mixed.length)+
        (alt?text('Уже входят в итог версии на выходе.','Already included in the exit version.'):
          text('Исключены из обеих серий.','Excluded from both series.'))+
        mixed.map(d=>target(d.id,d.position+' · '+d.id+' · '+amount(d.cash,true)+' USD')).join('');
    } else body=group(rows,ea);
    if(lesson===3) {
      let balance=0,peak=0,worst=0;
      for(const d of rows) {
        const r=Risk.path(data,d);
        for(const x of [...r.points.map(p=>p.net),d.cash]){
          peak=Math.max(peak,balance+x);worst=Math.max(worst,peak-balance-x);
        }
        balance+=d.cash;
      }
      body+=pair(t('Просадка по проводкам','Realized drawdown'),amount(stats(rows).dd)+' USD')+
        pair(t('С открытыми оценками одного EA','Including this advisor’s floating marks'),amount(worst)+' USD');
    }
    body+=target(ea,t('Открыть операции','View transactions')+' · '+ea);
  } else if(lesson===7 || lesson===8 || lesson===15) {
    body+=text('Здесь доступны исходный срез и пересмотр границы. Тестер использует отдельный набор MATCH-01.','Review original and revised boundaries. Tester uses MATCH-01 in isolation.')+
      target('version',titles[lesson-1]);
  } else if(lesson===9){
    const x=Cases.partial(['filled','cancel','gap'][alt]);
    body+=modes(['Полное','Отмена','Пробел'],['Complete','Cancel','Gap'])+
      x.rows.map(r=>pair(latency(r.ms),amount(r.size)+' × '+amount(r.price))).join('')+
      pair('VWAP',amount(x.vwap))+pair(t('До полного исполнения','To full fill'),latency(x.full))+
      pair(t('Отменено / неизвестно','Cancelled / unknown'),amount(x.cancelled)+' / '+amount(x.missing));
  } else if(lesson===10||lesson===11) {
    const x=Cases.stop(alt===0);
    body+=modes(['Широкий','Обычный'],['Wide','Regular'])+
      pair('Bid / Ask',amount(x.bid)+' / '+amount(x.ask))+pair(t('Спред, пункты','Spread, points'),x.spread)+
      pair('SELL · SL',amount(x.sl))+pair('Ask ≥ SL',x.eligible?t('Да','Yes'):t('Нет','No'))+
      text('При неизменном Bid рост Ask мог активировать стоп. Это учебное правило, нет подтверждения фактического исполнения.','At unchanged Bid, Ask may trigger the stop. This model does not confirm a fill.');
  } else if(lesson===12) {
    const x=Cases.disconnected(alt===1);
    body+=modes(['Разрыв','Контроль'],['Gap','Control'])+pair(t('Наблюдения','Observed'),x.observed+' / '+x.attempted)+
     pair(t('В истории','In history'),x.history)+pair(t('Первичных событий без отметки','Missing live timestamps'),x.unknown)+
     text('Архив возвращает проводки. Время вызова из него не восстановить.','History restores postings. Sender timestamps remain unknown.');
  } else if(lesson===13 || lesson===14){
    const d=all.find(r=>r.kind===(lesson===13?'shift':'gap'));
    const events=data.observations.filter(o=>o.account===d.account&&o.deal===d.id);
    body+=pair(d.id+' · '+d.ea,amount(d.cash,true)+' USD')+pair(t('Источники','Sources'),events.map(o=>o.source).join(' + '))+
      pair('MAE',Risk.path(data,d).mae??'N/A')+target('receipt',t('Открыть позицию','View position'));
  } else if(lesson===16) body+=target('grid',t('Разобрать B1 и B2','Inspect B1 and B2'));
  else if(lesson===17) body+=link;
  else if(lesson===18){
    const x=Cases.ledger(alt===1);
    body+=modes(['До отмены','С возвратом'],['Original','Refunded'])+pair(t('День 1','Day 1'),amount(x.days[0],true))+
      pair(t('День 2','Day 2'),amount(x.days[1],true))+pair('USD',amount(x.net,true))+
      text('До исправления прибыль +20 и комиссия −1. После отмены комиссия возмещена на следующий день.','Originally +20 profit and −1 fee. After reversal, the fee was refunded the next day.');
  } else if(lesson===19) body+=modes(['Курс 0,80','Нет курса'],['Rate 0.80','Unknown rate'])+
    pair(t('EUR за 1 USD','EUR per 1 USD'),alt?'N/A':t('0,80','0.80'))+
    pair('−50 EUR → USD',amount(Cases.exchange(alt?null:80))+' USD')+
    (alt?text('Курс отсутствует. Пересчёт недоступен.','Rate missing. Conversion unavailable.'):
      text('Делим сумму в EUR на 0,80.','Divide the EUR amount by 0.80.'));
  else if(lesson===20) body+=modes(['С зоной','Без зоны'],['With offset','No offset'])+
    pair('02:59:59.510',alt?'N/A':'UTC+03')+pair('02:00:00.510',alt?'N/A':'UTC+02')+
    pair(t('Интервал','Elapsed'),latency(Cases.autumn(!alt)));
  else if(lesson===21) {
    const x=Cases.transfer(alt?'lost':'ok');
    body+=modes(['Сохранено','Файлы утрачены'],['Retained','Files lost'])+
      pair(t('Локальные записи','Local records'),x.loaded)+pair(t('Ранее принято','Previously accepted'),x.known)+
      pair(t('К передаче','Queued'),x.waiting.join(', ')||'N/A')+pair(t('Пробел','Gap'),x.unresolved)+
      text('Учебные подтверждения. Сохранность файлов после переноса не гарантирована.','Simulated acknowledgements. File retention after migration is not guaranteed.');
  } else body+=target('shift',t('Сравнить три окна','Compare three windows'));
  panel.classList.add('wide');
  showPanel(t('Сценарии','Scenarios'),`<p>DEMO · ${current?'Lab A · 120 '+t('дней','days'):t('Отдельное упражнение','Separate exercise')}</p>
    <select id="case-number" aria-label="${t('Сценарий','Scenario')}">${titles.map((x,i)=>option(i+1,(i+1)+' · '+x,lesson)).join('')}</select>
    ${body}<div class="heading version-tools"><button data-action="case-prev" ${lesson===1?'disabled':''}>‹ ${t('Назад','Back')}</button>
    <small>${lesson} / ${titles.length}</small><button data-action="case-next" ${lesson===titles.length?'disabled':''}>${t('Далее','Next')} ›</button></div>`);
  panel.querySelector('#case-number').onchange=e=>{lesson=Number(e.target.value);alt=0;casePanel();};
}
function caseAction(key,v) {
  if(key==='case-prev'||key==='case-next') {lesson+=key==='case-next'?1:-1;alt=0;}
  if(key==='case-alt') alt=Number(v);
  if(key!=='case-target') return casePanel();
  if(v==='grid') {gridState={mode:'base',tab:'basket',index:5};return gridReplay();}
  if(v==='version') {versions={tab:lesson===15?'match':'version',ea:'Trend Line',revision:'initial',role:lesson===8?'mixed':'entry',version:1,window:0};return versionsPanel();}
  returnView=null;
  state={...initial(),account:'Lab A',days:120,route:'deal'};
  if(v==='receipt'||lesson===6 && /^D\d+$/.test(v)){
    if(v==='receipt') state.issue=lesson===13?'shift':'gap';
    else state.query=v;
    render();
    const id=v==='receipt'?visible[0].id:v;
    drill=Trace.navigate(data,view,{stack:[]},{kind:'list'});
    drill=Trace.navigate(data,view,drill,{kind:'position',id});
    return showDrill();
  }
  if(v==='advisor') state.route=v;
  else if(v==='shift') {state.route='activity';state.issue='shift';}
  else state.ea=v;
  panel.close();render();window.scrollTo(0,0);
}
