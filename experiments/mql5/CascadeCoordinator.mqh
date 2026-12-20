// WARM-11. Three distinct EAs, one terminal. Role 12 observes both original
// assignments before either failure. SQL commit is the generation boundary.
int journal=INVALID_HANDLE,current=0;
bool pending=false,blocked=false;
string DbFile() { return dir+"handoff.sqlite"; }
bool Exec(string sql) { return DatabaseExecute(journal,sql); }
bool BeginJournal() {
   if(FileIsExist(DbFile())) return false;
   journal=DatabaseOpen(DbFile(),DATABASE_OPEN_READWRITE|DATABASE_OPEN_CREATE);
   if(journal==INVALID_HANDLE || !Exec("PRAGMA synchronous=FULL")) return false;
   return Exec("CREATE TABLE epochs(g INTEGER PRIMARY KEY,owner INTEGER,ctx TEXT)") &&
          Exec("CREATE TABLE gaps(g INTEGER PRIMARY KEY,prior INTEGER,slot0 INTEGER,slot1 INTEGER)") &&
          Exec("INSERT INTO epochs VALUES(1,10,'"+identity+"')");
}
// Accept only a contiguous, matching history. Never recreate the database on takeover.
int ReadHead() {
   journal=DatabaseOpen(DbFile(),DATABASE_OPEN_READWRITE);
   if(journal==INVALID_HANDLE || !Exec("PRAGMA synchronous=FULL")) return 0;
   string sql="SELECT e.g,e.owner,e.ctx,COALESCE(p.prior,0),COALESCE(p.slot0,-1),COALESCE(p.slot1,-1),"
              "(SELECT COUNT(*) FROM gaps) FROM epochs e LEFT JOIN gaps p ON p.g=e.g ORDER BY e.g";
   int q=DatabasePrepare(journal,sql);
   if(q==INVALID_HANDLE) return 0;
   int count=0,gaps=-1;
   bool ok=true;
   while(true) {
      ResetLastError();
      if(!DatabaseRead(q)) {
         if(GetLastError()!=ERR_DATABASE_NO_MORE_DATA) ok=false;
         break;
      }
      int g,owner,prior,x,y;
      string ctx;
      count++;
      if(!DatabaseColumnInteger(q,0,g) || !DatabaseColumnInteger(q,1,owner) ||
         !DatabaseColumnText(q,2,ctx) || !DatabaseColumnInteger(q,3,prior) ||
         !DatabaseColumnInteger(q,4,x) || !DatabaseColumnInteger(q,5,y) ||
         !DatabaseColumnInteger(q,6,gaps) || ctx!=identity || g!=count || prior!=g-1 ||
         (g==1 && (owner!=10 || x!=-1 || y!=-1)) ||
         (g==2 && (owner!=11 || x!=3 || y!=8)) || g>2) {
         ok=false; break;
      }
   }
   DatabaseFinalize(q);
   return ok && gaps==count-1 ? count : 0;
}
void StopRole(string stage,int gen) {
   Log(stage,gen);
   // No explicit rollback or lock release. Dedicated local test EA only.
   int empty[];
   Print("CascadeWarm unreachable ",empty[Role]);
}
bool Advance(int previous) {
   int g=previous+1;
   if(!DatabaseTransactionBegin(journal)) return false;
   int a=previous==1 ? 3 : (retired[0]==-1 ? 0 : -1);
   int b=previous==1 ? 8 : -1;
   if(!Exec(StringFormat("INSERT INTO gaps VALUES(%d,%d,%d,%d)",g,previous,a,b))) {
      DatabaseTransactionRollback(journal); return false;
   }
   if(Role==11 && Scenario==0) StopRole("fault_gap",g);
   if(!Exec(StringFormat("INSERT INTO epochs VALUES(%d,%d,'%s')",g,Role,identity))) {
      DatabaseTransactionRollback(journal); return false;
   }
   if(Role==11 && Scenario==1) StopRole("fault_epoch",g);
   if(!DatabaseTransactionCommit(journal)) { DatabaseTransactionRollback(journal); return false; }
   current=g;
   Log("commit",g);
   if(Role==11 && Scenario==2) StopRole("fault_commit",g);
   // Markers are published only under the gate, after durable commit.
   if(!WriteMark("gap","1:"+(string)g)) return false;
   if(Role==11 && Scenario==5) StopRole("fault_gap_marker",g);
   if(!WriteMark("queue",Queue(g,-1,-1))) return false;
   if(Role==11 && Scenario==6) StopRole("fault_queue_marker",g);
   if(!WriteMark("epoch",(string)g)) return false;
   Log("rotate",g,-1,-1,(Busy(0)?1:0)+(Busy(1)?2:0));
   return true;
}
bool SourceLeader() {
   if(!armed) {
      if(!Guarded() || Busy(0) || Busy(1) || !BeginJournal() ||
         !WriteMark("queue",Queue(1,3,8)) || !WriteMark("epoch","1")) return false;
      DatabaseClose(journal); journal=INVALID_HANDLE;
      Log("grant",1,0,3); Log("grant",1,1,8);
      armed=true;
   }
   if(Mark("seen11")!="1" || Mark("seen12")!="1") return true;
   if(!Busy(0) || !Busy(1)) return false;
   if(observed==0) observed=GetTickCount64();
   if(GetTickCount64()>=observed+650) StopRole("fault_primary",1);
   return true;
}
bool Witness() {
   if(Mark("entered_1_0_3")!="1" || Mark("entered_1_1_8")!="1") return true;
   if(!Guarded() || !Busy(0) || !Busy(1) || !LeaderHeld() || Mark("epoch")!="1" ||
      Mark("queue")!=Queue(1,3,8)) return false;
   if(!WriteMark("witness"+(string)Role,Queue(1,3,8)+":urgent0") ||
      !WriteMark("seen"+(string)Role,"1")) return false;
   Log("denied",1);
   if(Role==11) Log("position",1,-1,0);
   armed=true;
   return true;
}
// The third controller has its own verified prior, plus the first reserve's intent.
// A committed epoch can be newer than the derived markers without a new grant.
bool Handoff() {
   if(Role==12 && Mark("intent")!="1:2:11") return true;
   leader=Lock("leader");
   if(leader==INVALID_HANDLE) return true;
   int prior=ReadHead();
   Log("acquired",prior);
   bool valid=Guarded() && Mark("witness"+(string)Role)==Queue(1,3,8)+":urgent0" &&
      Mark("entered_1_0_3")=="1" && Mark("entered_1_1_8")=="1";
   bool initial=Mark("epoch")=="1" && Mark("queue")==Queue(1,3,8) && !FileIsExist(dir+"gap.txt");
   // Only the two exact, signed prefixes of this transition are reconstructable.
   // Neither prefix has issued any work under epoch 2.
   int prefix=0;
   if(prior==2 && Mark("epoch")=="1" && Mark("gap")=="1:2" &&
      !FileIsExist(dir+"entered_2_0_0.txt") && !FileIsExist(dir+"candidate_2_0_0.txt")) {
      if(Mark("queue")==Queue(1,3,8)) prefix=1;
      if(Mark("queue")==Queue(2,-1,-1)) prefix=2;
   }
   bool issued=Mark("epoch")=="2" && Mark("gap")=="1:2" && Mark("queue")==Queue(2,0,-1) &&
      Mark("entered_2_0_0")=="1" && Mark("candidate_2_0_0")==(string)expected[0] && !Busy(0);
   if(Role==11) {
      if(!valid || prior!=1 || !initial || !Busy(0) || !Busy(1) || !WriteMark("intent","1:2:11")) return false;
   } else if(!valid || prior==0 || !(initial || prefix>0 || (prior==2 && issued))) {
      if(!WriteMark("blocked","1")) return false;
      blocked=true;
      Log("blocked",prior);
      return true;
   }
   if(prefix>0) Log("prefix",prior,-1,-1,prefix);
   if(issued) {
      retired[0]=-1;
      Log("discard",prior,0,0,expected[0]);
   }
   if(!Advance(prior)) return false;
   if(Role==11 && Scenario==4) {
      // Unverifiable mixed state must not be repaired by guessing at assignments.
      if(!WriteMark("queue",Queue(2,-1,-1),true)) return false;
      StopRole("fault_damage",2);
   }
   active=true;
   return true;
}
bool FirstReserve() {
   if(Scenario!=3 || Mark("epoch")!="2" || Mark("gap")!="1:2") return false;
   if(Busy(0)) return true;
   if(!pending) {
      if(!Busy(1) || Mark("queue")!=Queue(2,-1,-1) || !WriteMark("queue",Queue(2,0,-1))) return false;
      Log("free",2,0,3);
      Log("grant",2,0,0);
      pending=true;
   } else if(Mark("candidate_2_0_0")==(string)expected[0]) {
      StopRole("fault_candidate",2);
   }
   return true;
}
bool FinishRecovery() {
   if(blocked) {
      if(Busy(0) || Busy(1)) return true;
      if(!WriteMark("finish","blocked")) return false;
      Log("halt",0);
      ExpertRemove();
      return true;
   }
   if(!Guarded() || Mark("epoch")!=(string)current ||
      Mark("queue")!=Queue(current,slots[0],slots[1]) || Mark("gap")!="1:"+(string)current) return false;
   bool changed=false;
   for(int s=0;s<2;s++) {
      if(Busy(s)) continue;
      if(retired[s]>=0) {
         Log("free",current,s,retired[s]);
         retired[s]=-1;
      }
      int r=slots[s];
      if(r>=0) {
         if(Mark("candidate_"+Tag(current,s,r))!=(string)expected[r]) continue;
         Log("accept",current,s,r,expected[r]);
         ready[r]=true; accepted++;
         slots[s]=-1; changed=true;
      }
      int next=Next();
      if(next>=0) {
         slots[s]=next; changed=true;
         Log("grant",current,s,next,priority[next]);
      }
   }
   if(changed && !WriteMark("queue",Queue(current,slots[0],slots[1]))) return false;
   if(accepted==10) {
      if(!WriteMark("finish","verified")) return false;
      Log("complete",current,-1,-1,accepted);
      ExpertRemove();
   }
   return true;
}
bool Cascade() {
   if(Role==10) return SourceLeader();
   if(!armed) return Witness();
   if(!active && !blocked) return Handoff();
   return Role==11 ? FirstReserve() : FinishRecovery();
}
