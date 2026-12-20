#property strict
#property version "1.00"
#property description "TradeScope lab. MetaQuotes-Demo only. Passive VPS journal probe."

const ulong PeriodMs=15000;
const ulong DurationMs=120000;
ulong initialized=0,started=0,last=0,max_gap=0,seq=0;
ulong calls=0,ticks=0,transactions=0,requests=0,fills=0;
long account=0;
string run="";
bool active=false;

bool Demo() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0
      && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo";
}

int OnInit() {
   if(MQLInfoInteger(MQL_TESTER)) return INIT_FAILED;
   if(!TerminalInfoInteger(TERMINAL_VPS)) {
      Print("TradeScopeVpsProbe local standby, no data collection");
      return INIT_SUCCEEDED;
   }
   initialized=GetTickCount64();
   return EventSetTimer(1) ? INIT_SUCCEEDED : INIT_FAILED;
}

void OnTick() {
   if(active) ticks++;
}

void OnTradeTransaction(const MqlTradeTransaction &tx,const MqlTradeRequest &rq,
                        const MqlTradeResult &result) {
   if(!active) return;
   transactions++;
   if(tx.type==TRADE_TRANSACTION_REQUEST) requests++;
   if(tx.type==TRADE_TRANSACTION_DEAL_ADD) fills++;
}

void Emit(string kind,ulong now) {
   MqlTick quote;
   bool has_quote=SymbolInfoTick(_Symbol,quote) && quote.time_msc>0;
   PrintFormat("TSVPS1|%s|%I64u|%s|%d|%d|%I64u|%d|%d|%I64u|%I64u|%I64u|%I64u|%I64u|%I64u|%d",
               run,seq,kind,(int)TerminalInfoInteger(TERMINAL_BUILD),
               (int)TerminalInfoInteger(TERMINAL_VPS),now-started,
               (int)TerminalInfoInteger(TERMINAL_CONNECTED),(int)has_quote,
               calls,max_gap,ticks,transactions,requests,fills,(int)MQLInfoInteger(MQL_MEMORY_USED));
   seq++;
}

void OnTimer() {
   ulong now=GetTickCount64();
   if(!active) {
      if(now-initialized>90000) {
         EventKillTimer();
         Print("TradeScopeVpsProbe stopped before demo connection");
         return;
      }
      if(!TerminalInfoInteger(TERMINAL_CONNECTED) || !Demo()) return;
      account=AccountInfoInteger(ACCOUNT_LOGIN);
      run=(string)(long)TimeGMT()+"-"+(string)now;
      started=now;
      last=now;
      active=true;
      Emit("start",now);
      return;
   }
   if(!Demo() || AccountInfoInteger(ACCOUNT_LOGIN)!=account) {
      active=false;
      EventKillTimer();
      Print("TradeScopeVpsProbe stopped after account change");
      return;
   }
   ulong gap=now-last;
   last=now;
   if(gap>max_gap) max_gap=gap;
   calls++;
   if(now-started>=DurationMs) {
      Emit("end",now);
      active=false;
      EventKillTimer();
   } else if(now-started>=seq*PeriodMs) {
      Emit("pulse",now);
   }
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(active && Demo() && AccountInfoInteger(ACCOUNT_LOGIN)==account)
      Emit("stop",GetTickCount64());
   active=false;
}
