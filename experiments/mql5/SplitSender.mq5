#define SPLIT_LAB
#include "Spool.mqh"
#define SPLIT_SENDER
#include "LocalExchange.mqh"

int next_id=1;
bool committed=false;

string Scenario(int id) {
   if(id==901) return "heartbeat";
   switch((id-1)%300) {
      case 19: return "delay200";
      case 29: return "delay2000";
      case 44: return "busy";
      case 54: return "lost";
      case 64: return "wrong";
      case 99: return "offline";
   }
   return "sample";
}

// Only validated decimal counters from this isolated run can enter the HTTP body.
string ReadFrame(string path) {
   string counter;
   if(!CounterRow(ReadText(path,40),next_id,counter)) return "";
   return Scenario(next_id)+":"+(string)next_id+":"+counter;
}

int SendNext(string folder,int elapsed,int &errors) {
   ulong now=GetTickCount64();
   if(next_id>901 || now<retry_at) return 0;
   string path=PendingName(folder,next_id);
   if(pending_body=="") {
      if(!FileIsExist(path)) return 0;
      pending_body=ReadFrame(path);
      if(pending_body=="") { errors++; retry_at=now+1000; return 0; }
      attempt=0;
   }
   if(!committed) committed=Exchange(pending_body,elapsed,++attempt);
   if(!committed) {
      int seconds=attempt>=6 ? 30 : (1<<(attempt-1));
      retry_at=GetTickCount64()+(ulong)seconds*1000;
      return 0;
   }
   // Keep the acknowledged file as evidence for offline reconciliation.
   if(!ConfirmRow(folder,next_id)) {
      errors++;
      retry_at=GetTickCount64()+1000;
      return 0;
   }
   next_id++;
   committed=false;
   pending_body="";
   retry_at=0;
   return 1;
}

#include "LoadProbe.mq5"
