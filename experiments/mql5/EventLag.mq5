#property strict
#property version "1.00"
#property description "AUD-002. Synthetic custom events on isolated investor demo B only."
input string Session="";
input int Role=-1; // 0 source, 1/2 paired observers, 3 separate I/O, 4..9 background
input int Combined=1;
input bool SeparatePulse=true;
#define ROUNDS 9
#define MAX_ROWS 16000
const int count[ROUNDS]={100,1100,2048,1100,100,1100,2048,1100,2048};
const int work[ROUNDS]={0,0,0,1,2,2,2,3,3};
const int period=4000;
const long first=1797624670077;
string dir;
long login=0,charts[4];
int file=INVALID_HANDLE,rows=0,worked=-1,previous=-1,sent=0,errors=0;
ulong created,epoch=0,last_beat=0,seen[3],alarm[3];
ulong pulse_max_us=0;
string pulse[3];
double sink=0;

struct Mark {
   long id;
   ulong start,finish,us;
   int target,err;
};
Mark logbook[];

bool Safe() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
          !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) &&
          !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}

int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(Role<0 || Role>9 || (Combined!=1 && Combined!=2) ||
      MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B" || _Symbol!="EURUSD" ||
      StringLen(Session)!=18 || StringFind(Session,"EventLag")!=0 ||
      StringFind(Session,"\\")>=0 || StringFind(Session,"/")>=0) return INIT_FAILED;
   dir="TradeScopeEvent\\"+Session+"\\";
   for(int k=1;k<=2;k++) pulse[k]=Session+"-pulse-"+(string)k;
   if(SeparatePulse && (Role==1 || Role==2) && !GlobalVariableTemp(pulse[Role])) return INIT_FAILED;
   if(FileIsExist(dir+"ready_"+(string)Role+".txt")) return INIT_FAILED;
   if(Role<3 && ArrayResize(logbook,Role==0 ? 2*MAX_ROWS : MAX_ROWS)<0) return INIT_FAILED;
   created=GetTickCount64();
   return EventSetMillisecondTimer(Role<4 ? 20 : 100) ? INIT_SUCCEEDED : INIT_FAILED;
}

