#property strict
#property version "1.00"
#property description "QUEUE-01. Read MQ-01 history on the isolated demo B only."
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
      StringLen(Session)!=18 || StringFind(Session,"LagAudit")!=0 ||
      StringFind(Session,"\\")>=0 || StringFind(Session,"/")>=0 ||
      FileIsExist("TradeScopeLagAudit\\"+Session+".tsv")) return INIT_FAILED;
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
      file=FileOpen("TradeScopeLagAudit\\"+Session+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
      if(file==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(file,"start",Session,TerminalInfoInteger(TERMINAL_BUILD));
   }
   if(!Safe() || AccountInfoInteger(ACCOUNT_LOGIN)!=login) { ExpertRemove(); return; }
   if(now<resume) return;
   resume=now+2000000;
   ResetLastError();
   bool ok=HistorySelect(D'2026.12.18 00:00:00',D'2026.12.18 23:59:59');
   int err=GetLastError(),orders=0,deals=0;
   n++;
   if(ok && err==0) {
      for(int j=0;j<HistoryOrdersTotal();j++) {
         ulong id=HistoryOrderGetTicket(j);
         if(!id || HistoryOrderGetInteger(id,ORDER_MAGIC)!=5870052026) continue;
         FileWrite(file,"order",n,id,HistoryOrderGetString(id,ORDER_SYMBOL),
                   EnumToString((ENUM_ORDER_TYPE)HistoryOrderGetInteger(id,ORDER_TYPE)),
                   EnumToString((ENUM_ORDER_STATE)HistoryOrderGetInteger(id,ORDER_STATE)));
         orders++;
      }
      for(int j=0;j<HistoryDealsTotal();j++) {
         ulong id=HistoryDealGetTicket(j);
         if(!id || HistoryDealGetInteger(id,DEAL_MAGIC)!=5870052026) continue;
         FileWrite(file,"deal",n,id,HistoryDealGetInteger(id,DEAL_ORDER),
                   HistoryDealGetString(id,DEAL_SYMBOL),EnumToString((ENUM_DEAL_TYPE)HistoryDealGetInteger(id,DEAL_TYPE)));
         deals++;
      }
   }
   FileWrite(file,"check",n,ok,err,orders,deals);
   FileFlush(file);
   if(n>=2 && ((orders>=36 && deals>=24) || n>=5)) ExpertRemove();
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(file==INVALID_HANDLE) return;
   FileWrite(file,"stop",n,reason);
   FileClose(file);
   if(n>=2) {
      int done=FileOpen("TradeScopeLagAudit\\"+Session+".done",FILE_WRITE|FILE_TXT|FILE_ANSI);
      if(done!=INVALID_HANDLE) { FileWrite(done,n); FileClose(done); }
   }
}
