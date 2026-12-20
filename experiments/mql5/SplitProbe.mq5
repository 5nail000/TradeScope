#define SPLIT_LAB
#include "Spool.mqh"
#define SPLIT_COLLECTOR
// One 15-minute replay. Publish a bounded sequence, never wait for the sender.
int published=0,running_ticks=0;
bool Publish(string folder,int elapsed,int count) {
   running_ticks+=count;
   int id=published+1;
   if(id>901 || elapsed<(id==901 ? 900000 : id*1000-350)) return true;
   string row=(string)id+":"+(string)elapsed+":"+(string)running_ticks;
   if(!PublishRow(folder,id,row)) return false;
   published=id;
   return true;
}

#include "LoadProbe.mq5"
