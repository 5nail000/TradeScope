function readPreference(key,choices) {
  try {
    const saved = localStorage.getItem('tradescope.demo.'+key);
    if (choices.includes(saved)) return saved;
  } catch {}
  return choices[0];
}
function savePreference(key,value) {
  try { localStorage.setItem('tradescope.demo.'+key,value); } catch {}
}
const pref = {lang:readPreference('lang',['ru','en']),theme:readPreference('theme',['dark','light'])};
const t = (ru,en)=>pref.lang==='ru'?ru:en;
const calendars = {};
function dateLabel(ms,time=false,year=false) {
  const key = [pref.lang,time,year].join('.');
  calendars[key] ??= new Intl.DateTimeFormat(t('ru-RU','en-GB'),{
    day:'numeric',month:'short',year:year?'numeric':undefined,
    hour:time?'2-digit':undefined,minute:time?'2-digit':undefined,timeZone:'UTC'
  });
  return calendars[key].format(new Date(ms+10800000));
}
const amount = (n,sign=false)=>n==null?'N/A':(sign&&n>0?'+':'')+(n<0?'−':'')+
  (Math.abs(n)/100).toLocaleString(t('ru-RU','en-US'),{minimumFractionDigits:2,maximumFractionDigits:2});
const tone = n=>n>0?'up':n<0?'down':'';
const esc = v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const latency = ms=>ms==null?'N/A':ms+' '+t('мс','ms');
function groupName(g) {
  if (g.startsWith('user')) return custom.find(item=>item.id===g)?.name ?? g;
  return ({gold:t('Золото','Gold'),scalp:t('Скальперы','Scalpers'),trend:t('Тренд','Trend'),
    grid:t('Сетки','Grids'),author:t('Автор Orion','Orion team')})[g] ?? g;
}
