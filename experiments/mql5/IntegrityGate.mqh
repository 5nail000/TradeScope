// WARM-12. Trusted digests of the fixed LOAD-03 archive. Not a live feed policy.
// Seven tab-separated fields per row, CRLF, MQL FileWrite numeric formatting.
const string referenceHash[10]={
   "E6B29EE526A85ECF68490A86F8774BCB985F965F5E0AE5468F34003C651D3CD3",
   "F21559F8BB7EFF4644902C169EBFF8B66F423DC4B2648D11231FBEA025E0E705",
   "41C3B1B84AD870037F34946B4DF1D2869CA474A1AADDE142164015F722AA9BAB",
   "85F0E4E922E044D423E5BC533BCD1B6DE5084D65D1F315B2F5BA12687666A762",
   "E03A279CBE41F6FB9FDCE7D361418A091C65C59024202557135EF7CF93F1AC74",
   "4C7753E835F2CFEB72639D39CAE8B4C9831E50BEA5A3ED8F7FB104426AB62BB9",
   "44393D264A9D183B547E548CF5BD79893FCF1D83018152EF4DC2B6D142BB895E",
   "F6C87D1BD631ADCE46EE05F0D80B0F211696A3A99AEE4D788158FA05173165AC",
   "42599D12A213B595A8A854D985D00278F97661D6F250ABD7B622A8AF65B0F3AC",
   "19731164099EF14D4C0D3EDEFB03A0EE7000971F46DA27981581FED06D923204"
};
string offer="";
int roundId=1,decided=0;
bool checkedRole[10];

string Binding(int gen,int s,int r) {
   return Tag(gen,s,r)+":"+symbols[r]+":"+(string)first+":"+(string)last+":"+(string)expected[r]+":";
}
string Payload(int gen,int s,int r) { return dir+"data_"+Tag(gen,s,r)+".tsv"; }
string FileHash(int fd) {
   ulong size=FileSize(fd);
   if(size<1 || size>131072) return "";
   uchar bytes[],key[],hash[];
   if(FileReadArray(fd,bytes,0,(int)size)!=size || CryptEncode(CRYPT_HASH_SHA256,bytes,key,hash)!=32) return "";
   string hex="";
   for(int i=0;i<32;i++) hex+=StringFormat("%02X",(int)hash[i]);
   return hex;
}
bool PreparePayload(int gen,int slot) {
   string file=Payload(gen,slot,Role);
   if(FileIsExist(file)) return false;
   int fd=FileOpen(file,FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
   if(fd==INVALID_HANDLE) return false;
   for(int i=0;i<ArraySize(ticks);i++) {
      MqlTick t=ticks[i];
      // Perturb the copy only. Keep the source trace untouched for independent audit.
      if(Scenario==1 && gen==1) {
         if(Role==0 && i==1) t.bid-=_Point;
         if(Role==1 && (i==111 || i==112)) t=ticks[223-i];  // same timestamp
         if(Role==2 && i==1) t.flags^=2;
         if(Role==3 && i==1) t=ticks[0];
         if(Role==4 && (i==1 || i==2)) t=ticks[3-i];
         if(Role==5 && i==1) t.volume++;
         if(Role==6 && i==1) t.time_msc++;
         if(Role==7 && i==279) t=ticks[278]; // repeated tick within a millisecond
      }
      if(!FileWrite(fd,t.time_msc,t.bid,t.ask,t.last,t.flags,t.volume,t.volume_real)) {
         FileClose(fd); return false;
      }
   }
   FileClose(fd);
   fd=FileOpen(file,FILE_READ|FILE_BIN);
   if(fd==INVALID_HANDLE) return false;
   string hash=FileHash(fd);
   FileClose(fd);
   if(hash=="") return false;
   offer=Binding(gen,slot,Role)+hash;
   if(Scenario==2 && Role==0) {
      // Bad transport digest first. On retry the bytes match but the offer is stale.
      if(gen==1) offer=Binding(gen,slot,Role)+StringSubstr(hash,1)+StringSubstr(hash,0,1);
      else offer=Binding(1,slot,Role)+hash;
   }
   return true;
}
int PickRole() {
   int best=-1;
   for(int r=0;r<10;r++) {
      if(checkedRole[r] || slots[0]==r || slots[1]==r) continue;
      if(best==-1 || priority[r]<priority[best]) best=r;
   }
   return best;
}
bool BeginRound() {
   ArrayInitialize(checkedRole,false);
   ArrayInitialize(ready,false);
   accepted=0; decided=0;
   if(roundId==2 && !WriteMark("gap","1:2")) return false;
   if(!WriteMark("queue",Queue(roundId,-1,-1)) || !WriteMark("epoch",(string)roundId)) return false;
   Log("round",roundId);
   return true;
}
int ContentReason(string proof,string prefix,string actual,int r) {
   int reason=0;
   if(actual=="") reason=1;
   else if(StringFind(proof,prefix)!=0) reason=2;
   else if(proof!=prefix+actual) reason=3;
   else if(actual!=referenceHash[r]) reason=4;
   return reason;
}
#ifndef WARM_SPLIT
bool Decide(int s,int r) {
   string key=Tag(roundId,s,r);
   ulong begin=GetMicrosecondCount();
   string proof=Mark("offer_"+key);
   int fd=FileOpen(Payload(roundId,s,r),FILE_READ|FILE_BIN);
   string actual=fd==INVALID_HANDLE?"":FileHash(fd);
   string prefix=Binding(roundId,s,r);
   int reason=ContentReason(proof,prefix,actual,r);
   if(!Safe() || !TerminalInfoInteger(TERMINAL_CONNECTED) || !Admit(roundId,s,r)) reason=5;
   // Publish a content-bound decision under the same queue gate and file handle.
   bool saved=WriteMark((reason==0?"verified_":"rejected_")+key,
                        (string)reason+":"+prefix+actual);
   if(fd!=INVALID_HANDLE) FileClose(fd);
   if(!saved) return false;
   Log("verify",roundId,s,r,(long)(GetMicrosecondCount()-begin));
   checkedRole[r]=true; decided++;
   if(reason==0) {
      ready[r]=true; accepted++;
      Log("accept",roundId,s,r,expected[r]);
   } else Log("reject",roundId,s,r,reason);
   return true;
}
bool VerifySchedule() {
   if(!armed) {
      if(!Guarded() || Busy(0) || Busy(1) || FileIsExist(dir+"queue.txt") || !BeginRound()) return false;
      armed=true;
   }
   if(!Guarded() || Mark("epoch")!=(string)roundId || Mark("queue")!=Queue(roundId,slots[0],slots[1])) return false;
   bool changed=false;
   for(int s=0;s<2;s++) {
      if(Busy(s)) continue;
      int r=slots[s];
      if(r>=0) {
         if(Mark("candidate_"+Tag(roundId,s,r))!=(string)expected[r]) continue;
         if(!Decide(s,r)) return false;
         slots[s]=-1; changed=true;
      }
      int next=PickRole();
      if(next>=0) {
         slots[s]=next; changed=true;
         Log("grant",roundId,s,next,priority[next]);
      }
   }
   if(changed && !WriteMark("queue",Queue(roundId,slots[0],slots[1]))) return false;
   if(decided==10) {
      Log("summary",roundId,-1,-1,accepted);
      if(accepted<10 && roundId==1) {
         roundId++;
         return BeginRound();
      }
      if(!WriteMark("finish",accepted==10?"verified":"incomplete")) return false;
      Log(accepted==10?"complete":"incomplete",roundId,-1,-1,accepted);
      ExpertRemove();
   }
   return true;
}
#endif
