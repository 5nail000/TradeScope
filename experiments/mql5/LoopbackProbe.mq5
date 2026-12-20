#define LOCAL_HTTP_LAB
#include "LocalExchange.mqh"
int sequence=0,total_ticks=0,next_slot=0,fault=0;

void SendSummary(int t,int count) {
   total_ticks+=count;
   if(GetTickCount64()<retry_at) return;
   if(pending_body=="") {
      string mode="sample";
      if(t<900000) {
         if(t/1000<next_slot) return;
         next_slot=t/1000+1;
      } else {
         string cases[]={"final","delay200","delay2000","busy","lost","wrong","offline","heartbeat"};
         if(fault>=ArraySize(cases)) return;
         mode=cases[fault++];
      }
      pending_body=mode+":"+(string)(++sequence)+":"+(string)total_ticks;
      attempt=0;
   }
   if(Exchange(pending_body,t,++attempt)) {
      pending_body="";
      retry_at=0;
   } else {
      int seconds=attempt>=6 ? 30 : (1<<(attempt-1));
      retry_at=GetTickCount64()+(ulong)seconds*1000;
   }
}

#include "LoadProbe.mq5"
