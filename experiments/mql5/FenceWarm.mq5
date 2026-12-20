#property strict
#property version "1.00"
#property description "WARM-08. Local demo only. Fixed archive and synthetic priority change."
input string Session="";
input int Role=-1;     // 0..9 passive workers, 10 local coordinator
input int Scenario=0; // 0 control, 1 two busy, 2 two busy + interrupted write
string symbols[10]={"EURUSD","GBPUSD","USDJPY","USDCHF","USDCAD","AUDUSD","NZDUSD","EURGBP","EURJPY","GBPJPY"};
int levels[10]={3,1,2,0,2,3,1,3,0,2};
// Counts for the fixed LOAD-03 archive only. Verify each row independently offline.
const int expected[10]={391,696,453,866,1003,291,329,423,785,419};
const long First=1797624670077,Last=First+299999;
string root="TradeScopeFence\\",dir;
long login=0;
ulong created=0,epoch=0;
int out=INVALID_HANDLE,leader=INVALID_HANDLE,held=INVALID_HANDLE;
int generation=1,slot[2]={-1,-1},old[2]={-1,-1};
bool ready[10],initialized=false,promoted=false,alarm=false,cut=false;
ulong both=0;
int mine=-1,mygen=0,finished=0;
MqlTick ticks[];

bool Safe() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
          !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) &&
          !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}

int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(Role<0 || Role>10 || Scenario<0 || Scenario>2 ||
      _Symbol!=(Role==10 ? "EURUSD" : symbols[Role]) ||
      MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B" || StringLen(Session)!=19 ||
      StringFind(Session,"FenceWarm")!=0 || StringFind(Session,"\\")>=0 ||
      StringFind(Session,"/")>=0) return INIT_FAILED;
   dir=root+Session+"\\";
   if(FileIsExist(dir+"ready_"+(string)Role+".txt")) return INIT_FAILED;
   if(Role==10) {
      leader=FileOpen(root+"supervisor.lock",FILE_BIN|FILE_READ|FILE_WRITE);
      if(leader==INVALID_HANDLE) return INIT_FAILED;
   }
   created=GetTickCount64();
   return EventSetMillisecondTimer(50) ? INIT_SUCCEEDED : INIT_FAILED;
}

