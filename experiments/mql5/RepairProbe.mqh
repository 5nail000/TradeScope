// WARM-22. Dispatchers hold the queue gate here. Hints never change the journal.
int dispatchTurn=0;
ulong missedAt[10];
struct GateTry {
   int gen,slot,ok;
   ulong callback,start,end;
};
GateTry attempts[256];
int nAttempts=0;

bool SaveAttempts() {
   string file=dir+"attempt_"+(string)Role+".tsv";
   if(nAttempts<1 || FileIsExist(file)) return false;
   int fd=FileOpen(file,FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
   if(fd==INVALID_HANDLE) return false;
   bool ok=true;
   for(int i=0;i<nAttempts && ok;i++)
      ok=FileWrite(fd,Role,attempts[i].gen,attempts[i].slot,attempts[i].callback,
                   attempts[i].start,attempts[i].end,attempts[i].ok)>0;
   FileClose(fd);
   return ok;
}

// Inject failure after the grant and queue are durable. No original hint is written.
bool LoseHint(int s,int r) {
   string key=Tag(roundId,s,r);
   if(FileIsExist(dir+"notice_"+key+".txt") || missedAt[r]!=0 ||
      localBook.owner[s]!=r || localBook.phase[s]!=1 || localBook.g!=roundId) return false;
   missedAt[r]=GetMicrosecondCount();
   return WriteMark("lost_"+key,(string)localBook.token[s]+":"+(string)dispatchTurn+":"+
                    (string)missedAt[r]+":"+(string)GetTickCount64());
}

// -1: inconsistent, 0: no missing hint, 1: dedicate this turn to recovery.
int RestoreHints() {
   int result=0;
   for(int s=0;s<2;s++) {
      int r=slots[s];
      if(r<0) continue;
      string key=Tag(roundId,s,r);
      if(FileIsExist(dir+"notice_"+key+".txt")) continue;
      if(Busy(s)) { result=1; continue; }
      GrantBook snapshot;
      if(bookDb==INVALID_HANDLE || !cached || !ReadBook(bookDb,snapshot) ||
         snapshot.g!=roundId || snapshot.owner[0]!=slots[0] || snapshot.owner[1]!=slots[1] ||
         snapshot.token[s]!=localBook.token[s] || !snapshot.issued[r]) return -1;
      if(snapshot.phase[s]!=1) continue; // Already entered. Never reissue this grant.
      if(!CurrentRound() || !Admit(roundId,s,r) || FileIsExist(dir+"entered_"+key+".txt"))
         return -1;
      ulong start=GetMicrosecondCount();
      if(!WriteMark("notice_"+key,"1") ||
         !WriteMark("restored_"+key,(string)snapshot.token[s]+":"+(string)dispatchTurn+":"+
                    (string)snapshot.count+":"+(string)start+":"+(string)GetTickCount64())) return -1;
      result=1;
   }
   return result;
}

// Hold only the decision, never the reader slot, until a delayed original is observed.
int DelayedOriginal() {
   if(slots[0]!=0) return 0;
   string key=Tag(roundId,0,0);
   if(!FileIsExist(dir+"candidate_"+key+".txt")) return 0;
   if(!FileIsExist(dir+"late_"+key+".txt")) {
      if(Busy(0) || !Admit(roundId,0,0) || Mark("entered_"+key)!="1") return -1;
      return WriteMark("late_"+key,"1")?1:-1;
   }
   if(!FileIsExist(dir+"ignored_"+key+".txt")) return 1;
   // Do not mix the probe with the WARM-15 cost trace.
   return 0;
}
bool ObserveDelayed() {
   if(Role!=0 || myGen<1) return true;
   string key=Tag(myGen,mine,Role);
   if(!FileIsExist(dir+"late_"+key+".txt") || FileIsExist(dir+"ignored_"+key+".txt"))
      return true;
   if(Mark("late_"+key)!="1") return true; // Writer may still hold the file.
   if(HintEligible(myGen) || mine!=0 || prepared || held!=INVALID_HANDLE || entryCount!=myGen)
      return false;
   return WriteMark("ignored_"+key,(string)entries[entryCount-1].seq+":"+(string)GetTickCount64());
}
