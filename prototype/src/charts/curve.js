/* Cumulative realized cash and drawdown at every posting, no price interpolation. */
function curvePoints(rows,start,end,mode) {
  let total=0, high=0, fees=0;
  const points=[{time:start,value:0},...rows.map(d=>{
    if(mode==='fees'){
      if(!Number.isSafeInteger(d.commission)) throw Error('missing_commission');
      fees+=d.commission;
      return {time:d.time,value:fees};
    }
    total+=d.cash; high=Math.max(total,high);
    return {time:d.time,value:mode==='cash'?total:total-high};
  })];
  points.push({time:end-1,value:points.at(-1).value});
  return points;
}
function curve(rows,start,end,mode,clockOffsetMs=10800000) {
  const points=curvePoints(rows,start,end,mode);
  const min=Math.min(...points.map(d=>d.value)),max=Math.max(...points.map(d=>d.value));
  const target=Math.max(100,(max-min)/4), scale=10**Math.floor(Math.log10(target));
  const step=[1,2,2.5,5,10].find(v=>v*scale>=target)*scale;
  const low=Math.floor(min/step)*step,top=Math.max(low+step,Math.ceil(max/step)*step);
  const y=v=>Math.round((top-v)/(top-low)*194+8);
  const x=v=>Number((600*(v-start)/(end-start)).toFixed(2));
  const path='M0 '+y(0)+points.slice(1).map(d=>`H${x(d.time)}V${y(d.value)}`).join('');
  const ticks=Array.from({length:Math.round((top-low)/step)+1},(_,i)=>low+i*step);
  const grid=ticks.map(value=>`<span style="top:${y(value)/2.1}%">${value/100}</span>`).join('');
  const axis=Array.from({length:5},(_,i)=>{
    const ms=start+Math.floor((end-start-1)*i/4);
    return `<span>${end-start===Market.day?new Date(ms+clockOffsetMs).toISOString().slice(11,16):dateLabel(ms)}</span>`;
  }).join('');
  const colour=mode==='fees'?'var(--warn)':mode==='cash'?'var(--positive)':'var(--negative)';
  return `<div class="plot"><div class="y-axis">${grid}</div>
    <div class="track" tabindex="0" role="slider" aria-label="${t('Точки графика','Chart points')}" aria-valuemin="0" aria-valuemax="${points.length-1}" aria-valuenow="0">
    <svg viewBox="0 0 600 210" preserveAspectRatio="none" aria-hidden="true">
      <defs><linearGradient id="wash" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${colour}" stop-opacity=".24"/><stop offset="1" stop-color="${colour}" stop-opacity=".015"/></linearGradient></defs>
      ${ticks.map(v=>`<path d="M0 ${y(v)}H600" stroke="var(--line)" stroke-dasharray="${v===0?'none':'3 4'}"/>`).join('')}
      <path d="${path}V${y(0)}H0Z" fill="url(#wash)"/>
      <path d="${path}" fill="none" stroke="${colour}" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>
    </svg>
    <div class="hair" hidden></div><output hidden></output></div><div class="x-axis">${axis}</div></div>`;
}
function bindCurve(rows,start,end,mode) {
  const track=document.querySelector('.track');
  if(!track) return;
  const points=curvePoints(rows,start,end,mode);
  let idx=0;
  const tip=track.querySelector('output'),hair=track.querySelector('.hair');
  const show=i=>{
    idx=Math.max(0,Math.min(points.length-1,i));
    const point=points[idx], percent=100*(point.time-start)/(end-start);
    tip.hidden=hair.hidden=false;
    hair.style.left=percent+'%';
    tip.style.left=`clamp(0px, ${percent}% - 75px, 100% - 150px)`;
    tip.textContent=dateLabel(point.time,true)+' · '+amount(point.value,true)+' USD';
    track.setAttribute('aria-valuenow',idx);
    track.setAttribute('aria-valuetext',tip.textContent);
  };
  track.onpointermove=e=>{
    const rect=track.getBoundingClientRect();
    const ms=start+(e.clientX-rect.left)/rect.width*(end-start);
    let i=points.findLastIndex(d=>d.time<=ms);
    show(i);
  };
  track.onfocus=()=>show(idx);
  track.onpointerleave=track.onblur=()=>{tip.hidden=hair.hidden=true;};
  track.onkeydown=e=>{
    if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) {
      e.preventDefault();
      show(({ArrowLeft:idx-1,ArrowRight:idx+1,Home:0,End:points.length-1})[e.key]);
    }
  };
}
if(typeof module!=='undefined') module.exports={curvePoints};
