/* Shared by the synthetic lab and snapshot reports. Input in integer milliseconds. */
const Intervals=(()=>{
  function summary(values) {
    const sorted=values.filter(x=>x!=null).sort((a,b)=>a-b);
    const n=sorted.length;
    const q=p=>n?sorted[Math.ceil(p*n/100)-1]:null;
    return {n,total:values.length,p50:n?(sorted[(n-1)>>1]+sorted[n>>1])/2:null,
      p90:q(90),p95:q(95),p99:q(99),over500:sorted.filter(x=>x>=500).length,over1000:sorted.filter(x=>x>=1000).length};
  }
  function bucket(ms){
    if(ms==null) return 6;
    if(!Number.isSafeInteger(ms)||ms<0) throw Error('invalid_interval');
    return [50,100,250,500,1000,Infinity].findIndex(limit=>ms<limit);
  }
  function distribution(values){
    const counts=Array(7).fill(0);
    for(const ms of values) counts[bucket(ms)]++;
    return counts;
  }
  return {summary,bucket,distribution};
})();
if(typeof module!=='undefined')module.exports=Intervals;
