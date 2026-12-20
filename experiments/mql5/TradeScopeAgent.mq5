#property strict
#property version "1.10"
#property description "TradeScopeAgent. Demo-only passive probe. Local files, no trade, DLL or web calls."

input string ExpectedServer = "MetaQuotes-Demo";
input string SecondSymbol = "GBPUSD";
input int RunSeconds = 1200;

struct Observation {
   ulong at,seq,order,deal,position,magic;
   int type,action;
   uint request_id,retcode;
   string symbol;
   double volume,price;
};
Observation events[2048];
ulong serial=0,overflow=0,max_handler=0,started=0,next_due=0;
long account=0,first=0,last=0;
int pending=0,outfile=INVALID_HANDLE;
string symbols[2];
long cursor[4];
int interval[2]={250,1000};
ulong calls=0,max_timer=0;
bool finished=false;
bool warmed[2],reference_done[2];
int warm_attempts[2],turn=0;
ulong retry_after[2],ready_at=0;
long warm_end[2];

// Keep warm-up separate from capture. Never advance the observation cursor here.
bool WarmStep(ulong now) {
   if(ready_at!=0) return true;
   for(int j=0;j<2;j++) {
      int i=(turn+j)%2;
      if(warmed[i] || now<retry_after[i]) continue;
      MqlTick sample[];
      long from=warm_end[i]-299999;
      ResetLastError();
      ulong begin=GetMicrosecondCount();
      int n=CopyTicksRange(symbols[i],sample,COPY_TICKS_ALL,(ulong)from,(ulong)warm_end[i]);
      int err=GetLastError();
      ulong elapsed=GetMicrosecondCount()-begin;
      warmed[i]=(n>0 && err==0);
      warm_attempts[i]++;
      turn=1-i;
      FileWrite(outfile,"warm",i,warm_attempts[i],from,warm_end[i],n,err,elapsed,warmed[i]);
      FileFlush(outfile);
      if(!warmed[i]) {
         int delay=warm_attempts[i]>=6 ? 30 : (1<<(warm_attempts[i]-1));
         retry_after[i]=GetMicrosecondCount()+(ulong)delay*1000000;
      }
      if(warmed[0] && warmed[1]) {
         ready_at=GetMicrosecondCount();
         FileWrite(outfile,"warm_ready",ready_at);
         FileFlush(outfile);
      }
      // Hand control back to the event queue before reading the other symbol.
      break;
   }
   return false;
}

bool Demo() {
   return AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && AccountInfoInteger(ACCOUNT_LOGIN)==account && account>0
      && AccountInfoString(ACCOUNT_SERVER)==ExpectedServer;
}

int OnInit() {
   if(MQLInfoInteger(MQL_TESTER) || RunSeconds<310 || RunSeconds>3600 || _Symbol==SecondSymbol)
      return INIT_PARAMETERS_INCORRECT;
   symbols[0]=_Symbol;
   symbols[1]=SecondSymbol;
#ifdef WARM_REPLAY
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(TerminalInfoInteger(TERMINAL_VPS) || TerminalInfoString(TERMINAL_PATH)!=path ||
      StringFind(path,"\\TradeScopeLab_load_")<0 || StringSubstr(path,StringLen(path)-2)!="\\B")
      return INIT_FAILED;
#endif
   ArrayInitialize(warmed,false);
   ArrayInitialize(reference_done,false);
   ArrayInitialize(warm_attempts,0);
   ArrayInitialize(retry_after,0);
   started=GetMicrosecondCount();
   return EventSetMillisecondTimer(250) ? INIT_SUCCEEDED : INIT_FAILED;
}

void OnTradeTransaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,
                        const MqlTradeResult &result) {
   ulong now=GetMicrosecondCount();
   if(outfile==INVALID_HANDLE || !Demo()) return;
   serial++;
   if(pending>=ArraySize(events)) { overflow++; return; }
   int i=pending++;
   events[i].seq=serial;
   events[i].at=now;
   events[i].type=(int)trans.type;
   bool req=trans.type==TRADE_TRANSACTION_REQUEST;
   events[i].action=req ? (int)request.action : -1;
   events[i].request_id=req ? result.request_id : 0;
   events[i].retcode=req ? result.retcode : 0;
   events[i].magic=req ? request.magic : 0;
   events[i].order=req ? result.order : trans.order;
   events[i].deal=req ? result.deal : trans.deal;
   events[i].position=req ? request.position : trans.position;
   events[i].symbol=req ? request.symbol : trans.symbol;
   events[i].volume=req ? request.volume : trans.volume;
   events[i].price=req ? request.price : trans.price;
   ulong elapsed=GetMicrosecondCount()-now;
   if(elapsed>max_handler) max_handler=elapsed;
}

void Drain() {
   for(int i=0;i<pending;i++)
      FileWrite(outfile,"event",events[i].seq,events[i].at,events[i].type,events[i].action,
                events[i].request_id,events[i].retcode,events[i].order,events[i].deal,
                events[i].position,events[i].magic,events[i].symbol,events[i].volume,events[i].price);
   pending=0;
}

