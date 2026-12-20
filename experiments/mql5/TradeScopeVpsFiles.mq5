#property strict
#property version "1.00"
#property description "MetaQuotes-Demo VPS only. Offline file retention probe."
#include "Spool.mqh"
#include "RecordDigest.mqh"

const string Root="TradeScopeQueue01\\";
ulong opened=0;
string run="";

bool Allowed() {
   return TerminalInfoInteger(TERMINAL_VPS) && !MQLInfoInteger(MQL_TESTER)
      && TerminalInfoInteger(TERMINAL_CONNECTED) && AccountInfoInteger(ACCOUNT_LOGIN)>0
      && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo";
}

string Slot(int number) {
   return Root+(string)number+"\\";
}

string Record(string marker,int id) {
   return marker+":"+(string)id+":"+(string)(id*10);
}

// Each bit corresponds to a verified file, bit zero is the manifest.
int Inspect(int number,string phase) {
   string dir=Slot(number);
   string path=dir+"marker.txt";
   string marker=Unseal(ReadText(path));
   bool exists=FileIsExist(path) || FileIsExist(dir+"stage.tmp");
   bool valid=StringFind(marker,"TSQ1:")==0;
   int mask=valid ? 1 : 0;
   bool extra=FileIsExist(dir+"stage.tmp");
   string combined=marker;
   for(int i=1;i<=6;i++) {
      string ok=ConfirmedName(dir,i),todo=PendingName(dir,i);
      bool a=FileIsExist(ok),b=FileIsExist(todo);
      if(a || b) exists=true;
      if((i<=3 && b) || (i>3 && a)) extra=true;
      string body=Unseal(ReadText(i<=3 ? ok : todo));
      if(valid && body==Record(marker,i)) mask|=(1<<i);
      combined+=";"+body;
   }
   string state=!exists ? "empty" : (mask==127 && !extra ? "intact" : "damaged");
   string hash=(state=="intact" ? Digest(combined) : "-");
   PrintFormat("TSQ1|%s|%s|%d|%s|%d|%s|%d|%d",run,phase,number,state,mask,hash,
               (int)TerminalInfoInteger(TERMINAL_BUILD),(int)TerminalInfoInteger(TERMINAL_VPS));
   return !exists ? 0 : (state=="intact" && StringLen(hash)==64 ? 1 : -1);
}

int OnInit() {
   if(MQLInfoInteger(MQL_TESTER)) return INIT_FAILED;
   if(!TerminalInfoInteger(TERMINAL_VPS)) {
      Print("TradeScopeVpsFiles local standby");
      return INIT_SUCCEEDED;
   }
   opened=GetTickCount64();
   return EventSetTimer(1) ? INIT_SUCCEEDED : INIT_FAILED;
}

void OnTimer() {
   if(!Allowed()) {
      if(GetTickCount64()-opened>90000) EventKillTimer();
      return;
   }
   EventKillTimer();
   run=(string)(long)TimeGMT()+"-"+(string)GetTickCount64();
   int target=0;
   bool damaged=false;
   // Inspect ALL slots first. An empty disk cannot validate a previous run.
   for(int i=1;i<=3;i++) {
      int status=Inspect(i,"before");
      if(status<0) damaged=true;
      if(status==0 && !target) target=i;
   }
   if(damaged || !target || !Allowed()) return;
   string dir=Slot(target),marker="TSQ1:"+run;
   bool ok=PublishText(dir,dir+"marker.txt",Seal(marker));
   for(int i=1;i<=6 && ok;i++) {
      ok=PublishRow(dir,i,Seal(Record(marker,i)));
      if(ok && i<=3) ok=ConfirmRow(dir,i);
   }
   Inspect(target,"seed");
}

void OnDeinit(const int reason) {
   EventKillTimer();
}
