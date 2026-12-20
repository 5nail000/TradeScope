#property strict
#property version "1.00"
#ifndef WARM_CASCADE
#ifndef WARM_INTEGRITY
#property description "WARM-10. Dedicated isolated demo B fault experiment only."
#endif
#endif
#include "RecordDigest.mqh"

input string Session="";
input int Role=-1;     // Readers 0..9, initial coordinator 10, standby 11.
input int Scenario=0; // 0 retire, 1 fault, 2 fault and damaged witness, 3 late takeover.
const string symbols[10]={"EURUSD","GBPUSD","USDJPY","USDCHF","USDCAD","AUDUSD","NZDUSD","EURGBP","EURJPY","GBPJPY"};
const int priority[10]={0,1,2,0,2,3,1,3,0,2};
const int expected[10]={391,696,453,866,1003,291,329,423,785,419};
const long first=1797624670077,last=first+299999;
string root="TradeScopeRestart\\",dir,identity;
int logFile=INVALID_HANDLE,leader=INVALID_HANDLE,held=INVALID_HANDLE;
long account=0;
ulong created=0,epoch=0,observed=0;
int myGen=0,mine=-1,slots[2]={-1,-1},retired[2]={3,8},accepted=0;
bool ready[10],armed=false,active=false;
MqlTick ticks[];

bool Safe() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
      (account==0 || AccountInfoInteger(ACCOUNT_LOGIN)==account) &&
      AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
      AccountInfoInteger(ACCOUNT_MARGIN_MODE)==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING &&
      AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
      !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}
int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   int maxRole=11,maxScenario=3;
#ifdef WARM_INTEGRITY
   maxRole=10; maxScenario=2;
#endif
#ifdef WARM_SPLIT
   maxScenario=4;
#endif
#ifdef WARM_COST
   maxScenario=0;
#endif
#ifdef WARM_PREFETCH
#ifdef WARM_JOURNAL
   maxRole=11;
#else
   if(Scenario!=3) return INIT_FAILED;
   maxScenario=3;
#endif
#endif
#ifdef WARM_CASCADE
   maxRole=12; maxScenario=6;