// Never advance after partial history. Reread one closed boundary, preserving
// every occurrence in a millisecond, including identical quotes.
bool ReadWindow(int sym,int mode,long end) {
   bool reference=(mode==2);
   int idx=2*sym+mode;
   long prev=first-1;
   if(!reference) prev=cursor[idx];
   if(end<=prev) return true;
   long begin=(prev<first ? first : prev);
   MqlTick ticks[];
   ResetLastError();
   ulong t=GetMicrosecondCount();
   int n=CopyTicksRange(symbols[sym],ticks,COPY_TICKS_ALL,(ulong)begin,(ulong)end);
   int err=GetLastError();
   ulong us=GetMicrosecondCount()-t;
   int ms=0;
   if(!reference) ms=interval[mode];
   FileWrite(outfile,"window",sym,ms,begin,end,n,err,us);
   if(n<0 || err!=0) return false;
   for(int j=0;j<n;j++) {
      if(ticks[j].time_msc<=prev) continue;
      FileWrite(outfile,"tick",sym,ms,ticks[j].time_msc,ticks[j].bid,ticks[j].ask,
                ticks[j].last,ticks[j].flags,ticks[j].volume,ticks[j].volume_real);
   }
   if(!reference) cursor[idx]=end;
   return true;
}

bool Ready() {
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   account=AccountInfoInteger(ACCOUNT_LOGIN);
   if(!Demo()) { ExpertRemove(); return false; }
   long earliest=0;
   for(int i=0;i<2;i++) {
      MqlTick x;
      if(!SymbolInfoInteger(symbols[i],SYMBOL_SELECT) || !SymbolInfoTick(symbols[i],x)
         || x.time_msc<=0 || x.bid<=0 || x.ask<x.bid) return false;
      if(i==0 || x.time_msc<earliest) earliest=x.time_msc;
      warm_end[i]=x.time_msc;
   }
#ifdef WARM_REPLAY
   if(AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) || TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)
      || _Symbol!="EURUSD" || SecondSymbol!="GBPUSD") { ExpertRemove(); return false; }
   earliest=1797624670077;
   ArrayInitialize(warm_end,earliest+299999);
#endif
   first=earliest;
   last=first+300000-1;
   ArrayInitialize(cursor,first-1);
   string name="TradeScopeLab\\observer_"+(string)TimeLocal()+"_"+(string)GetTickCount64()+".tsv";
   StringReplace(name,":","-");
   outfile=FileOpen(name,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
   if(outfile==INVALID_HANDLE) { ExpertRemove(); return false; }
   FileWrite(outfile,"start",TerminalInfoInteger(TERMINAL_BUILD),AccountInfoInteger(ACCOUNT_TRADE_ALLOWED),
             TerminalInfoInteger(TERMINAL_TRADE_ALLOWED),TerminalInfoInteger(TERMINAL_VPS),
             symbols[0],symbols[1],first,last,PositionsTotal(),OrdersTotal());
   ResetLastError();
   long selected=SymbolInfoInteger("TS_MISSING_56439",SYMBOL_SELECT);
   int ec=GetLastError();
   FileWrite(outfile,"absent",selected,ec);
   Print("TradeScopeAgent demo started");
   FileFlush(outfile);
   return true;
}

void OnTimer() {
   ulong t=GetMicrosecondCount();
   if(t-started>=(ulong)RunSeconds*1000000) { ExpertRemove(); return; }
   if(outfile==INVALID_HANDLE && !Ready()) return;
   if(!Demo()) { ExpertRemove(); return; }
   Drain();
   calls++;
   bool slow=t>=next_due;
   if(slow) next_due=t+1000000;
   if(!finished && TerminalInfoInteger(TERMINAL_CONNECTED) && WarmStep(t)) {
      for(int i=0;i<2;i++) {
#ifdef WARM_REPLAY
         long end=first+(long)((t-ready_at)/200);
#else
         MqlTick x;
         if(!SymbolInfoTick(symbols[i],x)) continue;
         long end=x.time_msc-1;
#endif
         if(end>last) end=last;
         ReadWindow(i,0,end);
         if(slow) ReadWindow(i,1,end);
      }
      if(cursor[0]==last && cursor[1]==last && cursor[2]==last && cursor[3]==last) {
         for(int s=0;s<2;s++)
            if(!reference_done[s]) reference_done[s]=ReadWindow(s,2,last);
         finished=reference_done[0] && reference_done[1];
         FileWrite(outfile,"reference",reference_done[0],reference_done[1]);
         if(finished) Print("TradeScope reference written");
      }
   }
   if((calls%40)==1) {
      FileWrite(outfile,"health",t,TimeCurrent(),TimeGMT(),TerminalInfoInteger(TERMINAL_CONNECTED),
                TerminalInfoInteger(TERMINAL_PING_LAST),MQLInfoInteger(MQL_MEMORY_USED),
                serial,overflow,max_handler,max_timer,calls,SymbolIsSynchronized(symbols[0]),
                SymbolIsSynchronized(symbols[1]));
      FileFlush(outfile);
   }
   ulong elapsed=GetMicrosecondCount()-t;
   if(elapsed>max_timer) max_timer=elapsed;
#ifdef WARM_REPLAY
   if(finished && Demo() && !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)
      && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)) {
      EventKillTimer();
      TerminalClose(0);
   }
#endif
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(outfile==INVALID_HANDLE) return;
   Drain();
   FileWrite(outfile,"stop",reason,serial,overflow,max_handler,max_timer,calls,finished);
   FileClose(outfile);
}
