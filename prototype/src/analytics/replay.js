/* One synthetic UTC axis. Observation arrival is not a new posting. */
const Replay=(()=>{
  function sequence(item,path) {
    const d=item.deal;
    const steps=[{kind:'entry',time:d.opened,id:d.position}];
    for(const [i,p] of path.points.entries()){
      steps.push({kind:p.net==null?'gap':'mark',time:p.time,id:p.id??'T'+(i+1),net:p.net,move:p.move,
        referenceFor:p.referenceFor,price:d.side==='BUY'?p.bid:p.ask,source:p.source});
    }
    if(item.order?.registered!=null && item.elapsed!=null){
      steps.push({kind:'register',time:item.order.registered,id:item.order.id});
    }
    steps.push({kind:'fill',time:d.time,id:d.id,net:d.cash});
    for(const x of item.observations) {
      if(x.deal!==d.id||x.account!==d.account||x.received<d.time) throw Error('mismatched_observation');
      steps.push({kind:'receipt',time:x.received,id:x.id,key:x.key,source:x.source,session:x.session});
    }
    let posted=null,mark=null,complete=true,seen=0;
    return steps.sort((a,b)=>a.time-b.time).map(s=>{
      if(!Number.isSafeInteger(s.time)||s.time<d.opened) throw Error('invalid_replay_time');
      if(s.kind==='gap') {complete=false;mark=null;}
      if(s.kind==='mark') mark=s.net;
      if(s.kind==='fill') {posted=s.net;mark=null;}
      if(s.kind==='receipt') seen++;
      return {...s,posted,mark,complete,seen};
    });
  }
  return {sequence};
})();
if(typeof module!=='undefined') module.exports=Replay;
