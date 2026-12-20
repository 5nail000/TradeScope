// WARM-04. Three diagnostic charts in the same isolated portable B.
// A controlled pause is injected into this test only, never into a trading EA.
#define WARM_REPLAY
#define OnTimer ControlTimer
#include "TradeScopeAgent.mq5"
#undef OnTimer

input int Role=0; // 0 shared, 1 EURUSD only, 2 GBPUSD only
ulong opened=0,origin[2],due[2];
bool needed[2],paused=false;

bool AllowedReplay() {
   return Demo() && !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)
          && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)
          && _Symbol=="EURUSD" && SecondSymbol=="GBPUSD";
}

bool SetupIsolation() {
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   account=AccountInfoInteger(ACCOUNT_LOGIN);
   if(!AllowedReplay() || Role<0 || Role>2) { ExpertRemove(); return false; }
   first=1797624670077;
   last=first+299999;
   ArrayInitialize(cursor,first-1);
   ArrayInitialize(due,0);
   needed[0]=Role!=2; needed[1]=Role!=1;
   string name="TradeScopeLab\\iso_"+(string)Role+"_"+(string)GetTickCount64()+".tsv";
   outfile=FileOpen(name,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
   if(outfile==INVALID_HANDLE) { ExpertRemove(); return false; }
   opened=GetMicrosecondCount();
   FileWrite(outfile,"isolation",Role,GetTickCount64(),TerminalInfoInteger(TERMINAL_BUILD),first,last);
   FileFlush(outfile);
   return true;
}

void ReadSymbol(int i) {
   if(!needed[i] || reference_done[i]) return;
   ulong now=GetMicrosecondCount();
   if(!warmed[i]) {
      if(now<retry_after[i]) return;
      if(i==1 && now-opened<10000000) return;
      if(i==1 && !paused) {
         paused=true;
         ulong a=GetTickCount64();
         Sleep(4000);
         FileWrite(outfile,"pause",a,GetTickCount64());
         if(IsStopped() || !AllowedReplay()) return;
      }
      MqlTick sample[];
      ResetLastError();
      ulong t=GetMicrosecondCount();
      int n=CopyTicksRange(symbols[i],sample,COPY_TICKS_ALL,(ulong)first,(ulong)last);
      int err=GetLastError();
      ulong end=GetMicrosecondCount();
      FileWrite(outfile,"prepare",i,n,err,end-t,GetTickCount64());
      if(n<=0 || err!=0) { retry_after[i]=end+1000000; return; }
      warmed[i]=true;
      origin[i]=end;
      FileFlush(outfile);
      return;
   }
   long until=first+(long)((now-origin[i])/200);
   if(until>last) until=last;
   if(cursor[2*i]<until) {
      ulong clock_ms=GetTickCount64();
      if(ReadWindow(i,0,until)) FileWrite(outfile,"sample",i,clock_ms,until);
   }
   if(now>=due[i] || until==last) {
      due[i]=now+1000000;
      ReadWindow(i,1,until);
   }
   if(cursor[2*i]==last && cursor[2*i+1]==last)
      reference_done[i]=ReadWindow(i,2,last);
}

void OnTimer() {
   ulong now=GetMicrosecondCount();
   if(now-started>120000000) { ExpertRemove(); return; }
   if(outfile==INVALID_HANDLE && !SetupIsolation()) return;
   if(!AllowedReplay()) { ExpertRemove(); return; }
   Drain();
   calls++;
   if(TerminalInfoInteger(TERMINAL_CONNECTED)) {
      ReadSymbol(0);
      if(!AllowedReplay()) { ExpertRemove(); return; }
      ReadSymbol(1);
   }
   ulong elapsed=GetMicrosecondCount()-now;
   if(elapsed>max_timer) max_timer=elapsed;
   if(calls%40==1) FileFlush(outfile);
   if((!needed[0] || reference_done[0]) && (!needed[1] || reference_done[1])) {
      finished=true;
      ExpertRemove();
   }
}
