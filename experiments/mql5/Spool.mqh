// Local lab queue, one producer. New files only. No network and no trading APIs.
string PendingName(string folder,int id) {
   return folder+"pending_"+(string)id+".txt";
}

string ConfirmedName(string folder,int id) {
   return folder+"ok_"+(string)id+".txt";
}

bool PublishText(string folder,string target,string row) {
   if(StringLen(row)==0 || StringLen(row)>192 || FileIsExist(target)) return false;
   string staging=folder+"stage.tmp";
   int h=FileOpen(staging,FILE_WRITE|FILE_TXT|FILE_ANSI,0,CP_UTF8);
   if(h==INVALID_HANDLE) return false;
   uint written=FileWriteString(h,row);
   FileFlush(h);
   FileClose(h);
   if(written!=(uint)StringLen(row)) return false;
   return FileMove(staging,0,target,0);
}

bool PublishRow(string folder,int id,string row) {
   if(FileIsExist(ConfirmedName(folder,id))) return false;
   return PublishText(folder,PendingName(folder,id),row);
}

bool ConfirmRow(string folder,int id) {
   return FileMove(PendingName(folder,id),0,ConfirmedName(folder,id),0);
}

string ReadText(string path,int limit=192) {
   int h=FileOpen(path,FILE_READ|FILE_BIN);
   if(h==INVALID_HANDLE) return "";
   ulong size=FileSize(h);
   uchar bytes[];
   uint n=0;
   if(size>0 && size<=(ulong)limit) n=FileReadArray(h,bytes,0,(int)size);
   FileClose(h);
   if(!n || n!=size) return "";
   for(uint i=0;i<n;i++) if(bytes[i]<32 || bytes[i]>126) return "";
   return CharArrayToString(bytes,0,(int)n,CP_UTF8);
}

bool CounterRow(string row,int id,string &counter) {
   string part[];
   if(StringSplit(row,':',part)!=3 || part[0]!=(string)id) return false;
   for(int i=1;i<=2;i++) {
      long value=StringToInteger(part[i]);
      if(value<0 || value>99999999 || (string)value!=part[i]) return false;
   }
   counter=part[2];
   return true;
}
