// No account data or prices. Only counters and fixed lab case names.
const string Endpoint="http://127.0.0.1:8000/lab";
int trace=INVALID_HANDLE,attempt=0;
ulong retry_at=0,check_at=0;
string pending_body="";
bool checked=false;

bool OpenTrace(string folder,int flags) {
   trace=FileOpen(folder+"http.tsv",flags,'\t',CP_UTF8);
   return trace!=INVALID_HANDLE;
}

void CloseTrace() {
   if(trace!=INVALID_HANDLE) FileClose(trace);
}

bool Exchange(string body,int t,int tries) {
   char data[],answer[];
   string headers;
   int size=StringToCharArray(body,data,0,WHOLE_ARRAY,CP_UTF8);
   if(size<2 || size>129) return false;
   ArrayResize(data,size-1);
   ResetLastError();
   ulong before=GetMicrosecondCount();
   int status=WebRequest("POST",Endpoint,"Content-Type: text/plain\r\nConnection: close\r\n",
                         1000,data,answer,headers);
   int error=GetLastError();
   ulong elapsed=GetMicrosecondCount()-before;
   bool ack=(status==200 && ArraySize(answer)==size+3 &&
             CharArrayToString(answer,0,ArraySize(answer),CP_UTF8)=="ACK:"+body);
   FileWrite(trace,t,body,tries,status,error,elapsed,ack);
   FileFlush(trace);
   return ack;
}

bool CheckLocal(ulong now) {
   if(!checked && now>=check_at) {
      checked=Exchange("check:0:0",-1,1);
      check_at=now+5000;
   }
   return checked;
}