bool Put(string name,long value) {
   int f=FileOpen(dir+name+".txt",FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(f==INVALID_HANDLE) return false;
   bool ok=FileWrite(f,value)>0;
   FileClose(f);
   return ok;
}

long Get(string name) {
   if(!FileIsExist(dir+name+".txt")) return 0;
   int f=FileOpen(dir+name+".txt",FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ);
   if(f==INVALID_HANDLE) return 0;
   long value=StringToInteger(FileReadString(f));
   FileClose(f);
   return value;
}

int Physical(int s) {
   // Terminal-wide across all generations. A busy handle is never stolen.
   return FileOpen(root+"slot_"+(string)s+".lock",FILE_READ|FILE_WRITE|FILE_BIN);
}

string Stamp(int gen,int s,int role) {
   return (string)gen+"_"+(string)s+"_"+(string)role;
}

bool Store(bool truncate=false) {
   int f=FileOpen(dir+"queue.bin",FILE_BIN|FILE_WRITE);
   if(f==INVALID_HANDLE) return false;
   int v[6];
   v[0]=generation; v[1]=slot[0]; v[2]=slot[1];
   for(int i=0;i<3;i++) v[i+3]=~v[i];
   uint n=FileWriteArray(f,v,0,truncate ? 2 : 6);
   FileClose(f);
   return n==(uint)(truncate ? 2 : 6);
}

bool Load(int &gen,int &a,int &b) {
   int f=FileOpen(dir+"queue.bin",FILE_BIN|FILE_READ);
   if(f==INVALID_HANDLE) return false;
   int v[6];
   bool ok=FileSize(f)==24 && FileReadArray(f,v,0,6)==6;
   FileClose(f);
   if(!ok) return false;
   for(int i=0;i<3;i++) if(v[i+3]!=~v[i]) return false;
   gen=v[0]; a=v[1]; b=v[2];
   return gen>0 && a>=-1 && a<10 && b>=-1 && b<10 && (a<0 || a!=b);
}

int Best() {
   int result=-1;
   for(int i=0;i<10;i++) {
      if(ready[i] || slot[0]==i || slot[1]==i || old[0]==i || old[1]==i) continue;
      if(result<0 || levels[i]<levels[result]) result=i;
   }
   return result;
}

void Schedule() {
   ulong now=GetTickCount64();
   if(!initialized) {
      if(FileIsExist(dir+"queue.bin") || !Store()) { ExpertRemove(); return; }
      initialized=true;
      FileWrite(out,"session",generation,now);
   }
   if(Scenario!=0 && both==0 && Get("entered_3")>0 && Get("entered_8")>0) {
      both=(ulong)MathMax(Get("entered_3"),Get("entered_8"));
      FileWrite(out,"both",both);
   }
   if(both>0 && now>=both+500 && !promoted) {
      promoted=true;
      levels[0]=0;
      FileWrite(out,"position",now,0);
   }
   if(both>0 && now>=both+1000 && !alarm && !ready[0] && slot[0]==3 && slot[1]==8) {
      alarm=true;
      FileWrite(out,"alarm",now,0);
   }
   if(Scenario==2 && alarm && !cut && now>=both+1500) {
      if(!Store(true)) { ExpertRemove(); return; }
      cut=true;
      FileWrite(out,"torn",now);
      FileFlush(out);
      return;
   }
   int g,a,b;
   bool intact=Load(g,a,b);
   if(!intact || g!=generation || a!=slot[0] || b!=slot[1]) {
      // Only a live coordinator with its own assignment state may rotate.
      // No reconstruction from a partial file. Unverifiable slots stay closed.
      for(int s=0;s<2;s++) {
         if(old[s]!=-1) { ExpertRemove(); return; }
         old[s]=slot[s]; slot[s]=-1;
      }
      generation++;
      ArrayInitialize(ready,false);
      finished=0;
      if(!Store()) { ExpertRemove(); return; }
      FileWrite(out,"rotate",generation,now,old[0],old[1]);
   }
   bool changed=false;
   for(int s=0;s<2;s++) {
      int f=Physical(s);
      if(f==INVALID_HANDLE) continue;
      FileClose(f);
      if(old[s]>=0) {
         FileWrite(out,"free",generation,GetTickCount64(),s,old[s]);
         old[s]=-1;
      }
      int r=slot[s];
      if(r>=0) {
         long n=Get("done_"+Stamp(generation,s,r));
         if(n!=expected[r]) continue;
         ready[r]=true; finished++;
         FileWrite(out,"accept",generation,GetTickCount64(),s,r,n);
         slot[s]=-1;
         changed=true;
      }
      if(slot[s]<0) {
         int role=Best();
         if(role<0) continue;
         slot[s]=role;
         changed=true;
         FileWrite(out,"grant",generation,GetTickCount64(),s,role,levels[role]);
      }
   }
   if(changed && !Store()) { ExpertRemove(); return; }
   if(finished==10) {
      FileWrite(out,"complete",generation,GetTickCount64(),finished);
      FileFlush(out);
      if(!Put("finish",generation)) { ExpertRemove(); return; }
      ExpertRemove();
   }
}

void Worker(int guard) {
   int gen,a,b;
   bool ok=Load(gen,a,b);
   if(held!=INVALID_HANDLE) {
      if(!ok || gen!=mygen || (mine==0 ? a : b)!=Role || !Safe() ||
         login!=AccountInfoInteger(ACCOUNT_LOGIN) || !TerminalInfoInteger(TERMINAL_CONNECTED)) {
         FileWrite(out,"stale",mygen,GetTickCount64(),mine,Role);
      } else {
         string key=Stamp(gen,mine,Role);
         int n=ArraySize(ticks);
         if(n<=0 || !Put("done_"+key,n)) { FileClose(guard); ExpertRemove(); return; }
         FileWrite(out,"publish",gen,GetTickCount64(),mine,Role,n);
      }
      FileWrite(out,"leave",mygen,GetTickCount64(),mine,Role);
      FileClose(held); held=INVALID_HANDLE;
      ArrayFree(ticks);
      FileClose(guard);
      return;
   }
   if(!ok || (a!=Role && b!=Role) || mygen>=gen) { FileClose(guard); return; }
   mine=(a==Role ? 0 : 1);
   held=Physical(mine);
   if(held==INVALID_HANDLE) { FileClose(guard); return; }
   mygen=gen;
   ulong start=GetTickCount64();
   FileWrite(out,"enter",gen,start,mine,Role);
   if(gen==1) Put("entered_"+(string)Role,(long)start);
   FileFlush(out);
   FileClose(guard);
   // No dispatcher lock held over the delayed read.
   if(Scenario!=0 && gen==1 && (Role==3 || Role==8)) Sleep(Role==3 ? 4000 : 7000);
   if(IsStopped() || !Safe() || login!=AccountInfoInteger(ACCOUNT_LOGIN)) { ExpertRemove(); return; }
   ResetLastError();
   ulong t=GetMicrosecondCount();
   int n=CopyTicksRange(_Symbol,ticks,COPY_TICKS_ALL,First,Last);
   int err=GetLastError();
   ulong duration=GetMicrosecondCount()-t;
   FileWrite(out,"read",gen,GetTickCount64(),mine,Role,n,err,duration);
   if(n!=expected[Role] || err!=0) { ExpertRemove(); return; }
   // Diagnostics are worker-local. Only the gated publish above creates a completion.
   for(int i=0;i<n;i++)
      FileWrite(out,"tick",gen,ticks[i].time_msc,ticks[i].bid,ticks[i].ask,ticks[i].last,
                ticks[i].flags,ticks[i].volume,ticks[i].volume_real);
}

void OnTimer() {
   ulong now=GetTickCount64();
   if(now-created>75000) { ExpertRemove(); return; }
   if(out==INVALID_HANDLE) {
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
      if(!Safe()) { ExpertRemove(); return; }
      login=AccountInfoInteger(ACCOUNT_LOGIN);
      out=FileOpen(dir+"worker_"+(string)Role+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
      if(out==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(out,"start",Role,Scenario,TerminalInfoInteger(TERMINAL_BUILD),_Symbol);
      if(!Put("ready_"+(string)Role,1)) { ExpertRemove(); return; }
   }
   if(!Safe() || login!=AccountInfoInteger(ACCOUNT_LOGIN)) { ExpertRemove(); return; }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) && held==INVALID_HANDLE) return;
   if(epoch==0) epoch=(ulong)Get("go");
   if(epoch==0 || now<epoch) return;
   if(Role!=10 && Get("finish")>0) { ExpertRemove(); return; }
   int guard=FileOpen(dir+"gate.lock",FILE_READ|FILE_WRITE|FILE_BIN);
   if(guard==INVALID_HANDLE) return;
   if(Role==10) {
      Schedule();
      FileClose(guard);
   } else Worker(guard);
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(held!=INVALID_HANDLE) FileClose(held);
   if(leader!=INVALID_HANDLE) FileClose(leader);
   if(out!=INVALID_HANDLE) {
      FileWrite(out,"stop",reason);
      FileClose(out);
      Put("end_"+(string)Role,1);
   }
}
