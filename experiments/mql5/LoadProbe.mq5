#property strict
#property version "1.00"
#property description "Portable demo lab only. Timer control, tick replay and synthetic workers."
input int Role=0; // 0 control, 1 replay, 2..9 independent workers
#ifdef SPLIT_LAB
const string Folder="TradeScopeSplit\\";
const int Duration=915000;
#else
#ifdef LOCAL_HTTP_LAB
const string Folder="TradeScopeHTTP\\";
const int Duration=1035000;
#else
const string Folder="TradeScopeLab\\";
const int Duration=1800000;
#endif
#endif
string symbols[2]={"EURUSD","GBPUSD"};
ulong last_call=0,epoch=0,created=0;
long first=0,login=0;
int log_handle=INVALID_HANDLE,ticks_handle=INVALID_HANDLE;
int previous=-1,cursor=0;
double checksum=0;
bool done=false;

bool InLab() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   return !MQLInfoInteger(MQL_TESTER) && !TerminalInfoInteger(TERMINAL_VPS)
       && TerminalInfoString(TERMINAL_PATH)==path && StringLen(path)>2
       && StringFind(path,"\\TradeScopeLab_load_")>=0
       && StringSubstr(path,StringLen(path)-2)=="\\B";
}

bool Investor() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
          !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) &&
          !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}

int OnInit() {
   if(!InLab() || Role<0 || Role>9) return INIT_FAILED;
#ifdef SPLIT_LAB
#ifdef SPLIT_SENDER
   if(Role!=9) return INIT_PARAMETERS_INCORRECT;
#else
   if(Role==9) return INIT_PARAMETERS_INCORRECT;
#endif
#endif
   created=GetTickCount64();
   return EventSetMillisecondTimer(Role==1 ? 250 : 100) ? INIT_SUCCEEDED : INIT_FAILED;
}

bool Prepare() {
   if(!Investor() || !TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   if(!SymbolSelect(symbols[0],true) || !SymbolSelect(symbols[1],true)) return false;
   login=AccountInfoInteger(ACCOUNT_LOGIN);
   int flags=FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ;
   log_handle=FileOpen(Folder+"load_"+(string)Role+".tsv",flags,'\t',CP_UTF8);
   if(log_handle==INVALID_HANDLE) return false;
#ifdef SPLIT_SENDER
   if(!OpenTrace(Folder,flags)) { ExpertRemove(); return false; }
#endif
   if(Role==1) {
      ticks_handle=FileOpen(Folder+"replay.tsv",flags,'\t',CP_UTF8);
      if(ticks_handle==INVALID_HANDLE) { ExpertRemove(); return false; }
#ifdef LOCAL_HTTP_LAB
      if(!OpenTrace(Folder,flags)) { ExpertRemove(); return false; }
#endif
   }
   FileWrite(log_handle,"ready",Role,GetTickCount64(),TerminalInfoInteger(TERMINAL_BUILD));
   FileFlush(log_handle);
   return true;
}

void ReadStart() {
   int f=FileOpen(Folder+"begin.txt",FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ);
   if(f==INVALID_HANDLE) return;
   ulong start=(ulong)StringToInteger(FileReadString(f));
   long stamp=StringToInteger(FileReadString(f));
   FileClose(f);
   if(start>=created && stamp>0) { epoch=start; first=stamp; }
}

int Replay(int until,int &errors) {
   int total=0;
   MqlTick ticks[];
   for(int s=0;s<2;s++) {
      ResetLastError();
      int n=CopyTicksRange(symbols[s],ticks,COPY_TICKS_ALL,first+cursor,first+until-1);
      if(n<0 || GetLastError()!=0) { errors++; continue; }
      total+=n;
      for(int i=0;i<n;i++) {
         if(!FileWrite(ticks_handle,previous,s,ticks[i].time_msc,ticks[i].bid,ticks[i].ask,
                       ticks[i].last,ticks[i].flags,ticks[i].volume,ticks[i].volume_real)) errors++;
      }
   }
   cursor=until;
   return total;
}

int Worker(int &errors) {
   MqlRates bars[64];
   int n=CopyRates(_Symbol,PERIOD_M1,0,64,bars);
   if(n!=64) { errors++; return 0; }
   double sum=0;
   for(int j=0;j<n;j++) sum+=bars[j].close;
   checksum=sum/n;
   return n;
}

void OnTimer() {
   ulong at=GetMicrosecondCount(),now=GetTickCount64();
   if(done) {
      if(Role==0 && now>=epoch+Duration+10000 && InLab() && Investor()) {
         EventKillTimer();
         TerminalClose(0);
      }
      return;
   }
   if(log_handle==INVALID_HANDLE && !Prepare()) return;
   if(!Investor() || login!=AccountInfoInteger(ACCOUNT_LOGIN)) { ExpertRemove(); return; }
   if(!epoch) {
#ifdef SPLIT_SENDER
      if(!CheckLocal(now)) return;
#endif
#ifdef LOCAL_HTTP_LAB
      if(Role==1 && !CheckLocal(now)) return;
#endif
      ReadStart();
      return;
   }
   if(now<epoch) return;
   int t=(int)(now-epoch);
   int phase=t/300000;
   if(phase!=previous) {
      if(Role==1 && ticks_handle!=INVALID_HANDLE) FileFlush(ticks_handle);
      previous=phase;
      cursor=0;
   }
   if(t>=Duration) {
      FileWrite(log_handle,"end",t,checksum);
      FileFlush(log_handle);
      done=true;
      return;
   }
   int count=0,errors=0;
   ulong gap=(last_call==0 ? 0 : at-last_call);
   last_call=at;
#ifdef SPLIT_LAB
   bool collect=phase<3;
#else
#ifdef LOCAL_HTTP_LAB
   bool collect=phase<3;
#else
   bool collect=phase==1 || phase==2 || phase==5;
#endif
#endif
   if(Role==1 && collect && cursor<300000) {
      int until=(t%300000>=299500 ? 300000 : t%300000+250);
      if(until>cursor) count=Replay(until,errors);
   }
#ifdef LOCAL_HTTP_LAB
   if(Role==1) SendSummary(t,count);
#endif
#ifdef SPLIT_COLLECTOR
   if(Role==1 && !Publish(Folder,t,count)) errors++;
#endif
#ifdef SPLIT_SENDER
   count=SendNext(Folder,t,errors);
#else
   if(Role>=2) count=Worker(errors);
#endif
   ulong work=GetMicrosecondCount()-at;
   FileWrite(log_handle,"sample",phase,t,gap,work,count,errors,
             MQLInfoInteger(MQL_MEMORY_USED),TerminalInfoInteger(TERMINAL_CONNECTED),cursor);
   if(t%5000<100) FileFlush(log_handle);
}

void OnDeinit(const int reason) {
   EventKillTimer();
#ifdef SPLIT_SENDER
   CloseTrace();
#endif
#ifdef LOCAL_HTTP_LAB
   if(Role==1) CloseTrace();
#endif
   if(ticks_handle!=INVALID_HANDLE) FileClose(ticks_handle);
   if(log_handle!=INVALID_HANDLE) FileClose(log_handle);
}
