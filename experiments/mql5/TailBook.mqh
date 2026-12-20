// WARM-19. One connection per dispatcher. Every writer still takes the common gate.
// The cached prefix is private to this EA and valid only for the open connection.
struct SqlTime {
   int seq,g,s,r,anchor,fresh;
   string op;
   ulong opening,setup,begin,verify,write,commit,closing,total;
};
SqlTime sqlTimes[49];
int sqlUsed=0,bookDb=INVALID_HANDLE;
GrantBook localBook;
bool cached=false;

void CloseBook() {
   if(bookDb!=INVALID_HANDLE) DatabaseClose(bookDb);
   bookDb=INVALID_HANDLE;
   cached=false;
}
#ifdef WARM_ENTRY
#include "EntryProbe.mqh"
#endif

bool SaveSqlTimes() {
   string file=dir+"sql_"+(string)Role+".tsv";
   if(sqlUsed<1 || FileIsExist(file)) return false;
   int fd=FileOpen(file,FILE_WRITE|FILE_CSV|FILE_ANSI,'\t',CP_UTF8);
   if(fd==INVALID_HANDLE) return false;
   bool ok=true;
   for(int i=0;i<sqlUsed && ok;i++)
      ok=FileWrite(fd,sqlTimes[i].seq,Role,sqlTimes[i].op,sqlTimes[i].g,sqlTimes[i].s,sqlTimes[i].r,
                   sqlTimes[i].anchor,sqlTimes[i].fresh,sqlTimes[i].opening,sqlTimes[i].setup,
                   sqlTimes[i].begin,sqlTimes[i].verify,sqlTimes[i].write,sqlTimes[i].commit,
                   sqlTimes[i].closing,sqlTimes[i].total)>0;
   FileClose(fd);
   return ok;
}

bool CreateBook(int db) {
   return DatabaseExecute(db,"CREATE TABLE events(seq INTEGER PRIMARY KEY,body TEXT NOT NULL)") &&
      DatabaseExecute(db,"CREATE TABLE head(id INTEGER PRIMARY KEY CHECK(id=1),n INTEGER,tip TEXT)") &&
      DatabaseExecute(db,"INSERT INTO head VALUES(1,0,'"+identity+"')") &&
      DatabaseExecute(db,"CREATE TRIGGER keep_event BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END") &&
      DatabaseExecute(db,"CREATE TRIGGER keep_row BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable'); END") &&
      DatabaseExecute(db,"CREATE TRIGGER next_row BEFORE INSERT ON events WHEN NEW.seq!=(SELECT n+1 FROM head WHERE id=1) BEGIN SELECT RAISE(ABORT,'sequence'); END");
}

bool RecordGrant(string op,int g,int s=-1,int r=-1,string proof="-") {
   string path=dir+"grants.sqlite";
   bool create=(op=="open" && g==1);
   if(sqlUsed>=ArraySize(sqlTimes) || create==FileIsExist(path) || !Safe() ||
      !TerminalInfoInteger(TERMINAL_CONNECTED)) return false;
   bool fresh=(bookDb==INVALID_HANDLE);
#ifdef WARM_ENTRY
   if(Role<10 && (fresh || cached || !prepared || op!="enter" ||
      entries[entryCount].gen!=g || entries[entryCount].slot!=s || Role!=r)) return false;
#endif
   bool resume=!fresh && cached && op!="open";
   int anchor=resume?localBook.count:0;
   ulong t0=GetMicrosecondCount();
   if(fresh) bookDb=DatabaseOpen(path,DATABASE_OPEN_READWRITE|(create?DATABASE_OPEN_CREATE:0));
   ulong t1=GetMicrosecondCount();
   if(bookDb==INVALID_HANDLE) return false;
   bool ok=!fresh || DatabaseExecute(bookDb,"PRAGMA synchronous=FULL");
   ulong t2=GetMicrosecondCount();
   if(ok) ok=DatabaseTransactionBegin(bookDb);
   if(ok && create) ok=CreateBook(bookDb);
   ulong t3=GetMicrosecondCount();
   if(ok) ok=ReadBook(bookDb,localBook,resume);
   ulong t4=GetMicrosecondCount();
   if(ok) ok=WriteBook(bookDb,localBook,op,g,s,r,proof);
   ulong t5=GetMicrosecondCount();
   if(ok) ok=DatabaseTransactionCommit(bookDb);
   ulong t6=GetMicrosecondCount();
   if(!ok) {
      DatabaseTransactionRollback(bookDb);
      CloseBook();
      return false;
   }
   cached=true;
   if(Role<10 || (Role==10 && op=="verdict")) CloseBook();
   ulong t7=GetMicrosecondCount();
   int i=sqlUsed++;
   sqlTimes[i].seq=localBook.count; sqlTimes[i].g=g; sqlTimes[i].s=s; sqlTimes[i].r=r;
   sqlTimes[i].op=op; sqlTimes[i].anchor=anchor; sqlTimes[i].fresh=fresh?1:0;
   sqlTimes[i].opening=t1-t0; sqlTimes[i].setup=t2-t1; sqlTimes[i].begin=t3-t2;
   sqlTimes[i].verify=t4-t3; sqlTimes[i].write=t5-t4; sqlTimes[i].commit=t6-t5;
   sqlTimes[i].closing=t7-t6; sqlTimes[i].total=t7-t0;
#ifdef WARM_ENTRY
   if(Role<10) {
      // The SQL trace reports actual stage work only. Time waiting for the gate is separate.
      entries[entryCount].sqlStart=t2; entries[entryCount].sqlEnd=t7;
      sqlTimes[i].fresh=1;
      sqlTimes[i].opening=entries[entryCount].opened-entries[entryCount].start;
      sqlTimes[i].setup=entries[entryCount].configured-entries[entryCount].opened;
      sqlTimes[i].total=sqlTimes[i].opening+sqlTimes[i].setup+(t7-t2);
   }
#endif
   return true;
}

bool FinishBook() {
   if(bookDb==INVALID_HANDLE || !cached || Role!=11 || localBook.count!=49) return false;
   GrantBook full;
   ulong started=GetMicrosecondCount();
   if(!ReadBook(bookDb,full) || full.count!=49 || full.tip!=localBook.tip || full.g!=2 ||
      full.owner[0]!=-1 || full.owner[1]!=-1) return false;
   for(int r=0;r<10;r++)
      if(!full.issued[r]) return false;
   ulong us=GetMicrosecondCount()-started;
   return WriteMark("audited",full.tip+":"+(string)us);
}
