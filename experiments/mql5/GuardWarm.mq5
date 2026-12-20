#property strict
#property version "1.00"
#property description "Ten passive chart workers; fixed historical interval in isolated B."
input string Session="";
input int Role=-1;
const int Strategy=3;
input int TimerMode=0; // 0 switch inline, 1 keep 50ms clock, 2 switch on next event
input int Fault=0; // 0 normal, 3 busy 4s, 4 owner exits, 5 both owners exit
input int Target=3;
// Synthetic priority: open position, pending order, assigned EA, other.
// Ties use the original instrument order. No orders are placed.
int level[10]={3,1,2,0,2,3,1,3,0,2};
int PriorityRank(int i) {
   int n=0;
   for(int j=0;j<10;j++)
      if(level[j]<level[i] || (level[j]==level[i] && j<i)) n++;
   return n;
}
string symbols[10]={"EURUSD","GBPUSD","USDJPY","USDCHF","USDCAD","AUDUSD","NZDUSD","EURGBP","EURJPY","GBPJPY"};
const long First=1797624670077;
const long Last=First+299999;
int rank=0;
string dir,key;
int out=INVALID_HANDLE;
long login=0,cursor=First-1;
int attempt=0,errors=0;
ulong created=0,warm=0,epoch=0,retry_at=0,previous=0;
bool primed=false,complete=false;

int marker=INVALID_HANDLE;
bool abandon=false,arm_next=false,settled=false;
ulong next_sample=0;

string OwnerFile(int i) { return dir+"owner_"+(string)i+".lock"; }

// Only an exclusive open of a known marker proves the original owner is gone.
// A missing, locked or malformed file cannot authorize reassignment.
bool Gone(int i) {
   if(i==Role) return false;
   int fd=FileOpen(OwnerFile(i),FILE_READ|FILE_BIN);
   if(fd==INVALID_HANDLE) return false;
   bool gone=FileSize(fd)==4 && FileReadInteger(fd)==1001+i;
   FileClose(fd);
   return gone;
}

bool Allowed() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
          !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) &&
          !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}

int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(TimerMode<0 || TimerMode>2 || (Fault!=0 && Fault!=3 && Fault!=4 && Fault!=5) || Target<0 || Target>9 || Role<0 || Role>9 || _Symbol!=symbols[Role] || StringLen(Session)!=21 ||
      StringFind(Session,"GuardActive")!=0 || StringToInteger(StringSubstr(Session,11))<=0 ||
      StringFind(Session,"\\")>=0 || StringFind(Session,"/")>=0 ||
      MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B") return INIT_FAILED;
   dir="TradeScopeGuard\\"+Session+"\\";
   key=(string)Role;
   rank=PriorityRank(Role);
   // A session never reuses a role, even after its original owner disappears.
   string owner=OwnerFile(Role);
   if(FileIsExist(owner)) return INIT_FAILED;
   marker=FileOpen(owner,FILE_WRITE|FILE_READ|FILE_BIN);
   if(marker==INVALID_HANDLE || FileSize(marker)!=0 || FileWriteInteger(marker,1001+Role)!=4)
      return INIT_FAILED;
   FileFlush(marker);
   created=GetTickCount64();
   return EventSetMillisecondTimer(50) ? INIT_SUCCEEDED : INIT_FAILED;
}

