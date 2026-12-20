// POC-003. Bounded experiment: one 300-second window per symbol, two independent cursors.
// Preserve original pages, including empty ranges and every identical tick.
// The first version remains the baseline even when a later version disagrees.
class TickStream {
public:
   long through,disputed;
   int size,checks;
   string rows[];
   long stamps[];
   void Reset(long begin) {
      through=begin-1; disputed=0; size=0; checks=0;
   }
   long Frontier() { return disputed>0 ? disputed-1 : through; }
   bool Apply(long lo,long hi,string body,bool reference) {
      if(lo>through+1 || lo>hi || hi<through || (!reference && checks>0)) return false;
      string ticks[];
      int count=body=="-" ? 0 : StringSplit(body,';',ticks);
      if(count<0) return false;
      int i=size;
      while(i>0 && stamps[i-1]>=lo) i--;
      long previous=lo;
      int before=size;
      for(int j=0;j<count;j++) {
         int comma=StringFind(ticks[j],",");
         if(comma<1) return false;
         long time=StringToInteger(StringSubstr(ticks[j],0,comma));
         if(time<previous || time>hi) return false;
         previous=time;
         if(time<=through) {
            if(i>=before || ticks[j]!=rows[i]) {
               long diff=i<before ? MathMin(time,stamps[i]) : time;
               if(disputed==0 || diff<disputed) disputed=diff;
            }
            i++;
         } else {
            if(size>=100000 || ArrayResize(rows,size+1,512)!=size+1 ||
               ArrayResize(stamps,size+1,512)!=size+1) return false;
            stamps[size]=time; rows[size++]=ticks[j];
         }
      }
      if(i<before && (disputed==0 || stamps[i]<disputed)) disputed=stamps[i];
      through=hi;
      if(reference) checks++;
      return true;
   }
};
TickStream streams[2];
int db=INVALID_HANDLE,lease=INVALID_HANDLE,serial=0;
long first=0,last=0;
string chain="";
void CloseJournal() {
   if(db!=INVALID_HANDLE) { DatabaseClose(db); db=INVALID_HANDLE; }
   if(lease!=INVALID_HANDLE) { FileClose(lease); lease=INVALID_HANDLE; }
}
bool Store(string page) {
   string hash=Digest(chain+"|"+(string)(serial+1)+"|"+page);
   if(hash=="" || StringFind(page,"'")>=0 || !DatabaseTransactionBegin(db)) return false;
   string sql="INSERT INTO pages VALUES("+(string)(serial+1)+",'"+page+"','"+hash+"')";
   if(!DatabaseExecute(db,sql) ||
      !DatabaseExecute(db,"REPLACE INTO head VALUES(1,"+(string)(serial+1)+",'"+hash+"')") ||
      !DatabaseTransactionCommit(db)) {
      DatabaseTransactionRollback(db);
      return false;
   }
   serial++;
   chain=hash;
   return true;
}
bool Restore(string assignment) {
   int q=DatabasePrepare(db,"SELECT seq,body,hash FROM pages ORDER BY seq");
   if(q==INVALID_HANDLE) return false;
   bool ok=true;
   while(true) {
      ResetLastError();
      if(!DatabaseRead(q)) {
         if(GetLastError()!=ERR_DATABASE_NO_MORE_DATA) ok=false;
         break;
      }
      int seq;
      string body,hash;
      if(!DatabaseColumnInteger(q,0,seq) || !DatabaseColumnText(q,1,body) ||
         !DatabaseColumnText(q,2,hash) || seq!=serial+1 || hash=="" ||
         Digest(chain+"|"+(string)seq+"|"+body)!=hash) { ok=false; break; }
      serial=seq; chain=hash;
      string parts[];
      int n=StringSplit(body,'|',parts);
      if(serial==1) {
         if(n!=4 || parts[0]!="v1" || parts[1]!=assignment) { ok=false; break; }
         first=StringToInteger(parts[2]); last=StringToInteger(parts[3]);
         if(first<=0 || last-first!=(Trial=="Fixture"?9999:299999)) { ok=false; break; }
         for(int s=0;s<2;s++) streams[s].Reset(first);
      } else {
         if(n!=6) { ok=false; break; }
         int mode=(int)StringToInteger(parts[0]);
         long lo=StringToInteger(parts[1]),hi=StringToInteger(parts[2]);
         if(mode<0 || mode>1 || lo<first || hi>last ||
            !streams[mode].Apply(lo,hi,parts[5],parts[3]=="R")) { ok=false; break; }
      }
   }
   DatabaseFinalize(q);
   if(!ok || serial<1) return false;
   q=DatabasePrepare(db,"SELECT seq,hash FROM head WHERE id=1");
   if(q==INVALID_HANDLE) return false;
   int tail;
   string seal;
   ok=DatabaseRead(q) && DatabaseColumnInteger(q,0,tail) && DatabaseColumnText(q,1,seal) &&
      tail==serial && seal==chain;
   DatabaseFinalize(q);
   return ok;
}
bool OpenJournal(long begin,bool retry) {
   string base=folder+(string)Role;
   string file=base+".sqlite";
   lease=FileOpen(base+".lock",FILE_READ|FILE_WRITE|FILE_BIN);
   bool resume=Phase==1 || retry;
   if(lease==INVALID_HANDLE || FileIsExist(file)!=resume) return false;
   string assignment=Digest(Session+"|"+Trial+"|"+TerminalInfoString(TERMINAL_DATA_PATH)+"|"+
      AccountInfoString(ACCOUNT_SERVER)+"|"+(string)account+"|"+symbol+"|"+(string)Role+"|"+
      (string)First+"|"+(string)TerminalInfoInteger(TERMINAL_BUILD)+"|250,1000,2000");
   if(assignment=="") return false;
   db=DatabaseOpen(file,DATABASE_OPEN_READWRITE|(resume?0:DATABASE_OPEN_CREATE));
   if(db==INVALID_HANDLE || !DatabaseExecute(db,"PRAGMA synchronous=FULL")) return false;
   if(resume) return Restore(assignment) && first==begin;
   first=begin; last=first+(Trial=="Fixture"?9999:299999);
   for(int s=0;s<2;s++) streams[s].Reset(first);
   return first>0 &&
      DatabaseExecute(db,"CREATE TABLE pages(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,hash TEXT NOT NULL)") &&
      DatabaseExecute(db,"CREATE TABLE head(id INTEGER PRIMARY KEY,seq INTEGER,hash TEXT)") &&
      Store("v1|"+assignment+"|"+(string)first+"|"+(string)last);
}
bool Append(int mode,long lo,long hi,string body,bool reference) {
   if(lo<first || hi>last || !streams[mode].Apply(lo,hi,body,reference)) return false;
   // A storage fault terminates this writer. Recovery always replays committed pages.
   string record=(string)mode+"|"+(string)lo+"|"+(string)hi+"|"+(reference?"R":"I")+"|"+
      (string)Phase+"|"+body;
   return Store(record);
}
