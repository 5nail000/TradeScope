#property strict
#property version "1.02"
#property description "POC-003: passive five-minute experiment, isolated investor demo B only."
#include "RecordDigest.mqh"

input string Session="";
input string Trial="Survey";
input int Role=0;
input int Phase=0;
input long First=0;
input string Pair0="EURUSD";
input string Pair1="GBPUSD";
long account=0;
ulong created=0,started=0;
int logFile=INVALID_HANDLE;
string folder,symbol,watch;
string candidates[];
long initial[];
bool Safe() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
      (account==0 || AccountInfoInteger(ACCOUNT_LOGIN)==account) &&
      AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
      AccountInfoInteger(ACCOUNT_MARGIN_MODE)==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING &&
      AccountInfoString(ACCOUNT_CURRENCY)=="USD" &&
      AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
      !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}
string Watch() {
   string names="";
   for(int i=0;i<SymbolsTotal(true);i++) names+=SymbolName(i,true)+";";
   return Digest(names);
}
int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B" || _Symbol!="EURUSD" ||
      StringLen(Session)!=18 || StringFind(Session,"Tick")!=0 ||
      (string)StringToInteger(StringSubstr(Session,4))!=StringSubstr(Session,4) ||
      Role<0 || Role>2 || Phase<0 || Phase>1 || Pair0==Pair1) return INIT_FAILED;
   folder="TradeScopeTicks\\"+Session+"\\";
   symbol=Role==0?Pair0:(Role==1?Pair1:"TS_MISSING_56439");
   created=GetMicrosecondCount();
   return EventSetMillisecondTimer(50) ? INIT_SUCCEEDED : INIT_FAILED;
}
void Finish(string status) {
   EventKillTimer();
   if(logFile!=INVALID_HANDLE) {
      string after=Watch();
      if(after!=watch || watch=="") status="watch_changed";
      FileWrite(logFile,"stop",status,after,GetMicrosecondCount()-started);
      FileClose(logFile);
      logFile=INVALID_HANDLE;
      int done=FileOpen(folder+(string)Phase+"_"+(string)Role+".done",FILE_WRITE|FILE_TXT|FILE_ANSI);
      if(done!=INVALID_HANDLE) { FileWrite(done,status); FileClose(done); }
   }
   ExpertRemove();
}
void Survey(bool end) {
   if(!end) {
      int n=SymbolsTotal(true);
      ArrayResize(candidates,n); ArrayResize(initial,n);
      for(int i=0;i<n;i++) candidates[i]=SymbolName(i,true);
   }
   for(int i=0;i<ArraySize(candidates);i++) {
      MqlTick t={};
      string name=candidates[i];
      if(!SymbolInfoTick(name,t)) continue;
      if(!end) initial[i]=t.time_msc;
      else if(t.time_msc>initial[i] || name=="EURUSD" || name=="GBPUSD" ||
              StringFind(name,"BTC")>=0 || StringFind(name,"LTC")>=0)
         FileWrite(logFile,"survey",name,initial[i],t.time_msc,t.bid>0 && t.ask>=t.bid,
                   SymbolIsSynchronized(name));
   }
}
#include "TickJournal.mqh"

