// WARM-14. Capture only the callback leading to a verdict. Flush outside the gate.
struct CostSample {
   string part,op;
   ulong start_us,duration_us,digest_us;
};
CostSample trace[64];
int used=0;
ulong baseUs=0;
string section="";

void CostBegin(string part,ulong origin) {
   if(part=="before") used=0;
   baseUs=origin;
   section=part;
}
void CostRecord(string op,ulong started,ulong digestUs=0) {
   if(section=="" || used>=ArraySize(trace)) return;
   ulong ended=GetMicrosecondCount();
   trace[used].part=section;
   trace[used].op=op;
   trace[used].start_us=started-baseUs;
   trace[used].duration_us=ended-started;
   trace[used].digest_us=digestUs;
   used++;
}
bool CostSave(string key) {
   string name=dir+"cost_"+key+".tsv";
   if(used<1 || used>=ArraySize(trace) || FileIsExist(name)) return false;
   int fd=FileOpen(name,FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
   if(fd==INVALID_HANDLE) return false;
   bool ok=true;
   for(int i=0;i<used && ok;i++)
      ok=FileWrite(fd,key,trace[i].part,trace[i].op,trace[i].start_us,
                   trace[i].duration_us,trace[i].digest_us)>0;
   FileClose(fd);
   return ok;
}
string WatchHash() {
   string names="";
   int count=SymbolsTotal(true);
   for(int i=0;i<count;i++) names+=SymbolName(i,true)+";";
   return count>0?Digest(names):"";
}
bool CostRole(string stage) {
   string watch=WatchHash();
   if(watch=="" || !Safe() || !TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   return WriteMark(stage+"_"+(string)Role,Session+":"+MQLInfoString(MQL_PROGRAM_NAME)+":"+watch);
}
