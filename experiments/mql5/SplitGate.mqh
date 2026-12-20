// WARM-13. One verdict per callback. The leader lock outlives both gate sections.
// A second chart simulates a generation transition only in scenario 3.
#ifdef WARM_PREFETCH
#include "PrefetchProbe.mqh"
#endif
bool RotateProbe() {
#ifdef WARM_PREFETCH
   if(changes<2) return ReplaceProbe();
#endif
   if(active) return RotateHeld();
   if( Mark("probe")!="1_0_0") return true;
   if(!Admit(1,0,0) || Busy(0) || Busy(1) || Mark("queue")!=Queue(1,0,-1)) return false;
   int fd=FileOpen(Payload(1,0,0),FILE_READ|FILE_BIN);
   if(fd==INVALID_HANDLE) return false;
   FileClose(fd);
   if(!WriteMark("accessible","1_0_0")) return false;
   active=true;
   return true;
}
bool RotateHeld() {
   if(Mark("rotate")!="1_0_0" || Mark("rotated")!="") return true;
   if(!Admit(1,0,0) || Busy(0) || Busy(1) || Mark("queue")!=Queue(1,0,-1)) return false;
   int fd=FileOpen(Payload(1,0,0),FILE_READ|FILE_BIN);
   if(fd!=INVALID_HANDLE) { FileClose(fd); return false; }
   return WriteMark("gap","1:2") && WriteMark("queue",Queue(2,-1,-1)) &&
          WriteMark("epoch","2") && WriteMark("rotated","1_0_0:denied:2");
}
bool WaitMark(string key,string value) {
   ulong limit=GetTickCount64()+4000;
   while(!IsStopped() && GetTickCount64()<limit) {
      if(Mark(key)==value) return true;
      Sleep(10);
   }
   return false;
}
bool CurrentRound() {
   return Safe() && TerminalInfoInteger(TERMINAL_CONNECTED) && !IsStopped() && Guarded() &&
          leader!=INVALID_HANDLE && !FileIsExist(dir+"blocked.txt") &&
          Mark("epoch")==(string)roundId && Mark("queue")==Queue(roundId,slots[0],slots[1]) &&
          (roundId==1?!FileIsExist(dir+"gap.txt"):Mark("gap")=="1:2");
}
#ifdef WARM_REPAIR
#include "RepairProbe.mqh"
#endif
bool CheckSplit(int &guard,int s,int r,ulong started) {
   int gen=roundId;
   string key=Tag(gen,s,r),prefix=Binding(gen,s,r);
   bool rotate=(Scenario==3 && gen==1),split=(Scenario!=4);
#ifdef WARM_PREFETCH
   bool challenge=rotate && changes<2;
   if(challenge) rotate=false;
#endif
   ulong released=GetMicrosecondCount();
#ifdef WARM_COST
   section="";
#endif
   if(split) { FileClose(guard); guard=INVALID_HANDLE; }
   bool ok=true;
#ifdef WARM_PREFETCH
   CostBegin("outside",released);
   string firstCount=Mark("candidate_"+key);
   string firstProof=Mark("offer_"+key);
   section="";
   if(firstCount!=(string)expected[r] || firstProof=="") return false;
#endif
   if(rotate) ok=WriteMark("probe",key) && WaitMark("accessible",key);
   int fd=FileOpen(Payload(gen,s,r),FILE_READ|FILE_BIN);
#ifdef WARM_PREFETCH
   if(challenge) {
      string n=(string)(changes+1);
      ok=fd!=INVALID_HANDLE && WriteMark("challenge_"+n,key) && WaitMark("replaced_"+n,key+":denied:3");
   }
#endif
   if(rotate) ok=ok && fd!=INVALID_HANDLE && WriteMark("rotate",key) && WaitMark("rotated",key+":denied:2");
   string actual=fd==INVALID_HANDLE?"":FileHash(fd);
   ulong hashed=GetMicrosecondCount();
   if(split && ok) {
      ulong limit=GetTickCount64()+4000;
      do {
         guard=Lock("gate");
         if(guard!=INVALID_HANDLE) break;
         Sleep(2);
      } while(!IsStopped() && GetTickCount64()<limit);
   }
   ulong resumed=GetMicrosecondCount();
#ifdef WARM_COST
   CostBegin("after",resumed);
#endif
   if(!ok || guard==INVALID_HANDLE) { if(fd!=INVALID_HANDLE) FileClose(fd); return false; }
#ifdef WARM_PREFETCH
   string currentProof=Mark("offer_"+key);
   int reason=ContentReason(currentProof,prefix,actual,r);
   bool valid=CurrentRound() && !Busy(s) && Admit(gen,s,r);
   string currentCount=Mark("candidate_"+key);
   if(currentCount!=firstCount || currentProof!=firstProof) {
      if(fd!=INVALID_HANDLE) FileClose(fd);
      if(!valid || !challenge) return false;
      return RefuseReplacement(guard,key,firstCount,firstProof,currentCount,currentProof,actual);
   }
   if(challenge) { if(fd!=INVALID_HANDLE) FileClose(fd); return false; }
#else
   int reason=ContentReason(Mark("offer_"+key),prefix,actual,r);
   // No decision for a changed assignment, including one with the same byte digest.
   bool valid=CurrentRound() && !Busy(s) && Admit(gen,s,r) &&
              Mark("candidate_"+key)==(string)expected[r];
#endif
   if(!valid) {
      if(fd!=INVALID_HANDLE) FileClose(fd);
      if(!rotate || reason!=0 || !Safe() || !TerminalInfoInteger(TERMINAL_CONNECTED) ||
         IsStopped() || !Guarded() || FileIsExist(dir+"blocked.txt") ||
         Mark("epoch")!="2" || Mark("queue")!=Queue(2,-1,-1) || Mark("gap")!="1:2" ||
         Busy(0) || Busy(1) || Mark("rotated")!=key+":denied:2") return false;
      // Only a diagnostic trace for the old result. No publication or queue repair.
      Log("discard",gen,s,r,5);
      slots[s]=-1; roundId=2;
      if(!CurrentRound()) return false;
      Log("round",roundId);
   } else {
      if(rotate) { if(fd!=INVALID_HANDLE) FileClose(fd); return false; }
      bool saved=WriteMark((reason==0?"verified_":"rejected_")+key,(string)reason+":"+prefix+actual);
      if(fd!=INVALID_HANDLE) FileClose(fd);
      if(!saved) return false;
#ifdef WARM_JOURNAL
      if(!JournalVerdict(gen,s,r,reason,actual)) return false;
#endif
      Log("verify",gen,s,r,(long)(GetMicrosecondCount()-resumed));
      checkedRole[r]=true; decided++;
      if(reason==0) { ready[r]=true; accepted++; Log("accept",gen,s,r,expected[r]); }
      else Log("reject",gen,s,r,reason);
      slots[s]=-1;
      if(!WriteMark("queue",Queue(gen,slots[0],slots[1]))) return false;
   }
   ulong finished=GetMicrosecondCount();
   FileClose(guard); guard=INVALID_HANDLE;
#ifdef WARM_COST
   section="";
   if(!CostSave(key)) return false;
#endif
   Log("before",gen,s,r,(long)(released-started));
   Log("payload",gen,s,r,(long)(hashed-released));
   Log("wait",gen,s,r,(long)(resumed-hashed));
   Log("after",gen,s,r,(long)(finished-resumed));
   return true;
}
bool SplitStep(int &guard,ulong started) {
#ifdef WARM_REPAIR
   dispatchTurn++;
#endif
   if(!armed) {
#ifdef WARM_JOURNAL
      if(Role==11) return RecoverBook();
      if(!RecordGrant("open",1)) return false;
#endif
      if(!Guarded() || Busy(0) || Busy(1) || FileIsExist(dir+"queue.txt") || !BeginRound()) return false;
      armed=true;
   }
   if(!CurrentRound()) return false;
   if(decided==10) {
#ifdef WARM_TAIL
      if(accepted!=10 || !FinishBook()) return false;
#endif
      Log("summary",roundId,-1,-1,accepted);
      if(accepted<10 && roundId==1) { roundId++; return BeginRound(); }
      if(!WriteMark("finish",accepted==10?"verified":"incomplete")) return false;
      Log(accepted==10?"complete":"incomplete",roundId,-1,-1,accepted);
      ExpertRemove();
      return true;
   }
#ifdef WARM_REPAIR
   int recovery=RestoreHints();
   if(recovery!=0) return recovery>0;
   int delayed=DelayedOriginal();
   if(delayed!=0) return delayed>0;
#endif
   bool changed=false;
#ifdef WARM_ENTRY
   int issuedNow=0;
#endif
   for(int s=0;s<2;s++) {
      if(slots[s]>=0 || (Scenario==3 && roundId==1 && s==1)) continue;
      int next=PickRole();
      if(next<0) continue;
      if(Busy(s)) return false;
#ifdef WARM_JOURNAL
      if(!RecordGrant("grant",roundId,s,next)) return false;
#endif
      slots[s]=next; changed=true;
#ifdef WARM_ENTRY
      issuedNow|=1<<s;
#endif
      Log("grant",roundId,s,next,priority[next]);
   }
#ifdef WARM_ENTRY
   if(changed) {
      if(!WriteMark("queue",Queue(roundId,slots[0],slots[1]))) return false;
      for(int s=0;s<2;s++)
#ifdef WARM_REPAIR
         if((issuedNow & (1<<s))!=0 && !LoseHint(s,slots[s])) return false;
#else
         if((issuedNow & (1<<s))!=0 && !WriteMark("notice_"+Tag(roundId,s,slots[s]),"1")) return false;
#endif
      // An unassigned reader opens the DB, then deliberately waits across the rotation.
      return roundId!=1 || WriteMark("notice_1_0_8","probe");
   }
   if(roundId==1 && Mark("pending_8")!="1_0_8") return true;
#else
   if(changed) return WriteMark("queue",Queue(roundId,slots[0],slots[1]));
#endif
#ifdef WARM_JOURNAL
   if(roundId==1 && (Busy(0) || Busy(1) || !CandidatePresent("1_0_0") || !CandidatePresent("1_1_3")))
      return true;
#endif
   for(int s=0;s<2;s++) {
      int r=slots[s];
#ifdef WARM_PREFETCH
      if(r<0 || Busy(s) || !CandidatePresent(Tag(roundId,s,r))) continue;
#else
      if(r<0 || Busy(s) || Mark("candidate_"+Tag(roundId,s,r))!=(string)expected[r]) continue;
#endif
      if(!Admit(roundId,s,r)) return false;
      return CheckSplit(guard,s,r,started);
   }
   return true;
}
void SplitSchedule(int guard) {
   ulong started=GetMicrosecondCount();
#ifdef WARM_COST
   CostBegin("before",started);
#endif
   bool ok=SplitStep(guard,started);
#ifdef WARM_COST
   section="";
#endif
   if(guard!=INVALID_HANDLE) FileClose(guard);
   if(!ok) { Log("invalid",0); ExpertRemove(); }
}
