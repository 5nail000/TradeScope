"""Dialog 006. Offline envelope v1 candidate; no HTTP listener or MT5 access."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import sqlite3

MAX_BODY = 128 * 1024
MAX_ACK = 1024
MAX_ITEMS = 256
ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
UINT = re.compile(r"(?:0|[1-9][0-9]{0,19})")
VOLUME = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,8})?")


class Reject(ValueError):
    pass


def require(ok, code="invalid"):
    if not ok:
        raise Reject(code)


def fields(obj, keys):
    require(type(obj) is dict and obj.keys() == set(keys.split()))


def distinct(pairs):
    result = {}
    for k,v in pairs:
        require(k not in result, "duplicate_key")
        result[k] = v
    return result


def decode(raw, limit):
    require(type(raw) is bytes and 0 < len(raw) <= limit, "size")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=distinct)
    except Reject:
        raise
    except (ValueError, RecursionError):
        raise Reject("syntax") from None


def encode(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()


def identifier(v):
    require(type(v) is str and ID.fullmatch(v), "id")


def uint(v):
    require(type(v) is str and UINT.fullmatch(v) and int(v) < 2**64, "uint64")


def validate(item, *, version=1):
    fields(item, "id seq elapsed_us kind payload")
    identifier(item["id"])
    uint(item["seq"])
    uint(item["elapsed_us"])
    p = item["payload"]
    if version==2 and item["kind"] in ("symbol_health","symbol_gap"):
        health = item["kind"]=="symbol_health"
        fields(p,"stream symbol clock " + ("formed_ms latest_tick_ms since_ms until_ms" if health
                                           else "from_ms until_ms reason"))
        require(p["stream"]=="ticks" and p["clock"]=="broker_ms","scope")
        symbol_id(p["symbol"])
        if health:
            uint(p["formed_ms"])
            if p["latest_tick_ms"] is not None:
                uint(p["latest_tick_ms"])
        else:
            require(p["reason"] in ("restart","overflow","timeout","incomplete"),"reason")
        a,b = p["since_ms" if health else "from_ms"],p["until_ms"]
        for value in (a,b):
            if value is not None:
                uint(value)
        if health:
            require((a is None)==(b is None),"incomplete interval")
        if a is not None and b is not None:
            require(int(a)<int(b),"interval")
    elif item["kind"] == "deal_ref":
        fields(p, "deal order position lots broker_ms")
        for key in ("deal", "order", "position", "broker_ms"):
            uint(p[key])
            require(p[key] != "0")
        lots = p["lots"]
        require(type(lots) is str and VOLUME.fullmatch(lots) and any(c in "123456789" for c in lots), "volume")
    elif item["kind"] == "health":
        fields(p, "connected activity queue_bytes latest_tick_ms")
        require(type(p["connected"]) is bool)
        require(p["activity"] in ("closed","active","unknown"))
        require(type(p["queue_bytes"]) is int and 0 <= p["queue_bytes"] <= 32*1024*1024)
        if p["latest_tick_ms"] is not None:
            uint(p["latest_tick_ms"])
    elif item["kind"] == "gap":
        fields(p, "stream reason from_us until_us")
        require(p["stream"] in ("deal_ref","ticks","request","position","health"))
        require(p["reason"] in ("overflow","restart","timeout","incomplete"))
        for k in ("from_us","until_us"):
            uint(p[k])
        require(int(p["from_us"]) <= int(p["until_us"]) <= int(item["elapsed_us"]))
    else:
        raise Reject("kind")


def symbol_id(symbol):
    require(type(symbol) is str and 0<len(symbol)<=64 and symbol.isprintable()
            and symbol==symbol.strip(),"symbol")


def parse(raw, *, version=1):
    obj = decode(raw, MAX_BODY)
    require(version in (1, 2) and type(obj) is dict and type(obj.get("v")) is int
            and obj["v"] == version, "schema")
    fields(obj, "v account agent session packet events" + (" assignment" if version == 2 else ""))
    if version == 2:
        uint(obj["assignment"])
        require(obj["assignment"] != "0", "assignment")
    for k in ("account","agent","session","packet"):
        identifier(obj[k])
    events = obj["events"]
    require(type(events) is list and 0 < len(events) <= MAX_ITEMS, "count")
    for item in events:
        validate(item,version=version)
    for k in ("id","seq"):
        require(len({i[k] for i in events}) == len(events), "duplicate_item")
    return obj


def receipt(packet, digest):
    ids = {k:packet[k] for k in ("v","account","agent","session","packet")}
    if packet["v"] == 2:
        ids["assignment"] = packet["assignment"]
    return ids | dict(status="committed", count=len(packet["events"]), sha256=digest)


def accepted(raw, status, reply, *, version=1):
    """Call only after an authenticated response on the same connection."""
    if status != 200:
        return False
    try:
        result = decode(reply, MAX_ACK)
        expected = receipt(parse(raw, version=version), sha256(raw).hexdigest())
        if not isinstance(result, dict) or result.keys() != expected.keys():
            return False
        return all(type(result[k]) is type(v) and result[k] == v for k,v in expected.items())
    except Reject:
        return False


@dataclass(frozen=True)
class Principal:
    account: str
    agent: str
    enabled: bool = True


class Inbox:
    """One local writer, immutable event bodies. Identity comes from an external verifier."""
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS packets(
            account TEXT,agent TEXT,session TEXT,packet TEXT,digest TEXT,
            PRIMARY KEY(account,agent,session,packet));
        CREATE TABLE IF NOT EXISTS observations(
            account TEXT,agent TEXT,session TEXT,id TEXT,seq TEXT,body BLOB,
            PRIMARY KEY(account,agent,session,id), UNIQUE(account,agent,session,seq));
        CREATE TABLE IF NOT EXISTS membership(
            account TEXT,agent TEXT,session TEXT,packet TEXT,id TEXT,
            PRIMARY KEY(account,agent,session,packet,id));
        """)

    def close(self):
        self.db.close()

    def commit(self, principal, raw, *, interrupt=None):
        require(isinstance(principal, Principal) and principal.enabled, "denied")
        packet = parse(raw)
        key = packet["account"], packet["agent"], packet["session"]
        require(key[:2] == (principal.account,principal.agent), "denied")
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            digest = self._insert(db, packet, raw)
            if interrupt == "before":
                raise InterruptedError("before commit")
        if interrupt == "after":
            raise InterruptedError("lost reply")
        return encode(receipt(packet, digest))

    @staticmethod
    def _insert(db, packet, raw):
        """Caller owns the write transaction and has verified scope."""
        key = packet["account"], packet["agent"], packet["session"]
        pk = (*key,packet["packet"])
        digest = sha256(raw).hexdigest()
        old = db.execute("SELECT digest FROM packets WHERE account=? AND agent=? AND session=? AND packet=?",
                         pk).fetchone()
        if old:
            require(old[0] == digest, "packet_conflict")
        else:
            db.execute("INSERT INTO packets VALUES (?,?,?,?,?)", (*pk,digest))
            for item in packet["events"]:
                body = encode(item)
                previous = db.execute("""SELECT body FROM observations WHERE account=? AND agent=?
                    AND session=? AND (id=? OR seq=?)""", (*key,item["id"],item["seq"])).fetchall()
                if previous:
                    require(previous == [(body,)], "observation_conflict")
                else:
                    db.execute("INSERT INTO observations VALUES (?,?,?,?,?,?)",
                               (*key,item["id"],item["seq"],body))
                db.execute("INSERT INTO membership VALUES (?,?,?,?,?)", (*pk,item["id"]))
        return digest


def condition(*, stale, connected, activity, fresh_tick):
    if stale:
        return "missing_heartbeat"
    if not connected:
        return "disconnected"
    if activity == "closed":
        return "schedule_conflict" if fresh_tick else "closed_session"
    return "ticks_received" if fresh_tick else "no_recent_quotes"


def example():
    return dict(v=1,account="lab",agent="observer-B",session="run-1",packet="pkt-1",events=[
        dict(id="e1",seq="1",elapsed_us="55000",kind="deal_ref",
             payload=dict(deal="9007199254740993",order="144",position="33",lots="0.10",broker_ms="1780473600123")),
        dict(id="e2",seq="2",elapsed_us="56000",kind="gap",
             payload=dict(stream="ticks",reason="timeout",from_us="100",until_us="55500")),
        dict(id="e3",seq="3",elapsed_us="57000",kind="health",
             payload=dict(connected=True,activity="unknown",queue_bytes=400,latest_tick_ms=None))
    ])


if __name__ == "__main__":
    from contextlib import closing
    raw = encode(example())
    with closing(Inbox(":memory:")) as box:
        ack = box.commit(Principal("lab","observer-B"),raw)
        print(raw.decode())
        print(ack.decode())
        assert accepted(raw,200,ack)
