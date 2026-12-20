#property strict
#property version "1.00"
#property description "LAT-02. Passive property reads on the isolated demo B only."
input string Session="";
int file=INVALID_HANDLE, n=0;
long login=0;
ulong created=0, resume=0;

bool Safe() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
          !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) &&
          !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}

int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B" || _Symbol!="EURUSD" ||
      StringLen(Session)!=18 || StringFind(Session,"PingRead")!=0 ||
      StringFind(Session,"\\")>=0 || StringFind(Session,"/")>=0 ||
      FileIsExist("TradeScopePing\\"+Session+".tsv")) return INIT_FAILED;
   created=GetMicrosecondCount();
   return EventSetMillisecondTimer(250) ? INIT_SUCCEEDED : INIT_FAILED;
}

void OnTimer() {
   ulong now=GetMicrosecondCount();
   if(now-created>75000000) { ExpertRemove(); return; }
   bool connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   if(file==INVALID_HANDLE) {
      if(!connected) return;
      if(!Safe()) { ExpertRemove(); return; }
      login=AccountInfoInteger(ACCOUNT_LOGIN);
      file=FileOpen("TradeScopePing\\"+Session+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
      if(file==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(file,"start",Session,TerminalInfoInteger(TERMINAL_BUILD),250,100);
   }
   if(!Safe() || AccountInfoInteger(ACCOUNT_LOGIN)!=login) { ExpertRemove(); return; }
   if(now<resume) return;
   ResetLastError();
   ulong before=GetMicrosecondCount();
   long ping=TerminalInfoInteger(TERMINAL_PING_LAST);
   int err=GetLastError();
   ulong after=GetMicrosecondCount();
   FileWrite(file,"read",++n,before,after,connected,ping,err);
   if(n==50) {
      resume=after+2500000;
      FileWrite(file,"pause",after,resume);
   }
   FileFlush(file);
   if(n==100) ExpertRemove();
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(file==INVALID_HANDLE) return;
   FileWrite(file,"stop",n,reason);
   FileClose(file);
   if(n==100) {
      int done=FileOpen("TradeScopePing\\"+Session+".done",FILE_WRITE|FILE_TXT|FILE_ANSI);
      if(done!=INVALID_HANDLE) { FileWrite(done,n); FileClose(done); }
   }
}