#endif
   if(Role<0 || Role>maxRole || Scenario<0 || Scenario>maxScenario || _Symbol!=(Role<10?symbols[Role]:"EURUSD") ||
      MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B" || StringLen(Session)!=18 ||
      StringFind(Session,"Warm")!=0 || (string)StringToInteger(StringSubstr(Session,4))!=StringSubstr(Session,4))
      return INIT_FAILED;
   dir=root+Session+"\\";
   if(FileIsExist(dir+"worker_"+(string)Role+".tsv")) return INIT_FAILED;
   created=GetTickCount64();
   return EventSetMillisecondTimer(50)?INIT_SUCCEEDED:INIT_FAILED;
}
#ifdef WARM_COST
#include "CostTrace.mqh"
#endif
void Log(string op,int gen,int slot=-1,int role=-1,long value=0) {
#ifdef WARM_COST
   ulong started=GetMicrosecondCount();
#endif
   FileWrite(logFile,op,GetTickCount64(),gen,slot,role,value);
   FileFlush(logFile);
#ifdef WARM_COST
   CostRecord("log_"+op,started);
#endif
}
bool WriteMark(string key,string payload,bool damage=false) {
#ifdef WARM_COST
   ulong started=GetMicrosecondCount();
#endif
   string body=Seal(identity+":"+key+":"+payload);
#ifdef WARM_COST
   ulong digestUs=GetMicrosecondCount()-started;
#endif
   if(body=="") return false;
   int fd=FileOpen(dir+key+".txt",FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(fd==INVALID_HANDLE) return false;
   bool ok=FileWrite(fd,damage?StringSubstr(body,0,12):body)>0;
   FileClose(fd);
#ifdef WARM_COST
   CostRecord("write_"+key,started,digestUs);
#endif
   return ok;
}
string Mark(string key) {
#ifdef WARM_COST
   ulong started=GetMicrosecondCount();
#endif
   int fd=FileOpen(dir+key+".txt",FILE_READ|FILE_TXT|FILE_ANSI);
#ifdef WARM_COST
   if(fd==INVALID_HANDLE) { CostRecord("missing_"+key,started); return ""; }
   string raw=FileReadString(fd);
   ulong checkStart=GetMicrosecondCount();
   string line=Unseal(raw);
   ulong digestUs=GetMicrosecondCount()-checkStart;
   FileClose(fd);
   CostRecord("read_"+key,started,digestUs);
#else
   if(fd==INVALID_HANDLE) return "";
   string line=Unseal(FileReadString(fd));
   FileClose(fd);
#endif
   string prefix=identity+":"+key+":";
   if(StringFind(line,prefix)!=0) return "";
   return StringSubstr(line,StringLen(prefix));
}
string Queue(int gen,int a,int b) { return (string)gen+":"+(string)a+":"+(string)b; }
string Tag(int gen,int s,int r) { return (string)gen+"_"+(string)s+"_"+(string)r; }
int Lock(string file) { return FileOpen(root+file+".lock",FILE_READ|FILE_BIN); }
int Place(int s) { return Lock("slot_"+(string)s); }
bool Guarded() {
   // A missing file never signifies ownership. No reader creates a missing marker.
#ifdef WARM_COST
   ulong started=GetMicrosecondCount();
#endif
   bool guarded=FileIsExist(root+"leader.lock") && FileIsExist(root+"slot_0.lock") && FileIsExist(root+"slot_1.lock");
#ifdef WARM_COST
   CostRecord("guards",started);
#endif
   return guarded;
}
bool Busy(int s) {
#ifdef WARM_COST
   ulong started=GetMicrosecondCount();
#endif
   int fd=Place(s);
   if(fd!=INVALID_HANDLE) FileClose(fd);
#ifdef WARM_COST
   CostRecord("slot_"+(string)s,started);
#endif
   return fd==INVALID_HANDLE;
}
bool LeaderHeld() {
#ifdef WARM_COST
   ulong started=GetMicrosecondCount();
#endif
   int fd=Lock("leader");
   if(fd!=INVALID_HANDLE) FileClose(fd);
#ifdef WARM_COST
   CostRecord("leader",started);
#endif
   return fd==INVALID_HANDLE;
}
bool Admit(int gen,int s,int r) {
   if(!Guarded() || !LeaderHeld() || Mark("blocked")!="" || Mark("epoch")!=(string)gen) return false;
   string fields[];
   if(StringSplit(Mark("queue"),':',fields)!=3 || fields[0]!=(string)gen || fields[s+1]!=(string)r)
      return false;
   return gen==1 || Mark("gap")=="1:"+(string)gen;
}
#ifdef WARM_INTEGRITY
#include "IntegrityGate.mqh"
#endif
#ifdef WARM_JOURNAL
#include "GrantBook.mqh"
#endif
#ifdef WARM_SPLIT
#include "SplitGate.mqh"
#endif
bool Reader(int &guard) {
   if(held!=INVALID_HANDLE) {
      // Decision and candidate publication occur under the very same gate as rotation.
      if(!Admit(myGen,mine,Role)) Log("stale",myGen,mine,Role);
      else {
#ifdef WARM_INTEGRITY
         if(!WriteMark("offer_"+Tag(myGen,mine,Role),offer)) return false;
#endif
         if(!WriteMark("candidate_"+Tag(myGen,mine,Role),(string)ArraySize(ticks))) return false;
         Log("candidate",myGen,mine,Role,ArraySize(ticks));
      }
      Log("leave",myGen,mine,Role);
      FileClose(held); held=INVALID_HANDLE;
      ArrayFree(ticks);
      return true;
   }
   int g=(int)StringToInteger(Mark("epoch"));
#ifdef WARM_ENTRY
   if(!prepared || entries[entryCount].gen!=g || !Safe() ||
      !TerminalInfoInteger(TERMINAL_CONNECTED) || FileIsExist(dir+"blocked.txt")) return false;
#endif
#ifdef WARM_CASCADE
   if(g<=myGen || g>3) return true;
#else
   if(g<=myGen || g>2) return true;
#endif
   for(int s=0;s<2;s++) {
      if(!Admit(g,s,Role)) continue;
#ifdef WARM_ENTRY
      if(s!=entries[entryCount].slot) return false;
#endif
      held=Place(s);
      if(held==INVALID_HANDLE) return true;
#ifdef WARM_JOURNAL
      if(!RecordGrant("enter",g,s,Role)) return false;
#endif
      myGen=g; mine=s;
      Log("enter",g,s,Role);
      if(!WriteMark("entered_"+Tag(g,s,Role),"1")) return false;
#ifdef WARM_ENTRY
      EndEntry(guard,localBook.count);
#else
      FileClose(guard); guard=INVALID_HANDLE;
#endif
      // The physical slot stays held. Other EAs may now acquire the gate.
#ifndef WARM_INTEGRITY
      if(g==1) Sleep(Role==3?4000:7000);
#endif
      if(IsStopped() || !Safe() || !TerminalInfoInteger(TERMINAL_CONNECTED)) { ExpertRemove(); return false; }
      ResetLastError();
      int n=CopyTicksRange(_Symbol,ticks,COPY_TICKS_ALL,first,last);
      int err=GetLastError();
      Log("read",g,s,Role,n);
      if(n!=expected[Role] || err!=0) { ExpertRemove(); return false; }
#ifdef WARM_INTEGRITY
      if(!PreparePayload(g,s)) return false;
#endif
      for(int j=0;j<n;j++)
         FileWrite(logFile,"tick",g,ticks[j].time_msc,ticks[j].bid,ticks[j].ask,
                   ticks[j].last,ticks[j].flags,ticks[j].volume,ticks[j].volume_real);
      return true; // released gate before IO
   }
   return true;
}
#ifndef WARM_CASCADE
#ifndef WARM_INTEGRITY
bool Primary() {
   if(!armed) {
      if(!Guarded() || Busy(0) || Busy(1) || FileIsExist(dir+"queue.txt")) return false;
      if(!WriteMark("queue",Queue(1,3,8)) || !WriteMark("epoch","1")) return false;
      Log("grant",1,0,3); Log("grant",1,1,8);
      armed=true;
   }
   if(Mark("witnessed")!="1") return true;
   if(!Busy(0) || !Busy(1) || Mark("queue")!=Queue(1,3,8)) return false;
   if(observed==0) observed=GetTickCount64();
   if(GetTickCount64()<observed+1100) return true;
   Log(Scenario==0?"retire":"fault",1);
   if(Scenario!=0) {
      // Dedicated test fault. Only this local MQL program stops. Both locks are still held.
      int empty[];
      Print("RecoverWarm unreachable ",empty[Role]);
   }
   ExpertRemove();
   return true;
}
#endif
#endif
int Next() {
   int r=-1;
   for(int i=0;i<10;i++) {
      if(ready[i] || slots[0]==i || slots[1]==i || retired[0]==i || retired[1]==i) continue;
      if(r<0 || priority[i]<priority[r]) r=i;
   }
   return r;
}
#ifdef WARM_CASCADE
#include "CascadeCoordinator.mqh"
#else
#ifndef WARM_INTEGRITY
bool Standby() {
   if(!armed) {
      if(Mark("entered_1_0_3")!="1" || Mark("entered_1_1_8")!="1") return true;
      if(!Guarded() || !Busy(0) || !Busy(1) || !LeaderHeld() ||
         Mark("epoch")!="1" || Mark("queue")!=Queue(1,3,8)) return false;
      // Witness the active assignment independently, before the original EA exits.
      if(!WriteMark("witness",Queue(1,3,8)+":urgent0",Scenario==2) ||
         !WriteMark("witnessed","1")) return false;
      observed=GetTickCount64();
      Log("denied",1); Log("position",1,-1,0);
      armed=true;
      return true;
   }
   if(!active) {
      if(Scenario==3 && GetTickCount64()<observed+5400) return true;
      leader=Lock("leader");
      if(leader==INVALID_HANDLE) return true;
      Log("acquired",1);
      if(!Guarded() || Mark("witness")!=Queue(1,3,8)+":urgent0" ||
         Mark("queue")!=Queue(1,3,8) || Mark("epoch")!="1" ||
         Mark("entered_1_0_3")!="1" || Mark("entered_1_1_8")!="1") {
         if(!WriteMark("blocked","1")) return false;
         Log("blocked",1);
         active=true;
      } else {
         if(!WriteMark("gap","1:2") || !WriteMark("queue",Queue(2,-1,-1)) ||
            !WriteMark("epoch","2")) return false;
         Log("rotate",2,-1,-1,(Busy(0)?1:0)+(Busy(1)?2:0));
         active=true;
      }
   }
   if(Mark("blocked")!="") {
      if(Busy(0) || Busy(1)) return true;
      Log("halt",1);
      if(!WriteMark("finish","blocked")) return false;
      ExpertRemove();
      return true;
   }
   if(!Guarded() || Mark("epoch")!="2" || Mark("queue")!=Queue(2,slots[0],slots[1]) ||
      Mark("gap")!="1:2") return false;
   bool changed=false;
   for(int s=0;s<2;s++) {
      if(Busy(s)) continue;
      if(retired[s]>=0) {
         Log("free",2,s,retired[s]);
         retired[s]=-1;
      }
      int r=slots[s];
      if(r>=0) {
         if(Mark("candidate_"+Tag(2,s,r))!=(string)expected[r]) continue;
         Log("accept",2,s,r,expected[r]);
         ready[r]=true; accepted++;
         slots[s]=-1; changed=true;
      }
      int next=Next();
      if(next>=0) {
         slots[s]=next; changed=true;
         Log("grant",2,s,next,priority[next]);
      }
   }
   if(changed && !WriteMark("queue",Queue(2,slots[0],slots[1]))) return false;
   if(accepted==10) {
      Log("complete",2,-1,-1,accepted);
      if(!WriteMark("finish","verified")) return false;
      ExpertRemove();
   }
   return true;
}
#endif
#endif
void OnTimer() {
#ifdef WARM_REPAIR
   ulong callback=GetMicrosecondCount();
#endif
   ulong now=GetTickCount64();
   if(now-created>75000) { ExpertRemove(); return; }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
   if(!Safe()) { ExpertRemove(); return; }
   if(logFile==INVALID_HANDLE) {
      account=AccountInfoInteger(ACCOUNT_LOGIN);
      string context=Session+":"+TerminalInfoString(TERMINAL_DATA_PATH)+":"+AccountInfoString(ACCOUNT_SERVER)+
         ":"+(string)account+":"+(string)Scenario+":"+(string)TerminalInfoInteger(TERMINAL_BUILD);
      for(int i=0;i<10;i++) context+=":"+symbols[i];
      identity=Digest(context);
      if(identity=="") { ExpertRemove(); return; }
      if(Role==10) {
         leader=Lock("leader");
         if(leader==INVALID_HANDLE) { ExpertRemove(); return; }
      }
      logFile=FileOpen(dir+"worker_"+(string)Role+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
      if(logFile==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(logFile,"start",Role,Scenario,TerminalInfoInteger(TERMINAL_BUILD),_Symbol);
#ifdef WARM_COST
      if(!CostRole("attached")) { ExpertRemove(); return; }
#endif
      if(!WriteMark("ready_"+(string)Role,"1")) { ExpertRemove(); return; }
   }
   if(epoch==0) {
      int go=FileOpen(dir+"go.txt",FILE_READ|FILE_TXT|FILE_ANSI);
      if(go==INVALID_HANDLE) return;
      epoch=(ulong)StringToInteger(FileReadString(go)); FileClose(go);
   }
   if(epoch==0 || now<epoch) return;
   if(Role<10 && Mark("finish")!="") { ExpertRemove(); return; }
#ifdef WARM_ENTRY
   bool entering=(Role<10 && held==INVALID_HANDLE);
   if(entering) {
#ifdef WARM_REPAIR
      if(!ObserveDelayed()) { ExpertRemove(); return; }
#endif
      int status=PrepareEntry();
      if(status<0) { ExpertRemove(); return; }
      if(status==0) return;
   }
#endif
#ifdef WARM_REPAIR
   if(entering && nAttempts>=ArraySize(attempts)) { ExpertRemove(); return; }
   ulong trying=GetMicrosecondCount();
#endif
   int guard=Lock("gate");
#ifdef WARM_REPAIR
   ulong returned=GetMicrosecondCount();
   if(entering) {
      int i=nAttempts++;
      attempts[i].gen=entries[entryCount].gen; attempts[i].slot=entries[entryCount].slot;
      attempts[i].callback=callback; attempts[i].start=trying; attempts[i].end=returned;
      attempts[i].ok=guard==INVALID_HANDLE?0:1;
   }
#endif
   if(guard==INVALID_HANDLE) return;
   if(Role<10) {
#ifdef WARM_ENTRY
      if(entering) {
#ifdef WARM_REPAIR
         entries[entryCount].locked=returned;
#else
         entries[entryCount].locked=GetMicrosecondCount();
#endif
         if(Role==8 && entries[entryCount].gen==1) {
            if(!DenyOldHint(guard)) { if(guard!=INVALID_HANDLE) FileClose(guard); ExpertRemove(); }
            return;
         }
      }
#endif
#ifdef WARM_SPLIT
      if(Role==3 && Scenario==3 && !RotateProbe()) {
         FileClose(guard); ExpertRemove(); return;
      }
#endif
      bool work=Reader(guard);
#ifdef WARM_ENTRY
      if(entering && prepared) work=false;
#endif
      if(guard!=INVALID_HANDLE) FileClose(guard);
      if(!work) ExpertRemove();
      return;
   }
#ifdef WARM_CASCADE
   bool ok=Cascade();
#else
#ifdef WARM_INTEGRITY
#ifdef WARM_SPLIT
   SplitSchedule(guard);
   return;
#else
   bool ok=VerifySchedule();
#endif
#else
   bool ok=Role==10?Primary():Standby();
#endif
#endif
#ifndef WARM_SPLIT
   FileClose(guard);
   if(!ok) { Log("invalid",0); ExpertRemove(); }
#endif
}
void OnDeinit(const int reason) {
   EventKillTimer();
#ifdef WARM_REPAIR
   if(Role<10 && !SaveAttempts()) Print("RepairWarm trace unavailable");
#endif
#ifdef WARM_TAIL
   CloseBook();
#ifdef WARM_ENTRY
   if(Role<10 && !SaveEntries()) Print("EntryWarm trace unavailable");
#endif
   if(sqlUsed>0 && !SaveSqlTimes()) Print("TailWarm trace unavailable");
#endif
#ifdef WARM_CASCADE
   if(journal!=INVALID_HANDLE) DatabaseClose(journal);
#endif
   if(held!=INVALID_HANDLE) FileClose(held);
   if(leader!=INVALID_HANDLE) FileClose(leader);
   if(logFile!=INVALID_HANDLE) {
#ifdef WARM_COST
      section="";
      CostRole("detached");
#endif
      Log("stop",0,-1,Role,reason);
      FileClose(logFile);
      WriteMark("end_"+(string)Role,"1");
   }
}
