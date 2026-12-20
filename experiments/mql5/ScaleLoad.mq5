#property strict
#property version "1.00"
#property description "Ten passive chart workers; fixed historical interval in isolated B."
input string Session="";
input int Role=-1;
string symbols[10]={"EURUSD","GBPUSD","USDJPY","USDCHF","USDCAD","AUDUSD","NZDUSD","EURGBP","EURJPY","GBPJPY"};
const long First=1797624670077;
const long Last=First+299999;
int intervals[4]={250,1000,1000,250};
string dir,key;
int out=INVALID_HANDLE;
long login=0,cursor=First-1;
int phase=0,attempt=0,errors=0;
ulong created=0,warm=0,epoch=0,retry_at=0,previous=0;
bool primed=false,active=false,complete=false;

bool Allowed() {
   return AccountInfoInteger(ACCOUNT_LOGIN)>0 &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo" &&
          !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) &&
          !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
}

int OnInit() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   if(Role<0 || Role>9 || _Symbol!=symbols[Role] || StringLen(Session)!=21 ||
      StringFind(Session,"ScaleActive")!=0 || StringToInteger(StringSubstr(Session,11))<=0 ||
      StringFind(Session,"\\")>=0 || StringFind(Session,"/")>=0 ||
      MQLInfoInteger(MQL_TESTER) || TerminalInfoInteger(TERMINAL_VPS) ||
      TerminalInfoString(TERMINAL_PATH)!=path || StringFind(path,"\\TradeScopeLab_load_")<0 ||
      StringSubstr(path,StringLen(path)-2)!="\\B") return INIT_FAILED;
   dir="TradeScopeScale\\"+Session+"\\";
   key=(string)Role;
   created=GetTickCount64();
   return EventSetMillisecondTimer(250) ? INIT_SUCCEEDED : INIT_FAILED;
}

void Mark(string state) {
   FileFlush(out);
   int f=FileOpen(dir+state+"_"+key+".txt",FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(f!=INVALID_HANDLE) {
      FileWrite(f,GetTickCount64());
      FileClose(f);
   }
}

ulong Boundary(string name) {
   string file=dir+name+".txt";
   if(!FileIsExist(file)) return 0;
   int f=FileOpen(file,FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ);
   if(f==INVALID_HANDLE) return 0;
   long value=StringToInteger(FileReadString(f));
   FileClose(f);
   return (value>0 ? (ulong)value : 0);
}

bool ReadPart(int part,long until,ulong now,ulong gap) {
   long before=(part==-1 ? First-1 : cursor);
   if(until<=before) return false;
   MqlTick ticks[];
   ResetLastError();
   ulong t=GetMicrosecondCount();
   int n=CopyTicksRange(_Symbol,ticks,COPY_TICKS_ALL,(ulong)(before+1),(ulong)until);
   int err=GetLastError();
   ulong read_us=GetMicrosecondCount()-t;
   bool good=(err==0 && n>=0 && (part>=0 || n>0));
   if(good) {
      for(int j=0;j<n;j++)
         FileWrite(out,"tick",part,ticks[j].time_msc,ticks[j].bid,ticks[j].ask,
                   ticks[j].last,ticks[j].flags,ticks[j].volume,ticks[j].volume_real);
   }
   ulong work_us=GetMicrosecondCount()-t;
   FileWrite(out,"window",part,now,before+1,until,n,err,read_us,work_us,gap,
             MQLInfoInteger(MQL_MEMORY_USED),GetTickCount64());
   if(good && part>=0) cursor=until;
   if(!good) errors++;
   return good;
}

void OnTimer() {
   ulong now=GetTickCount64();
   if(now-created>500000) { ExpertRemove(); return; }
   if(out==INVALID_HANDLE) {
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
      if(!Allowed()) { ExpertRemove(); return; }
      login=AccountInfoInteger(ACCOUNT_LOGIN);
      out=FileOpen(dir+"worker_"+key+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
      if(out==INVALID_HANDLE) { ExpertRemove(); return; }
      FileWrite(out,"ready",Role,_Symbol,now,TerminalInfoInteger(TERMINAL_BUILD),
                MQLInfoInteger(MQL_MEMORY_USED));
      Mark("ready");
   }
   if(!Allowed() || login!=AccountInfoInteger(ACCOUNT_LOGIN)) { ExpertRemove(); return; }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) {
      FileWrite(out,"offline",now);
      return;
   }
   if(warm==0) warm=Boundary("warm");
   if(warm==0 || now<warm) return;
   if(!primed) {
      if(now<retry_at) return;
      primed=ReadPart(-1,Last,now,0);
      attempt++;
      if(primed) Mark("warmed");
      else retry_at=GetTickCount64()+3000;
      return;
   }
   if(epoch==0) epoch=Boundary("start");
   if(epoch==0 || phase>=4) return;
   ulong start=epoch+(ulong)phase*64000;
   if(now<start) return;
   if(!active) {
      EventKillTimer();
      if(!EventSetMillisecondTimer(intervals[phase])) { ExpertRemove(); return; }
      active=true;
      previous=0;
      cursor=First-1;
      FileWrite(out,"begin",phase,intervals[phase],now);
   }
   long end=First+(long)(now-start)*5;
   if(end>Last) end=Last;
   ReadPart(phase,end,now,previous>0 ? now-previous : 0);
   previous=now;
   if(cursor==Last) {
      FileWrite(out,"end",phase,GetTickCount64(),MQLInfoInteger(MQL_MEMORY_USED));
      FileFlush(out);
      phase++;
      active=false;
      if(phase==4) { complete=true; ExpertRemove(); }
      else {
         EventKillTimer();
         if(!EventSetMillisecondTimer(250)) ExpertRemove();
      }
   }
}

void OnDeinit(const int reason) {
   EventKillTimer();
   if(out==INVALID_HANDLE) return;
   FileWrite(out,"stop",complete,GetTickCount64(),attempt,errors);
   if(complete) Mark("done");
   FileClose(out);
}
