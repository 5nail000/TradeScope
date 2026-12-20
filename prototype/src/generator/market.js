/* Deterministic closed operations. The two Lab accounts are independent of observer roles. */
const Market = (() => {
  const end = Date.parse('2026-12-19T00:00:00+03:00');
  const day = 86400000;
  const seed = 587005;
  const advisors = [
    ['Breakout Pro','EURUSD','trend',620],['Gold Scalper','XAUUSD','scalp',485],
    ['Night Pulse','GBPUSD','scalp',206],['Gold Grid','XAUUSD','grid',169],
    ['Orbit Grid','EURJPY','grid',85],['Euro Swift','EURUSD','scalp',182],
    ['Trend Line','USDJPY','trend',118],['Momentum','AUDUSD','trend',153],
    ['Range Trader','EURJPY','grid',100],['Session Pro','GBPUSD','trend',132],
    ['Mean Return','USDJPY','scalp',92],['Index Flow','US100','trend',143]
  ];
  function generate() {
    let n=seed, serial=0;
    const random=()=>((n=(Math.imul(n,1664525)+1013904223)>>>0)/4294967296);
    const deals=[],orders=[],observations=[];
    function add(account,i,d,minute,cash,lag,kind='normal',window=null) {
      const [ea,symbol,strategy] = advisors[i];
      const id='D'+String(++serial).padStart(4,'0');
      const time=end-(120-d)*day+minute*60000;
      const isShift=kind==='shift';
      const side=isShift || random()>.5?'BUY':'SELL';
      const version=(i===1 || i===6) && d>=75 ? 2:1;
      const groups=[strategy];
      if(symbol==='XAUUSD') groups.push('gold');
      if([0,1,7].includes(i)) groups.push('author');
      const order='O'+serial;
      const commission=-Math.round(75+random()*85);
      const volume=isShift?10:[5,10,20,30][serial%4];
      deals.push({id,account,position:'P'+serial,order,ea,symbol,side,groups,strategy,magic:101+i,
        version,config:'S'+(i+1)+'-'+version,time,cash,commission,gross:cash-commission,volume,
        kind,window,opened:time-(isShift?120:2+Math.floor(random()*75))*60000});
      orders.push({account,id:order,registered:lag==null?null:time-lag,response:null,ping:32});
      for (const source of kind==='gap'?['B']:['A','B']) {
        observations.push({account,source,session:source+'-'+(d<75?1:2),id:'ev'+serial,deal:id,
          received:time+(source==='A'?7:39),quality:kind==='gap'?'partial':'observed'});
      }
    }
    for (const account of ['Lab A','Lab B']) {
      for(let d=0;d<120;d++){
        const weekday=new Date(end-(120-d)*day+10800000).getUTCDay();
        if(!weekday || weekday===6) continue;
        const market=(random()-.5)*2450;
        for(let i=0;i<advisors.length;i++){
          if (random()<.16 || (account==='Lab B' && i%4===0)) continue;
          let net=Math.round((random()-.49)*6800+market+advisors[i][3]);
          if (i===1) net=Math.round(random()*2400-530);
          if (i===8) net=d%13===0?-12300:1410;
          if (i===3 || i===4) net=Math.round(random()*1800-490);
          if (i===6 && d>=75) net+=1200;
          const rollover=i===2 && d%3===0;
          const gap=d===119 && i===5;
          add(account,i,d,rollover?1438:410+i*62+Math.floor(random()*37),net,
            gap?null:rollover?443:24+Math.floor(random()*60),gap?'gap':rollover?'rollover':'normal');
        }
      }
    }
    // A comparable set for TEST-LAT-002, independent from the daily mixed median.
    for(let i=0;i<60;i++) add('Lab A',0,119,1080+i,Math.floor(random()*1550)-710,
      i<20?45:980,'shift',Math.floor(i/20));
    add('Lab A',5,119,1150,1440,null,'gap');
    deals.sort((a,b)=>a.time-b.time || a.id.localeCompare(b.id));
    return {revision:'demo.587005.1',deals,orders,observations};
  }
  return {generate,end,day,seed,advisors};
})();
if (typeof module!=='undefined') module.exports=Market;
