// WARM-03. Isolated replay only. Keep the WARM-01 implementation and guards intact.
#define WARM_REPLAY
#define OnTimer ControlTimer
#include "TradeScopeAgent.mq5"
#undef OnTimer

// -1 disables fault injection. Delay starts when the log opens.
input int HoldSymbol=1;
input int HoldSeconds=15;

ulong epoch=0,origin[2],slow_due[2];
bool stream_started[2];

bool Eligible() {
   return Demo() && !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)
          && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)
          && _Symbol=="EURUSD" && SecondSymbol=="GBPUSD";
}

bool OpenReplay() {
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   account=AccountInfoInteger(ACCOUNT_LOGIN);
   if(!Eligible() || HoldSymbol < -1 || HoldSymbol > 1 || HoldSeconds<0
      || HoldSeconds>RunSeconds) {
      ExpertRemove();
      return false;
   }
   first=1797624670077;
   last=first+299999;
   ArrayInitialize(cursor,first-1);
   ArrayInitialize(warm_end,last);
   ArrayInitialize(stream_started,false);
   ArrayInitialize(slow_due,0);
   string name="TradeScopeLab\\independent_"+(string)GetTickCount64()+".tsv";
   outfile=FileOpen(name,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
   if(outfile==INVALID_HANDLE) { ExpertRemove(); return false; }
   epoch=GetMicrosecondCount();
   FileWrite(outfile,"start",TerminalInfoInteger(TERMINAL_BUILD),false,false,false,
             symbols[0],symbols[1],first,last,PositionsTotal(),OrdersTotal());
   FileWrite(outfile,"independent",1,HoldSymbol,HoldSeconds);
   FileFlush(outfile);
   return true;
}

void WarmOne() {
   ulong now=GetMicrosecondCount();
   for(int offset=0;offset<2;offset++) {
      int i=(turn+offset)%2;
      if(warmed[i] || now<retry_after[i]) continue;
      turn=1-i;
      MqlTick sample[];
      MqlTick latest;
      int count=0,err=0;
      string reason="history";
      ResetLastError();
      if(i==HoldSymbol && now-epoch<(ulong)HoldSeconds*1000000) reason="held";
      else if(!SymbolInfoInteger(symbols[i],SYMBOL_SELECT)) reason="unselected";
      else if(!SymbolInfoTick(symbols[i],latest) || latest.time_msc<=0 ||
              latest.bid<=0 || latest.ask<latest.bid) reason="quote";
      else {
         ResetLastError();
         count=CopyTicksRange(symbols[i],sample,COPY_TICKS_ALL,(ulong)first,(ulong)last);
      }
      err=GetLastError();
      ulong done=GetMicrosecondCount();
      warmed[i]=(count>0 && err==0);
      warm_attempts[i]++;
      FileWrite(outfile,"warm",i,warm_attempts[i],first,last,count,err,done-now,warmed[i],reason,done-epoch);
      if(warmed[i]) {
         origin[i]=done;
         FileWrite(outfile,"symbol_ready",i,done-epoch);
      } else {
         int wait_s=warm_attempts[i]>=6 ? 30 : (1<<(warm_attempts[i]-1));
         retry_after[i]=done+(ulong)wait_s*1000000;
      }
      FileFlush(outfile);
      return;
   }
}

void Capture(int i) {
   if(!warmed[i] || reference_done[i]) return;
   ulong now=GetMicrosecondCount();
   long end=first+(long)((now-origin[i])/200);
   if(end>last) end=last;
   if(!stream_started[i]) {
      FileWrite(outfile,"capture_start",i,now-epoch,serial,overflow);
      stream_started[i]=true;
   }
   ReadWindow(i,0,end);
   if(now>=slow_due[i] || end==last) {
      slow_due[i]=now+1000000;
      ReadWindow(i,1,end);
   }
   if(cursor[2*i]==last && cursor[2*i+1]==last) {
      reference_done[i]=ReadWindow(i,2,last);
      if(reference_done[i]) {
         FileWrite(outfile,"capture_end",i,GetMicrosecondCount()-epoch);
         FileFlush(outfile);
      }
   }
}

void OnTimer() {
   ulong t=GetMicrosecondCount();
   if(t-started>=(ulong)RunSeconds*1000000) { ExpertRemove(); return; }
   if(outfile==INVALID_HANDLE && !OpenReplay()) return;
   if(!Eligible()) { ExpertRemove(); return; }
   Drain();
   calls++;
   if(TerminalInfoInteger(TERMINAL_CONNECTED)) {
      // Service ready instruments before spending time in another synchronous call.
      for(int i=0;i<2;i++) Capture(i);
      if(!Eligible()) { ExpertRemove(); return; }
      WarmOne();
   }
   ulong elapsed=GetMicrosecondCount()-t;
   if(elapsed>max_timer) max_timer=elapsed;
   if(calls%40==1) {
      FileWrite(outfile,"health",t,TimeCurrent(),TimeGMT(),TerminalInfoInteger(TERMINAL_CONNECTED),
                TerminalInfoInteger(TERMINAL_PING_LAST),MQLInfoInteger(MQL_MEMORY_USED),
                serial,overflow,max_handler,max_timer,calls,warmed[0],warmed[1]);
      FileFlush(outfile);
   }
   if(reference_done[0] && reference_done[1]) {
      finished=true;
      FileWrite(outfile,"reference",true,true);
      ExpertRemove();
   }
}