ulong retryAt=0,checkAt=0,due[2];
long cut=0,simulated=0,atStart=0;
int errors=0;
bool warmed=false;
int attempt=0;
// Exercise the exact merge code on a previously empty millisecond and a flags-only edit.
bool FixtureChecks() {
   TickStream probe;
   probe.Reset(1);
   if(!probe.Apply(1,3,"-",false) || !probe.Apply(2,4,"2,1,2,0,6,0,0",false) ||
      probe.Frontier()!=1) return false;
   probe.Reset(1);
   if(!probe.Apply(1,3,"2,1,2,0,6,0,0",false) ||
      !probe.Apply(1,4,"2,1,2,0,2,0,0",false) || probe.Frontier()!=1) return false;
   // Synthetic journal only. Leave an uncommitted tail and roll it back before the restart.
   if(!DatabaseTransactionBegin(db)) return false;
   bool written=DatabaseExecute(db,"INSERT INTO pages VALUES("+(string)(serial+1)+",'partial','bad')");
   return DatabaseTransactionRollback(db) && written;
}
string EncodeTicks(MqlTick &ticks[],int n,long lo,long hi) {
   if(n==0) return "-";
   string body="";
   long prev=lo;
   for(int i=0;i<n;i++) {
      MqlTick t=ticks[i];
      if(t.time_msc<prev || t.time_msc>hi || t.bid<=0 || t.ask<t.bid ||
         !MathIsValidNumber(t.bid) || !MathIsValidNumber(t.ask) ||
         !MathIsValidNumber(t.last) || !MathIsValidNumber(t.volume_real)) return "";
      prev=t.time_msc;
      if(i) body+=";";
      body+=StringFormat("%I64d,%.17g,%.17g,%.17g,%u,%I64u,%.17g",
         t.time_msc,t.bid,t.ask,t.last,t.flags,t.volume,t.volume_real);
   }
   return body;
}
string Fixture(long lo,long hi) {
   long times[]={1,5000,7250,7250,7250,10000};
   double asks[]={100.02,97.00,100.10,100.10,100.50,98.80};
   double bids[]={100,99.75,100.40,100.40,100.10,100};
   MqlTick rows[];
   int n=0;
   for(int i=0;i<6;i++) {
      if(times[i]<lo || times[i]>hi || (Role==0 && Phase==0 && i==4)) continue;
      ArrayResize(rows,n+1);
      MqlTick t={};
      t.time_msc=times[i]; t.flags=6;
      t.ask=Role==0?asks[i]:bids[i]+0.02;
      t.bid=Role==0?t.ask-0.02:bids[i];
      rows[n++]=t;
   }
   return EncodeTicks(rows,n,lo,hi);
}
// Return 0 for an incomplete request. No page or checkpoint is written on this path.
int Capture(int mode,long lo,long hi,bool reference,long latest) {
   MqlTick ticks[];
   string body="";
   int n=0,err=0;
   bool sync=true;
   ulong start=GetMicrosecondCount();
   if(Trial=="Fixture") {
      body=Fixture(lo,hi);
      string tmp[];
      n=body=="-"?0:StringSplit(body,';',tmp);
   } else {
      ResetLastError();
      n=CopyTicksRange(symbol,ticks,COPY_TICKS_ALL,(ulong)lo,(ulong)hi);
      err=GetLastError();
      sync=SymbolIsSynchronized(symbol);
      if(n>=0 && n<=100000 && err==0 && sync) body=EncodeTicks(ticks,n,lo,hi);
   }
   ulong duration=GetMicrosecondCount()-start;
   if(!Safe()) return -2;
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) {
      FileWrite(logFile,"disconnected",serial,mode,lo,hi);
      return 0;
   }
   bool accepted=body!="" && (!reference || n>0);
   if(accepted && !Append(mode,lo,hi,body,reference)) return -1;
   if(!FileWrite(logFile,"page",serial,mode,lo,hi,n,err,sync,duration,latest-hi,
                 reference,accepted,streams[mode].Frontier(),GetMicrosecondCount()-start)) return -1;
   return accepted?1:0;
}
void Collect(ulong now) {
   if(now<retryAt) return;
   if(Role==2) {
      Finish(SymbolInfoInteger(symbol,SYMBOL_SELECT)?"unexpected_symbol":"unavailable");
      return;
   }
   if((Trial!="Live" && Trial!="Archive" && Trial!="Fixture") || First<1 ||
      (Trial=="Fixture" && First!=1)) { Finish("invalid"); return; }
   if(now-started>(ulong)(Trial=="Live"?370:89)*1000000) { Finish("timeout"); return; }
   MqlTick x={};
   if(Trial!="Fixture" && (!SymbolInfoInteger(symbol,SYMBOL_SELECT) ||
      !SymbolInfoTick(symbol,x) || x.time_msc<=0 || x.bid<=0 || x.ask<x.bid)) {
      retryAt=now+1000000; return;
   }
   if(!warmed) {
      if(Trial!="Fixture") {
         double point=SymbolInfoDouble(symbol,SYMBOL_POINT);
         if(point<=0) { Finish("bad_point"); return; }
         FileWrite(logFile,"point",StringFormat("%.17g",point));
         long end=Trial=="Live"?x.time_msc:First+299999;
         MqlTick sample[];
         ResetLastError();
         ulong before=GetMicrosecondCount();
         int n=CopyTicksRange(symbol,sample,COPY_TICKS_ALL,(ulong)(end-299999),(ulong)end);
         int err=GetLastError();
         bool sync=SymbolIsSynchronized(symbol);
         FileWrite(logFile,"warm",end,n,err,sync,GetMicrosecondCount()-before);
         FileFlush(logFile);
         if(!Safe()) { Finish("unsafe"); return; }
         if(n<=0 || err!=0 || !sync) { retryAt=GetMicrosecondCount()+2000000; return; }
      }
      if(!OpenJournal(First,attempt>0)) {
         FileWrite(logFile,"journal_error",GetLastError(),serial);
         Finish("journal_error"); return;
      }
      cut=Phase==1?last:first+(Trial=="Fixture"?7249:149999);
      simulated=MathMax(streams[0].through,streams[1].through);
      atStart=x.time_msc;
      FileWrite(logFile,"resume",serial,first,last,streams[0].through,streams[1].through,
                streams[0].Frontier(),streams[1].Frontier());
      FileFlush(logFile);
      warmed=true;
      return;
   }
   bool end=streams[0].through>=cut && streams[1].through>=cut;
   if(end && Phase==0) {
      if(Trial=="Fixture") {
         if(!FixtureChecks()) { Finish("fixture_error"); return; }
         FileWrite(logFile,"fixture_checks","empty","flags","rollback",serial);
      }
      Finish("paused"); return;
   }
   if(end && streams[0].checks>=2 && streams[1].checks>=2) {
      bool conflict=false;
      for(int m=0;m<2;m++) {
         FileWrite(logFile,"result",m,streams[m].size,streams[m].through,
                   streams[m].Frontier(),streams[m].disputed,streams[m].checks);
         if(streams[m].disputed!=0) conflict=true;
      }
      Finish(conflict?"conflict":"complete"); return;
   }
   if(end && checkAt==0) { checkAt=now+2000000; return; }
   if(end && now<checkAt) return;
   if(!end && Trial!="Live") simulated=MathMin(cut,simulated+250);
   if(Trial=="Live" && x.time_msc<=atStart && !end) return;
   long latest=Trial=="Live"?x.time_msc-1:simulated;
   for(int m=0;m<2;m++) {
      if(end && streams[m].checks>=2) continue;
      long prev=streams[m].through;
      long hi=end?last:MathMin(latest,cut);
      if(!end) {
         if(Trial=="Live") {
            if(now<due[m]) continue;
            due[m]=now+(ulong)(m==0?250000:1000000);
         } else if(m==1 && (simulated-first+1)%1000!=0 && hi<cut) continue;
         if(hi<=prev) continue;
      }
      long lo=end?first:MathMax(first,prev-2000);
      int r=Capture(m,lo,hi,end,latest);
      if(r==-2) { Finish("unsafe"); return; }
      if(r<0) { Finish("write_error"); return; }
      if(r==0) {
         if(++errors>=10) { Finish("incomplete"); return; }
         retryAt=now+500000;
      }
   }
   if((serial%25)==1 || attempt>0) FileFlush(logFile);
   if(end) checkAt=GetMicrosecondCount()+2000000;
}
void OnTimer() {
   ulong now=GetMicrosecondCount();
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) {
      if(now-created>30000000) Finish("offline");
      return;
   }
   created=now;
   if(!Safe()) { Finish("unsafe"); return; }
   if(logFile==INVALID_HANDLE) {
      account=AccountInfoInteger(ACCOUNT_LOGIN);
      string base=folder+(string)Phase+"_"+(string)Role;
      if(FileIsExist(base+".done")) { ExpertRemove(); return; }
      string path=base+".tsv";
      // Reopen an unfinished phase without overwriting its diagnostic evidence.
      while(FileIsExist(path)) {
         if(Trial=="Survey" || ++attempt>32) { ExpertRemove(); return; }
         path=base+".retry"+(string)attempt+".tsv";
      }
      logFile=FileOpen(path,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
      if(logFile==INVALID_HANDLE) { ExpertRemove(); return; }
      started=now;
      watch=Watch();
      FileWrite(logFile,"start",Session,Trial,Phase,Role,symbol,TerminalInfoInteger(TERMINAL_BUILD),watch);
      FileFlush(logFile);
      if(Trial=="Survey") Survey(false);
   }
   if(Trial=="Survey") {
      if(now-started>=12000000) { Survey(true); Finish("survey"); }
      return;
   }
   Collect(now);
}
void OnDeinit(const int reason) {
   CloseJournal();
   EventKillTimer();
   if(logFile!=INVALID_HANDLE) FileClose(logFile);
}
