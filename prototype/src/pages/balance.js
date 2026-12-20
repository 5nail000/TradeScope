function snapshotBar(){
  const s=Snapshot.build(data,view,Risk,Market.day,Market.end);
  const number=(label,value,sign=false)=>`<span>${label} <b class="${sign?tone(value):''}">${amount(value,sign)}</b></span>`;
  return `<button class="snapshot card" data-action="snapshot"><small>${state.account} · USD</small>
    ${number('Balance',s.balance)} ${number('Equity',s.equity)} ${number(t('Открыто','Open')+' ('+s.positions+')',s.floating,true)}
    ${number('Δ Equity',s.change,true)} ${icon('arrow')}</button>`;
}
function snapshotDetail(){
  const s=Snapshot.build(data,view,Risk,Market.day,Market.end);
  const vals=s.points.flatMap(r=>[r.balance,r.equity]).filter(x=>x!=null);
  const hi=Math.max(...vals),lo=Math.min(...vals);
  const line=(key,color)=>s.points.map((r,i)=>{
    if(r[key]==null) return '';
    const x=8+i*584/(s.points.length-1);
    const y=180-(r[key]-lo)/Math.max(1,hi-lo)*165;
    const prev=s.points[i-1];
    const y0=prev?180-(prev[key]-lo)/Math.max(1,hi-lo)*165:y;
    const label=dateLabel(r.time)+' · '+key+' '+amount(r[key]);
    return `${prev && prev[key]!=null?`<path d="M${x-584/(s.points.length-1)},${y0} L${x},${y}" stroke="${color}" fill="none" stroke-width="2" ${key==='equity'?'stroke-dasharray="4 4"':''}/>`:''}
      <circle cx="${x}" cy="${y}" r="${i===s.points.length-1?5:2}" fill="${color}"><title>${label}</title></circle>`;
  }).join('');
  panel.classList.add('wide');
  showPanel('Balance / Equity · '+state.account,`<p>${dateLabel(view.filter.start)} — ${dateLabel(view.filter.end-1,false,true)} · UTC+3 · USD</p>
  <div class="chips"><span>Balance · ──</span><span class="positive">Equity · ┄┄</span></div>
  <svg viewBox="0 0 600 196" role="img" aria-label="Balance / Equity" width="100%">${line('balance','var(--accent)')}${line('equity','var(--positive)')}</svg>
  <p>${t('Точки на начало периода и конец суток. Между точками внутридневной риск не измеряется.','Period start and day-end marks. They do not measure intraday risk.')}</p>
  <div class="pair"><span>${t('Весь счёт · без вводов и выводов','Account · no deposits or withdrawals')}</span><b>${amount(s.start)} + (${amount(view.accountCash,true)}) + (${amount(s.floating,true)}) = ${amount(s.equity)}</b></div>
  <div class="pair"><span>${t('Вклад выбора · закрыто + открыто','Selection · closed + open')}</span><b>${amount(view.cash,true)} + (${amount(s.selected,true)}) = ${amount(s.selectedChange,true)}</b></div>
  <div class="scroll version-rows"><table><thead><tr><th>${t('Дата','Date')}</th><th>Balance</th><th>Equity</th></tr></thead><tbody>
  ${[...s.points].reverse().map((r,i)=>`<tr><td>${dateLabel(r.time,true)}</td><td>${amount(r.balance)}</td><td>${amount(r.equity)}</td></tr>`).join('')}</tbody></table></div>`);
}
