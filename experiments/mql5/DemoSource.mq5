#property strict
#property version "1.00"
#property description "LAB ONLY. Separate demo stimulus. Not a TradeScope agent."

const ulong LabMagic=5870052026;
const double Lot=0.01;
long session_account=0;
ulong created=0,issued=0,not_before=0;
string run;
int file=INVALID_HANDLE,step=0,waiting=-1;
uint req_id=0;
bool armed=false;
ulong request_end=0;
uint response=0;

bool LabOnly() {
   string path=TerminalInfoString(TERMINAL_DATA_PATH);
   return !MQLInfoInteger(MQL_TESTER) && !TerminalInfoInteger(TERMINAL_VPS)
      && TerminalInfoString(TERMINAL_PATH)==path && StringLen(path)>2
      && StringFind(path,"\\TradeScopeLab_")>=0 && StringSubstr(path,StringLen(path)-2)=="\\A";
}
bool EnvironmentOK() {
   return LabOnly()
      && AccountInfoString(ACCOUNT_SERVER)=="MetaQuotes-Demo"
      && AccountInfoInteger(ACCOUNT_LOGIN)==session_account && session_account>0
      && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO
      && AccountInfoInteger(ACCOUNT_MARGIN_MODE)==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING
      && TerminalInfoInteger(TERMINAL_CONNECTED) && TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)
      && MQLInfoInteger(MQL_TRADE_ALLOWED) && AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)
      && AccountInfoInteger(ACCOUNT_TRADE_EXPERT);
}
void Finish(string why) {
   armed=false;
   if(file!=INVALID_HANDLE) {
      FileWrite(file,"end",why,step,PositionsTotal(),OrdersTotal());
      FileFlush(file);
   }
   Print("DemoSource end ",why);
   EventKillTimer();
   ExpertRemove();
}
int OnInit() {
   // Startup flag can be lost when the terminal initializes the account.
   if(!LabOnly()) return INIT_FAILED;
   created=GetTickCount64();
   run=(string)TimeLocal()+"_"+(string)created;
   StringReplace(run,":","-");
   StringReplace(run," ","_");
   return EventSetMillisecondTimer(250) ? INIT_SUCCEEDED : INIT_FAILED;
}
void OnDeinit(const int why) {
   EventKillTimer();
   if(file!=INVALID_HANDLE) FileClose(file);
}
void OnTradeTransaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,
                        const MqlTradeResult &result) {
   ulong at=GetMicrosecondCount();
   if(waiting<0 || trans.type!=TRADE_TRANSACTION_REQUEST || result.request_id!=req_id
      || request.magic!=LabMagic || !EnvironmentOK()) return;
   request_end=at;
   response=result.retcode;
   FileWrite(file,"reply",waiting,req_id,at,response,result.order,result.deal);
   FileFlush(file);
}
bool Prepare(MqlTradeRequest &r,int kind,string symbol) {
   MqlTick tick;
   if(!SymbolInfoTick(symbol,tick) || tick.bid<=0 || tick.ask<tick.bid
      || MathAbs((double)(TimeCurrent()-tick.time))>10) return false;
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   if(digits!=5 || SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN)>Lot) return false;
   r.magic=LabMagic;
   r.symbol=symbol;
   r.comment="TS demo";
   bool flat=PositionsTotal()==0 && OrdersTotal()==0;
   if(kind==0 || kind==3) {
      if(!flat || tick.ask-tick.bid>0.0008) return false;
   } else if(kind==1 || kind==2) {
      if(PositionsTotal()!=1 || OrdersTotal()!=0) return false;
      r.position=PositionGetTicket(0);
      if(!r.position || PositionGetString(POSITION_SYMBOL)!=symbol ||
         PositionGetInteger(POSITION_MAGIC)!=(long)LabMagic ||
         PositionGetInteger(POSITION_TYPE)!=POSITION_TYPE_BUY ||
         MathAbs(PositionGetDouble(POSITION_VOLUME)-Lot)>0.0000001) return false;
   } else {
      if(OrdersTotal()!=1 || PositionsTotal()!=0) return false;
      r.order=OrderGetTicket(0);
      if(!r.order || OrderGetInteger(ORDER_MAGIC)!=(long)LabMagic ||
         OrderGetString(ORDER_SYMBOL)!=symbol || OrderGetInteger(ORDER_TYPE)!=ORDER_TYPE_BUY_LIMIT)
         return false;
   }
   if(kind==0 || kind==2) {
      r.action=TRADE_ACTION_DEAL;
      r.volume=Lot;
      r.type=(kind==0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL);
      r.price=(kind==0 ? tick.ask : tick.bid);
      if(kind==0) r.sl=NormalizeDouble(tick.bid-0.0020,digits);
      r.deviation=30;
      long types=SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE);
      if((types & SYMBOL_FILLING_FOK)!=0) r.type_filling=ORDER_FILLING_FOK;
      else if((types & SYMBOL_FILLING_IOC)!=0) r.type_filling=ORDER_FILLING_IOC;
      else return false;
   } else if(kind==1) {
      r.action=TRADE_ACTION_SLTP;
      r.sl=NormalizeDouble(PositionGetDouble(POSITION_SL)+0.0005,digits);
      if(r.sl<tick.bid-0.0050 || r.sl>=tick.bid) return false;
   } else if(kind==3 || kind==4) {
      if((SymbolInfoInteger(symbol,SYMBOL_EXPIRATION_MODE)&SYMBOL_EXPIRATION_SPECIFIED)==0)
         return false;
      r.action=(kind==3 ? TRADE_ACTION_PENDING : TRADE_ACTION_MODIFY);
      r.type=ORDER_TYPE_BUY_LIMIT;
      r.type_filling=ORDER_FILLING_RETURN;
      r.type_time=ORDER_TIME_SPECIFIED;
      r.expiration=TimeCurrent()+600;
      if(kind==3) r.volume=Lot;
      r.price=NormalizeDouble(kind==3 ? tick.bid-0.0100 : OrderGetDouble(ORDER_PRICE_OPEN)-0.0010,digits);
      r.sl=NormalizeDouble(r.price-0.0020,digits);
   } else r.action=TRADE_ACTION_REMOVE;
   return true;
}
void OnTimer() {
   ulong now=GetTickCount64();
   if(now-created>900000) { Finish("timeout"); return; }
   if(session_account==0) {
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
      session_account=AccountInfoInteger(ACCOUNT_LOGIN);
      if(!EnvironmentOK()) {
         PrintFormat("DemoSource waiting: terminalAlgo=%d expertAlgo=%d demo=%d",
            (int)TerminalInfoInteger(TERMINAL_TRADE_ALLOWED),(int)MQLInfoInteger(MQL_TRADE_ALLOWED),
            (int)(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO));
         session_account=0;
         EventSetTimer(10);
         return;
      }
      EventSetMillisecondTimer(250);
      if(PositionsTotal() || OrdersTotal()) { Finish("preflight"); return; }
      file=FileOpen("TradeScopeLab\\source_"+run+".tsv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,'\t',CP_UTF8);
      if(file==INVALID_HANDLE) { Finish("file"); return; }
      FileWrite(file,"ready",run,TerminalInfoInteger(TERMINAL_BUILD));
      FileFlush(file);
   }
   if(!EnvironmentOK()) { Finish("permissions"); return; }
   if(!armed) {
      string path="TradeScopeLab\\go_"+run+".flag";
      if(!FileIsExist(path)) return;
      if(!FileDelete(path)) { Finish("no_arm"); return; }
      if(PositionsTotal() || OrdersTotal()) { Finish("not_empty"); return; }
      armed=true;
   }
   if(waiting>=0) {
      if(!request_end) {
         if(now-issued>15000) Finish("no_reply");
         return;
      }
      if(response!=TRADE_RETCODE_DONE && response!=TRADE_RETCODE_PLACED) {
         Finish("rejected"); return;
      }
      waiting=-1;
      step++;
      not_before=now+1000;
   }
   if(now<not_before) return;
   if(step>=72) { Finish("complete"); return; }
   int kind=step%6;
   string symbol=step<36 ? "EURUSD" : "GBPUSD";
   bool async_mode=(step/6)%2==1;
   MqlTradeRequest r={};
   if(!Prepare(r,kind,symbol)) { Finish("state_or_spec"); return; }
   MqlTradeResult res={};
   if(!EnvironmentOK()) { Finish("changed"); return; }
   ResetLastError();
   ulong t0=GetMicrosecondCount();
   bool ok=(async_mode ? OrderSendAsync(r,res) : OrderSend(r,res));
   ulong t1=GetMicrosecondCount();
   int error=GetLastError();
   FileWrite(file,"call",step,symbol,(int)r.action,async_mode,t0,t1,ok,res.request_id,
             res.retcode,res.order,res.deal,error,r.order,r.position);
   FileFlush(file);
   if(!ok || !res.request_id) { Finish("send_failed"); return; }
   req_id=res.request_id;
   waiting=step;
   issued=now;
   request_end=0;
}