void Flag(string name,long value) {
   int fd=FileOpen(dir+name+".txt",FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(fd==INVALID_HANDLE) { errors++; return; }
   FileWrite(fd,value);
   FileClose(fd);
}

long ReadNumber(string name) {
   if(!FileIsExist(dir+name+".txt")) return 0;
   int fd=FileOpen(dir+name+".txt",FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ);
   if(fd==INVALID_HANDLE) return 0;
   long value=StringToInteger(FileReadString(fd));
   FileClose(fd);
   return value;
}

void OnChartEvent(const int id,const long &seq,const double &stamp,const string &tag) {
   ulong begin=GetMicrosecondCount();
   ulong tick=GetTickCount64();
   if(epoch==0 || tag!=Session) return;
   if(!SeparatePulse && Role==0 && id==CHARTEVENT_CUSTOM+74 && (seq==1 || seq==2)) {
      if(alarm[seq]!=0) {
         FileWrite(file,"back",seq,tick);
         alarm[seq]=0;
      }
      seen[seq]=tick;
      return;
   }
   if((Role!=1 && Role!=2) || id!=CHARTEVENT_CUSTOM+73) return;
   if(rows>=MAX_ROWS) { errors++; return; }
   int i=rows++;
   logbook[i].id=seq;
   logbook[i].target=Role;
   logbook[i].start=(ulong)stamp;
   logbook[i].finish=tick;
   logbook[i].err=0;
   logbook[i].us=GetMicrosecondCount()-begin;
}

void Send(int target,int id) {
   int i=rows++;
   ResetLastError();
   ulong start=GetTickCount64();
   ulong before=GetMicrosecondCount();
   bool ok=EventChartCustom(charts[target],73,id,(double)start,Session);
   logbook[i].us=GetMicrosecondCount()-before;
   logbook[i].err=ok ? 0 : (GetLastError()+1);
   logbook[i].finish=GetTickCount64();
   logbook[i].start=start;
   logbook[i].id=id;
   logbook[i].target=target;
}

void Generate(int phase,int elapsed,ulong now) {
   for(int k=1;k<=2;k++) {
      if(SeparatePulse) {
         ulong p=(ulong)GlobalVariableGet(pulse[k]);
         if(p>seen[k] && p<=now) {
            if(alarm[k]!=0) {
               FileWrite(file,"back",k,now);
               alarm[k]=0;
            }
            seen[k]=p;
         }
      }
      if(seen[k]>0 && now>=seen[k]+250 && alarm[k]==0) {
         alarm[k]=now;
         FileWrite(file,"alarm",k,now,seen[k]);
      }
   }
   if(phase<0 || phase>=ROUNDS) return;
   if(previous!=phase) { previous=phase; sent=0; }
   if(elapsed<300) return;
   int due=phase==8 ? count[phase] : count[phase]*MathMin(20,1+(elapsed-300)/50)/20;
   while(sent<due) {
      if(rows+2>2*MAX_ROWS) { errors++; return; }
      int key=phase*10000+(++sent);
      int target=1+sent%2;
      Send(target,key);
      Send(3-target,key);
   }
}

void Work(int phase) {
   worked=phase;
   int status=0,err=0,ack=0,n=0;
   ulong start=GetTickCount64(),before=GetMicrosecondCount(),copy_us=0;
   if(work[phase]==2) {
      char data[],answer[];
      string headers;
      string msg="event-"+(string)phase+"-"+(string)Role;
      int size=StringToCharArray(msg,data,0,WHOLE_ARRAY,CP_UTF8);
      ArrayResize(data,size-1);
      ResetLastError();
      status=WebRequest("POST","http://127.0.0.1:8000/event-lab",
                        "Content-Type: text/plain\r\nConnection: close\r\n",3000,data,answer,headers);
      err=GetLastError();
      ack=(status==200 && CharArrayToString(answer,0,ArraySize(answer),CP_UTF8)=="ACK-"+msg) ? 1 : 0;
      if(status<0 && err==4014) Sleep(1800); // recorded separately, never counted as HTTP
   }
   if(work[phase]==1 || work[phase]==3) {
      if(work[phase]==3) Sleep(1800);
      MqlTick ticks[];
      ResetLastError();
      ulong t=GetMicrosecondCount();
      n=CopyTicksRange(_Symbol,ticks,COPY_TICKS_ALL,first,first+299999);
      err=GetLastError();
      copy_us=GetMicrosecondCount()-t;
   }
   ulong duration=GetMicrosecondCount()-before;
   FileWrite(file,"work",phase,start,GetTickCount64(),duration,status,err,ack,n,copy_us);
   FileFlush(file);
}

void OnTimer() {
   ulong now=GetTickCount64();
   if(now-created>95000) { ExpertRemove(); return; }
   if(file==INVALID_HANDLE) {
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
      if(!Safe()) { ExpertRemove(); return; }
      login=AccountInfoInteger(ACCOUNT_LOGIN);
      file=FileOpen(dir+"worker_"+(string)Role+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
      if(file==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(file,"start",Role,Combined,TerminalInfoInteger(TERMINAL_BUILD),SeparatePulse);
      Flag("ready_"+(string)Role,ChartID());
   }
   if(!Safe() || AccountInfoInteger(ACCOUNT_LOGIN)!=login) { ExpertRemove(); return; }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) { errors++; return; }
   if(epoch==0) {
      long launch=ReadNumber("go");
      if(launch<=0) return;
      for(int k=0;k<4;k++) {
         charts[k]=ReadNumber("ready_"+(string)k);
         if(charts[k]==0) return;
      }
      epoch=(ulong)launch;
      FileWrite(file,"epoch",epoch,now);
   }
   if(now>=epoch+ROUNDS*period+1000) {
      for(int i=0;i<rows;i++)
         FileWrite(file,"event",logbook[i].id,logbook[i].target,logbook[i].start,
                   logbook[i].finish,logbook[i].us,logbook[i].err);
      FileWrite(file,"pulse_us",pulse_max_us);
      FileWrite(file,"stop",rows,errors,MQLInfoInteger(MQL_MEMORY_USED));
      FileClose(file);
      file=INVALID_HANDLE;
      Flag("done_"+(string)Role,rows);
      ExpertRemove();
      return;
   }
   if(Role>=4) {
      MqlRates bars[64];
      if(CopyRates(_Symbol,PERIOD_M1,0,64,bars)==64) {
         sink=0;
         for(int j=0;j<64;j++) sink+=bars[j].close;
      }
      return;
   }
   int phase=now<epoch ? -1 : (int)((now-epoch)/period);
   if(Role==0) {
      Generate(phase,phase<0 ? 0 : (int)((now-epoch)%period),now);
      return;
   }
   if((Role==1 || Role==2) && now-last_beat>=100) {
      ulong t=GetMicrosecondCount();
      if(SeparatePulse) {
         if(!GlobalVariableSet(pulse[Role],(double)now)) errors++;
      } else if(!EventChartCustom(charts[0],74,Role,(double)now,Session)) errors++;
      ulong cost=GetMicrosecondCount()-t;
      if(cost>pulse_max_us) pulse_max_us=cost;
      last_beat=now;
   }
   if(phase>=0 && phase<ROUNDS && phase!=worked && (Role==Combined || Role==3)) Work(phase);
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(file!=INVALID_HANDLE) FileClose(file);
}
