// WARM-20. A notice permits connection setup only. It never grants a read.
struct EntryTime {
   int gen,slot,seq;
   ulong start,opened,configured,locked,sqlStart,sqlEnd,unlock,done;
};
EntryTime entries[2];
int entryCount=0;
bool prepared=false,refused=false;

bool SaveEntries() {
   string file=dir+"entry_"+(string)Role+".tsv";
   if(entryCount<1 || FileIsExist(file)) return false;
   int fd=FileOpen(file,FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
   if(fd==INVALID_HANDLE) return false;
   bool ok=true;
   for(int i=0;i<entryCount && ok;i++)
      ok=FileWrite(fd,Role,entries[i].gen,entries[i].slot,entries[i].seq,
                   entries[i].start,entries[i].opened,entries[i].configured,entries[i].locked,
                   entries[i].sqlStart,entries[i].sqlEnd,entries[i].unlock,entries[i].done)>0;
   FileClose(fd);
   return ok;
}

bool HintEligible(int gen) {
   return gen>myGen && !(gen==1 && refused);
}
// 0: wait for a hint or for the controlled epoch change, 1: take gate, -1: abort.
int PrepareEntry() {
   if(!prepared) {
      int gen=0,slot=-1;
      for(int g=2;g>0 && !gen;g--) {
         if(!HintEligible(g)) continue;
         for(int s=0;s<2;s++)
            if(FileIsExist(dir+"notice_"+Tag(g,s,Role)+".txt")) { gen=g; slot=s; break; }
      }
      if(gen==0) return 0;
      if(entryCount>=2 || bookDb!=INVALID_HANDLE || cached || !FileIsExist(dir+"grants.sqlite")) return -1;
      int i=entryCount;
      entries[i].gen=gen; entries[i].slot=slot;
      entries[i].start=GetMicrosecondCount();
      bookDb=DatabaseOpen(dir+"grants.sqlite",DATABASE_OPEN_READWRITE);
      entries[i].opened=GetMicrosecondCount();
      if(bookDb==INVALID_HANDLE || !DatabaseExecute(bookDb,"PRAGMA synchronous=FULL")) {
         CloseBook(); return -1;
      }
      entries[i].configured=GetMicrosecondCount();
      prepared=true;
      if(gen==1 && Role==8 && !WriteMark("pending_8","1_0_8")) return -1;
   }
   if(Role==8 && entries[entryCount].gen==1 && !FileIsExist(dir+"gap.txt")) return 0;
   return 1;
}

void EndEntry(int &guard,int seq) {
   int i=entryCount;
   entries[i].seq=seq;
   entries[i].unlock=GetMicrosecondCount();
   FileClose(guard); guard=INVALID_HANDLE;
   entries[i].done=GetMicrosecondCount();
   entryCount++; prepared=false;
}

bool DenyOldHint(int &guard) {
   if(Admit(1,0,Role) || Mark("epoch")!="2" || Mark("gap")!="1:2" ||
      !Safe() || !TerminalInfoInteger(TERMINAL_CONNECTED) || !Guarded() || !LeaderHeld() ||
      myGen!=0 || held!=INVALID_HANDLE || sqlUsed!=0 || refused) return false;
   EndEntry(guard,0);
   CloseBook();
   refused=true;
   return WriteMark("refused_8","1_0_8:2");
}
