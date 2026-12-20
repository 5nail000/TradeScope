// WARM-15. Two controlled, individually sealed replacements by reader 3.
// Each instance owns its counter. A saved rejection must precede the next challenge.
int changes=0;

string PreviewProof() { return Binding(1,0,0)+referenceHash[0]; }

bool ReplaceProbe() {
   if(changes>=2) return true;
   string n=(string)(changes+1);
   if(Mark("challenge_"+n)!="1_0_0") return true;
   if(!Admit(1,0,0) || Busy(0) || Busy(1) || Mark("queue")!=Queue(1,0,-1) ||
      Mark("candidate_1_0_0")!=(string)expected[0] || Mark("offer_1_0_0")!=PreviewProof()) return false;
   int fd=FileOpen(Payload(1,0,0),FILE_READ|FILE_BIN);
   if(fd!=INVALID_HANDLE) { FileClose(fd); return false; }
   if(changes==0) {
      if(!WriteMark("candidate_1_0_0",(string)(expected[0]+1))) return false;
   } else {
      string h=referenceHash[0];
      if(Mark("refused_1")=="" ||
         !WriteMark("offer_1_0_0",Binding(1,0,0)+StringSubstr(h,1)+StringSubstr(h,0,1))) return false;
   }
   changes++;
   return WriteMark("replaced_"+n,"1_0_0:denied:3");
}

// A changed preview never reaches the ordinary publication path. Only the controlled
// fixture can restore the original mark after a recorded refusal, under the gate.
bool RefuseReplacement(int &guard,string key,string priorCount,string priorProof,
                       string currentCount,string currentProof,string actual) {
   section="";
   if(key!="1_0_0" || changes>=2 || actual!=referenceHash[0] ||
      priorCount!=(string)expected[0] || priorProof!=PreviewProof() ||
      FileIsExist(dir+"verified_"+key+".txt") || FileIsExist(dir+"rejected_"+key+".txt")) return false;
   string n=(string)(changes+1);
   string h=referenceHash[0];
   string changed=Binding(1,0,0)+StringSubstr(h,1)+StringSubstr(h,0,1);
   if(currentCount!=(changes==0?(string)(expected[0]+1):priorCount) ||
      currentProof!=(changes==1?changed:priorProof) ||
      Mark("replaced_"+n)!=key+":denied:3") return false;
   if(!WriteMark("refused_"+n,key+":"+priorCount+":"+priorProof+":"+currentCount+":"+currentProof))
      return false;
   if(changes==0) {
      if(!WriteMark("candidate_"+key,priorCount)) return false;
   } else if(!WriteMark("offer_"+key,priorProof)) return false;
   changes++;
   FileClose(guard); guard=INVALID_HANDLE;
   return CostSave(key+"_change"+n);
}

bool CandidatePresent(string key) {
   ulong started=GetMicrosecondCount();
   bool found=FileIsExist(dir+"candidate_"+key+".txt");
   CostRecord((found?"exists_":"absent_")+key,started);
   return found;
}
