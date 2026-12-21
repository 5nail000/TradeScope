/* Fixed LAB-UTC. Recorded end instants are exclusive, including at a closing fill. */
const HistoryAssignments=(()=>{
  const floor=Date.UTC(2024,0,1),ceiling=Date.UTC(2024,0,3);
  const initial=Object.freeze({until:floor+86400000,from:floor+86400000,confirmed:true});
  function input(value){
    if(!/^2024-01-0[12]T\d\d:\d\d(:\d\d)?$/.test(value))return null;
    const ms=Date.parse(value+'Z');
    return Number.isSafeInteger(ms)&&new Date(ms).toISOString().slice(0,value.length)===value?ms:null;
  }
  function valid(item){
    return item&&typeof item.confirmed==='boolean'&&[item.until,item.from].every(n=>
      Number.isSafeInteger(n)&&n>floor&&n<ceiling&&n%1000===0);
  }
  function lookup(item,ms){
    if(!valid(item)||!Number.isSafeInteger(ms)||ms<floor||ms>=ceiling)return 'unknown';
    const v1=ms<item.until,v2=ms>=item.from;
    if(v1&&v2)return 'conflict';
    if(v1)return 'v1';
    if(!v2)return 'gap';
    return item.confirmed?'v2':'unknown';
  }
  function attribute(item,start,end){
    if(!valid(item)||!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||end<start)throw Error('Invalid interval');
    const cuts=[...new Set([start,item.until,item.from,end])].filter(n=>n>=start&&n<=end).sort((a,b)=>a-b);
    const periods=cuts.slice(0,-1).map((at,i)=>({at,end:cuts[i+1],status:lookup(item,at)}));
    const entry=lookup(item,start),exit=lookup(item,end);
    const states=new Set([entry,...periods.map(p=>p.status),exit]);
    const issue=['conflict','gap','unknown'].find(key=>states.has(key));
    return {entry,exit,periods,status:issue||(states.size>1?'mixed':entry)};
  }
  function matches(r,role,version){
    if(role==='all')return true;
    if(role==='unclear')return ['gap','conflict','unknown'].includes(r.status);
    if(role==='mixed')return r.status==='mixed';
    if(!['v1','v2'].includes(version))return false;
    return role==='whole'?r.status===version:['entry','exit'].includes(role)&&r[role]===version;
  }
  function parseLog(raw){
    if(raw===null)return [];
    const rows=JSON.parse(raw);
    if(!Array.isArray(rows)||!rows.every(row=>valid(row)&&row.actor==='local-demo'&&
        ['applied','correction'].includes(row.reason)&&typeof row.saved==='string'&&
        new Date(row.saved).toISOString()===row.saved))throw Error('Invalid deployment log');
    return rows;
  }
  return {initial,input,valid,attribute,matches,parseLog};
})();
if(typeof module!=='undefined')module.exports=HistoryAssignments;
