#property strict
#property version "1.00"
#property description "TradeScope demo lab. Controlled queue restart and tick cache measurements."
#include "Spool.mqh"
#include "LocalExchange.mqh"

const string Root="TradeScopeRecovery\\";
const long First=1797624670077;
string symbols[2]={"EURUSD","GBPUSD"};
int phase=0,logfile=INVALID_HANDLE,step=1;
ulong started=0,finished_at=0,created=0;
long account=0;
bool measured[2][3],initialized=false,halted=false;
string marker="";

bool Lab() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   return !MQLInfoInteger(MQL_TESTER) && !TerminalInfoInteger(TERMINAL_VPS)
      && TerminalInfoString(TERMINAL_PATH)==path && StringLen(path)>2
      && StringFind(path,"\\TradeScopeLab_load_")>=0 && StringSubstr(path,StringLen(path)-2)=="\\B";
}

bool ReadOnlyDemo() {
   return AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && AccountInfoInteger(ACCOUNT_LOGIN)>0 && !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)
      && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && TerminalInfoInteger(TERMINAL_CONNECTED)
      && AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo";
}

int OnInit() {
   if(!Lab()) return INIT_FAILED;
   created=GetTickCount64();
   phase=(int)StringToInteger(ReadText(Root+"phase.txt",1));
   if(phase<1 || phase>3) return INIT_PARAMETERS_INCORRECT;
   return EventSetMillisecondTimer(250) ? INIT_SUCCEEDED : INIT_FAILED;
}

#include "RecordDigest.mqh"

void Mark(string event,int id=0,int value=0) {
   FileWrite(logfile,event,id,value,GetTickCount64());
   FileFlush(logfile);
}

void StopTest(string why) {
   Mark(why,step);
   halted=true;
   EventKillTimer();
}

bool StartSession() {
   if(!ReadOnlyDemo()) return false;
   account=AccountInfoInteger(ACCOUNT_LOGIN);
   string dir=Root+"pass"+(string)phase+"\\";
   int flags=FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ;
   logfile=FileOpen(dir+"run.tsv",flags,'\t',CP_UTF8);
   if(logfile==INVALID_HANDLE) return false;
   if(!OpenTrace(dir,flags)) { StopTest("trace_error"); return false; }
   started=GetTickCount64();
   FileWrite(logfile,"start",phase,started,created,TerminalInfoInteger(TERMINAL_BUILD));
   FileFlush(logfile);
   for(int i=0;i<2;i++) {
      if(!SymbolSelect(symbols[i],true)) { StopTest("symbol_error"); return false; }
   }
   return true;
}

bool WarmUp() {
   bool done=true;
   for(int s=0;s<2;s++) {
      int delay=phase==3 ? 60000 : (s==phase-1 ? 0 : 30000);
      for(int j=0;j<3;j++) {
         if(measured[s][j]) continue;
         ulong now=GetTickCount64();
         int offset=(j==2 ? 5000 : 0);
         if(now-started<(ulong)(delay+offset)) { done=false; break; }
         MqlTick ticks[];
         bool sync=SymbolIsSynchronized(symbols[s]);
         ResetLastError();
         ulong begin=GetMicrosecondCount();
         int n=CopyTicksRange(symbols[s],ticks,COPY_TICKS_ALL,First,First+299999);
         ulong elapsed=GetMicrosecondCount()-begin;
         int error=GetLastError();
         FileWrite(logfile,"read",s,j,now,now-started,elapsed,n,error,(int)sync);
         FileFlush(logfile);
         measured[s][j]=true;
      }
   }
   return done;
}

string Body(int id) {
   string row=Unseal(ReadText(PendingName(Root,id)));
   string counter;
   if(!CounterRow(row,id,counter)) return "";
   string mode=(id==4 ? "lost" : id==6 ? "heartbeat" : "sample");
   return mode+":"+(string)id+":"+counter;
}

bool Recover() {
   marker=Unseal(ReadText(Root+"manifest.txt"));
   if(StringFind(marker,"REC1:6:")!=0) return false;
   int first_pending=7;
   for(int id=1;id<=6;id++) {
      string pending=PendingName(Root,id),ok=ConfirmedName(Root,id);
      bool confirmed=FileIsExist(ok);
      if(confirmed==FileIsExist(pending)) return false;
      if(confirmed && first_pending!=7) return false;
      if(!confirmed && first_pending==7) first_pending=id;
      string counter;
      if(!CounterRow(Unseal(ReadText(confirmed ? ok : pending)),id,counter)) return false;
   }
   step=first_pending;
   Mark("resume",step,6);
   return true;
}

bool PrepareQueue() {
   if(phase==3) return Recover();
   marker="REC1:6:"+(string)started;
   for(int id=1;id<=6;id++) {
      string row=(string)id+":"+(string)(id*1000)+":"+(string)(id*10);
      if(!PublishRow(Root,id,Seal(row))) return false;
   }
   if(!PublishText(Root,Root+"manifest.txt",Seal(marker))) return false;
   Mark("seed",1,6);
   return true;
}

void OnTimer() {
   if(halted) return;
   if(!started && !StartSession()) return;
   if(!ReadOnlyDemo() || account!=AccountInfoInteger(ACCOUNT_LOGIN)) {
      StopTest("environment_changed");
      return;
   }
   ulong now=GetTickCount64();
   if(finished_at) {
      if(now-finished_at>4000 && Lab()) {
         EventKillTimer();
         TerminalClose(0);
      }
      return;
   }
   bool warm=WarmUp();
   if(!CheckLocal(GetTickCount64()) || !warm) return;
   if(phase==1) { Mark("primed"); finished_at=GetTickCount64(); return; }
   if(!initialized) {
      if(!PrepareQueue()) { StopTest("integrity_error"); return; }
      initialized=true;
      FileWrite(logfile,"manifest",Digest(marker));
      FileFlush(logfile);
   }
   if(step>6) { Mark("complete"); finished_at=GetTickCount64(); return; }
   if(now<retry_at) return;
   string body=Body(step);
   if(body=="") { StopTest("invalid_row"); return; }
   bool ack=Exchange(body,(int)(now-started),++attempt);
   if(!ack) {
      if(phase==2 && step==4) { StopTest("interrupted"); return; }
      if(attempt>=5) { StopTest("retry_limit"); return; }
      retry_at=GetTickCount64()+(ulong)(1000<<(attempt-1));
      return;
   }
   if(phase==2 && step>=4) { StopTest("unexpected_ack"); return; }
   if(!ConfirmRow(Root,step)) { StopTest("rename_error"); return; }
   Mark("ack",step);
   step++;
   attempt=0;
}

void OnDeinit(const int reason) {
   EventKillTimer();
   CloseTrace();
   if(logfile!=INVALID_HANDLE) FileClose(logfile);
}