void Mark(string state) {
   FileFlush(out);
   int f=FileOpen(dir+state+"_"+key+".txt",FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(f!=INVALID_HANDLE) {
      FileWrite(f,GetTickCount64());
      FileClose(f);
   }
}

ulong Boundary(string name) {
   string file=dir+name+".txt";
   if(!FileIsExist(file)) return 0;
   int f=FileOpen(file,FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ);
   if(f==INVALID_HANDLE) return 0;
   long value=StringToInteger(FileReadString(f));
   FileClose(f);
   return (value>0 ? (ulong)value : 0);
}

bool ReadPart(int part,long until,ulong now,ulong gap) {
   long before=(part==-1 ? First-1 : cursor);
   if(until<=before) return false;
   MqlTick ticks[];
   ResetLastError();
   ulong t=GetMicrosecondCount();
   int n=CopyTicksRange(_Symbol,ticks,COPY_TICKS_ALL,(ulong)(before+1),(ulong)until);
   int err=GetLastError();
   ulong read_us=GetMicrosecondCount()-t;
   bool good=(err==0 && n>=0 && (part>=0 || n>0));
   if(good) {
      for(int j=0;j<n;j++)
         FileWrite(out,"tick",part,ticks[j].time_msc,ticks[j].bid,ticks[j].ask,
                   ticks[j].last,ticks[j].flags,ticks[j].volume,ticks[j].volume_real);
   }
   ulong work_us=GetMicrosecondCount()-t;
   FileWrite(out,"window",part,now,before+1,until,n,err,read_us,work_us,gap,
             MQLInfoInteger(MQL_MEMORY_USED),GetTickCount64());
   if(good && part>=0) cursor=until;
   if(!good) errors++;
   return good;
}


// A short exclusive lock protects grants only. Never keep it across a tick read.
// Per role: 0 waiting, -1 granted, -2 ready, -3 owner lost.
// The last cell is an increasing event id shared by all ten charts.
bool publish=false,success=false,expired=false;

bool QueueStep() {
   int f=FileOpen(dir+"queue.bin",FILE_BIN|FILE_READ|FILE_WRITE);
   if(f==INVALID_HANDLE) return false;
   long state[11];
   ArrayInitialize(state,0);
   if(FileSize(f)>0 && FileReadArray(f,state,0,11)!=11) {
      FileClose(f); ExpertRemove(); return false;
   }
   ulong now=GetTickCount64();
   bool changed=false;
   if(publish) {
      if(state[Role]!=-1) { FileClose(f); ExpertRemove(); return false; }
      state[Role]=(success ? -2 : (long)retry_at);
      FileWrite(out,"release",++state[10],Role,now,state[Role]);
      changed=true;
   }
   // The role is retired, never marked successful or silently re-created.
   int free_slots=2;
   settled=true;
   for(int i=0;i<10;i++) {
      if(state[i]==-1 && Gone(i)) {
         state[i]=-3;
         FileWrite(out,"reclaim",++state[10],i,GetTickCount64(),Role);
         changed=true;
      }
      if(state[i]==-1) free_slots--;
      if(state[i]!=-2 && state[i]!=-3) settled=false;
   }
   now=GetTickCount64();
   while(free_slots>0 && now<warm+12000) {
      int best=-1,best_rank=10;
      for(int i=0;i<10;i++) {
         if(state[i]<0 || state[i]>(long)now) continue;
         int r=PriorityRank(i);
         if(r<best_rank) { best=i; best_rank=r; }
      }
      if(best<0) break;
      state[best]=-1;
      FileWrite(out,"grant",++state[10],best,now,best_rank);
      free_slots--;
      changed=true;
   }
   bool claimed=(state[Role]==-1);
   if(changed) {
      FileSeek(f,0,SEEK_SET);
      if(FileWriteArray(f,state,0,11)!=11) { FileClose(f); ExpertRemove(); return false; }
   }
   FileClose(f);
   publish=false;
   return claimed;
}

void OnTimer() {
   ulong now=GetTickCount64();
   if(now-created>90000) { ExpertRemove(); return; }
   if(out==INVALID_HANDLE) {
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
      if(!Allowed()) { ExpertRemove(); return; }
      login=AccountInfoInteger(ACCOUNT_LOGIN);
      out=FileOpen(dir+"worker_"+key+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
      if(out==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(out,"ready",Role,_Symbol,now,TerminalInfoInteger(TERMINAL_BUILD),Strategy,rank,level[Role]);
      FileWrite(out,"settings",TimerMode,Fault,Target);
      Mark("ready");
   }
   if(!Allowed() || login!=AccountInfoInteger(ACCOUNT_LOGIN)) { ExpertRemove(); return; }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) { FileWrite(out,"offline",now); return; }
   if(warm==0) warm=Boundary("warm");
   if(!primed) {
      if(warm==0 || now<warm) return;
      if(!publish && now>=warm+12000) {
         expired=true;
         FileWrite(out,"timeout",now,attempt);
         ExpertRemove(); return;
      }
      if(!publish) {
         if(!QueueStep()) return;
         attempt++;
         now=GetTickCount64();
         FileWrite(out,"attempt",attempt,now);
         if((Fault==4 && Role==Target) || (Fault==5 && rank<2)) {
            // Simulate disappearance between grant and completion. No release, no cleanup
            // of the queue or marker by the departing worker.
            abandon=true;
            FileWrite(out,"abandon",now);
            FileFlush(out);
#ifdef GUARD_FAULT_TEST
            // Dedicated demo fault-injection build only. This worker stops inside
            // the MQL runtime while the dispatcher lock is already released.
            int empty[];
            FileWrite(out,"fatal_probe",GetTickCount64());
            FileFlush(out);
            Print("GuardFault unreachable ",empty[Role]);
#endif
            ExpertRemove();
            return;
         } else {
            if(Role==Target && Fault==3 && attempt==1) {
               Sleep(4000);
               FileWrite(out,"busy",now,GetTickCount64());
               if(IsStopped() || !Allowed()) return;
            }
            success=ReadPart(-1,Last,GetTickCount64(),0);
         }
         int wait_s=attempt>=6 ? 30 : (1<<(attempt-1));
         retry_at=GetTickCount64()+(ulong)wait_s*1000;
         publish=true;
      }
      QueueStep();
      if(publish || !success) return;
      primed=true;
      if(TimerMode==0) {
         EventKillTimer();
         if(!EventSetMillisecondTimer(250)) { ExpertRemove(); return; }
      }
      arm_next=(TimerMode==2);
      epoch=GetTickCount64();
      next_sample=epoch;
      FileWrite(out,"capture",warm,epoch);
      FileFlush(out);
      now=epoch;
   }
   else {
      if(!settled && now<warm+12000) QueueStep();
      if(arm_next) {
         FileWrite(out,"rearm",now);
         EventKillTimer();
         if(!EventSetMillisecondTimer(250)) { ExpertRemove(); return; }
         arm_next=false;
         return;
      }
   }
   if(TimerMode==1) {
      if(now<next_sample) return;
      next_sample=epoch+((now-epoch)/250+1)*250;
   }
   long end=First+(long)(now-epoch)*20;
   if(end>Last) end=Last;
   ReadPart(0,end,now,previous>0 ? now-previous : 0);
   previous=now;
   if(cursor==Last) { complete=true; ExpertRemove(); }
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(out==INVALID_HANDLE) return;
   FileWrite(out,"stop",complete,GetTickCount64(),attempt,errors);
   if(complete || expired || abandon) Mark("done");
   // Test abandoned handles by relying on program unload for marker closure.
   FileClose(out);
}
