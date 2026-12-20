// WARM-18. One controlled handoff after the first verdict. All mutations hold gate.
struct GrantBook {
   int count,g,owner[2],token[2],phase[2];
   bool issued[10];
   string tip;
};
void ClearBook(GrantBook &b) {
   b.count=0; b.g=0; b.tip=identity;
   ArrayInitialize(b.owner,-1);
   ArrayInitialize(b.token,0);
   ArrayInitialize(b.phase,0);
   ArrayInitialize(b.issued,false);
}
bool StepBook(GrantBook &b,string op,int g,int s,int r,int actor,int token,string proof) {
   if(op!="verdict" && proof!="-") return false;
   if(op=="open") {
      if(g!=b.g+1 || g>2 || actor!=9+g || s!=-1 || r!=-1 || token!=0) return false;
      if(g==2 && (b.count!=6 || b.owner[0]!=0 || b.owner[1]!=3 ||
                  b.phase[0]!=3 || b.phase[1]!=2)) return false;
      b.g=g;
      ArrayInitialize(b.issued,false);
      return true;
   }
   if(s<0 || s>1 || r<0 || r>9 || g<1 || g>b.g ||
      actor!=(op=="enter"?r:9+b.g)) return false;
   if(op=="retire") {
      if(g!=1 || b.g!=2 || b.owner[s]!=r || token!=b.token[s] || token!=2+s) return false;
   } else {
      if(g!=b.g) return false;
      if(op=="grant") {
         if(b.owner[s]!=-1 || token!=b.count+1 || b.issued[r] ||
            (g==2 && b.count<9)) return false;
         int best=-1;
         for(int i=0;i<10;i++)
            if(!b.issued[i] && (best==-1 || priority[i]<priority[best])) best=i;
         if(best!=r) return false;
         b.owner[s]=r; b.token[s]=token; b.phase[s]=1; b.issued[r]=true;
         return true;
      }
      if(b.owner[s]!=r || token!=b.token[s]) return false;
      if(op=="enter" && b.phase[s]==1) { b.phase[s]=2; return true; }
      if(op=="verdict" && b.phase[s]==2 && proof==referenceHash[r]) {
         b.phase[s]=3;
         return true;
      }
      if(op!="release" || g==1 || b.phase[s]!=3) return false;
   }
   b.owner[s]=-1; b.token[s]=0; b.phase[s]=0;
   return true;
}
bool ReadBook(int db,GrantBook &b,bool resume=false) {
   if(!resume) ClearBook(b);
   int anchor=b.count;
   string sql="SELECT seq,body FROM events";
   if(anchor>0) sql+=" WHERE seq>="+(string)anchor;
   int q=DatabasePrepare(db,sql+" ORDER BY seq");
   if(q==INVALID_HANDLE) return false;
   bool ok=true,anchored=anchor==0;
   while(true) {
      ResetLastError();
      if(!DatabaseRead(q)) { ok=GetLastError()==ERR_DATABASE_NO_MORE_DATA; break; }
      int seq;
      string body,fields[];
      if(!DatabaseColumnInteger(q,0,seq) || !DatabaseColumnText(q,1,body)) { ok=false; break; }
      if(!anchored) {
         if(seq!=anchor || Digest(body)!=b.tip) { ok=false; break; }
         anchored=true;
         continue;
      }
      if(seq!=b.count+1 || seq>49 || StringSplit(Unseal(body),':',fields)!=10 ||
         fields[0]!=identity || fields[1]!=(string)seq || fields[2]!=b.tip) { ok=false; break; }
      for(int i=4;i<=8;i++)
         if((string)(int)StringToInteger(fields[i])!=fields[i]) ok=false;
      if(!ok || !StepBook(b,fields[3],(int)StringToInteger(fields[4]),(int)StringToInteger(fields[5]),
                          (int)StringToInteger(fields[6]),(int)StringToInteger(fields[7]),
                          (int)StringToInteger(fields[8]),fields[9])) { ok=false; break; }
      b.tip=Digest(body); b.count=seq;
      if(b.tip=="") { ok=false; break; }
   }
   DatabaseFinalize(q);
   if(!ok || !anchored) return false;
   q=DatabasePrepare(db,"SELECT n,tip,(SELECT COUNT(*) FROM events) FROM head WHERE id=1");
   if(q==INVALID_HANDLE) return false;
   int n,rows;
   string tip;
   ok=DatabaseRead(q) && DatabaseColumnInteger(q,0,n) && DatabaseColumnText(q,1,tip) &&
      DatabaseColumnInteger(q,2,rows) && rows==n && n==b.count && tip==b.tip;
   DatabaseFinalize(q);
   return ok;
}
bool WriteBook(int db,GrantBook &b,string op,int g,int s,int r,string proof) {
   int seq=b.count+1;
   int token=op=="grant"?seq:(s<0?0:b.token[s]);
   if(!StepBook(b,op,g,s,r,Role,token,proof)) return false;
   string body=Seal(identity+":"+(string)seq+":"+b.tip+":"+op+":"+(string)g+":"+
                    (string)s+":"+(string)r+":"+(string)Role+":"+(string)token+":"+proof);
   string tip=Digest(body);
   if(body=="" || tip=="") return false;
   if(!DatabaseExecute(db,StringFormat("INSERT INTO events VALUES(%d,'%s')",seq,body)) ||
      !DatabaseExecute(db,StringFormat("UPDATE head SET n=%d,tip='%s' WHERE id=1",seq,tip))) return false;
   b.count=seq; b.tip=tip;
   return true;
}
#ifdef WARM_TAIL
#include "TailBook.mqh"
#else
bool RecordGrant(string op,int g,int s=-1,int r=-1,string proof="-") {
   string path=dir+"grants.sqlite";
   bool create=(op=="open" && g==1);
   if(create==FileIsExist(path) || !Safe() || !TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   int db=DatabaseOpen(path,DATABASE_OPEN_READWRITE|(create?DATABASE_OPEN_CREATE:0));
   if(db==INVALID_HANDLE) return false;
   bool ok=DatabaseExecute(db,"PRAGMA synchronous=FULL") && DatabaseTransactionBegin(db);
   if(ok && create)
      ok=DatabaseExecute(db,"CREATE TABLE events(seq INTEGER PRIMARY KEY,body TEXT NOT NULL)") &&
         DatabaseExecute(db,"CREATE TABLE head(id INTEGER PRIMARY KEY CHECK(id=1),n INTEGER,tip TEXT)") &&
         DatabaseExecute(db,"INSERT INTO head VALUES(1,0,'"+identity+"')");
   GrantBook b;
   if(ok) ok=ReadBook(db,b) && WriteBook(db,b,op,g,s,r,proof) && DatabaseTransactionCommit(db);
   if(!ok) DatabaseTransactionRollback(db);
   DatabaseClose(db);
   return ok;
}
#endif
bool RecoverBook() {
   // The primary cannot lose leadership while outside the gate unless the EA exits.
   leader=Lock("leader");
   if(leader==INVALID_HANDLE) return true;
   Log("acquired",1);
   if(!Safe() || !Guarded() || Busy(0) || Busy(1) || FileIsExist(dir+"blocked.txt") ||
      FileIsExist(dir+"gap.txt") || FileIsExist(dir+"finish.txt") ||
      Mark("epoch")!="1" || Mark("queue")!=Queue(1,0,3)) return false;
   for(int s=0;s<2;s++) {
      int r=s==0?0:3;
      string key=Tag(1,s,r);
      int fd=FileOpen(Payload(1,s,r),FILE_READ|FILE_BIN);
      if(fd==INVALID_HANDLE) return false;
      string hash=FileHash(fd);
      FileClose(fd);
      string proof=Binding(1,s,r)+hash;
      if(hash!=referenceHash[r] || Mark("entered_"+key)!="1" ||
         Mark("candidate_"+key)!=(string)expected[r] || Mark("offer_"+key)!=proof ||
         FileIsExist(dir+"rejected_"+key+".txt") ||
         (s==0 ? Mark("verified_"+key)!="0:"+proof : FileIsExist(dir+"verified_"+key+".txt")))
         return false;
   }
   // The sealed journal must independently confirm the exact interrupted state.
   if(!RecordGrant("open",2) || !RecordGrant("retire",1,0,0) || !RecordGrant("retire",1,1,3))
      return false;
   if(!WriteMark("recovered","1:0:3:6:2")) return false;
   roundId=2;
   if(!BeginRound()) return false;
   armed=true;
   return true;
}
bool JournalVerdict(int gen,int s,int r,int reason,string hash) {
   if(reason!=0 || !RecordGrant("verdict",gen,s,r,hash)) return false;
   if(gen==1) {
      if(Role!=10 || s!=0 || r!=0 || Mark("queue")!=Queue(1,0,3) || !CostRole("lastsafe")) return false;
#ifdef WARM_TAIL
      if(!SaveSqlTimes()) return false;
#endif
      Log("fault_verdict",1,0,0,expected[0]);
      // Controlled self-stop inside this one test EA, with the queue and leader locks held.
      int empty[];
      Print("JournalWarm unreachable ",empty[Role]);
      return false;
   }
   return RecordGrant("release",gen,s,r);
}
