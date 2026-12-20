string Digest(string body) {
   uchar src[],key[],out[];
   int n=StringToCharArray(body,src,0,WHOLE_ARRAY,CP_UTF8);
   if(n<=1 || ArrayResize(src,n-1)!=n-1) return "";
   if(CryptEncode(CRYPT_HASH_SHA256,src,key,out)!=32) return "";
   string hex="";
   for(int i=0;i<32;i++) hex+=StringFormat("%02X",(int)out[i]);
   return hex;
}

string Seal(string body) {
   string hash=Digest(body);
   return hash=="" ? "" : body+"|"+hash;
}

string Unseal(string text) {
   int p=StringFind(text,"|");
   if(p<1 || p+65!=StringLen(text)) return "";
   string body=StringSubstr(text,0,p);
   return Digest(body)==StringSubstr(text,p+1) ? body : "";
}
