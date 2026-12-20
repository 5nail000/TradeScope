"""GRID-05. Append-only path blocks, compact basket checkpoints, one local writer."""
from dataclasses import replace
from itertools import takewhile

from basket_lab import Fill, ReplayState
from basket_restart import Journal, digest, pack, restore, state_bytes, unpack


def _newer(items, cut, timestamp):
    recent = list(takewhile(lambda v: timestamp(v)>cut,reversed(items)))
    return recent[::-1]


class SegmentJournal(Journal):
    """Keep archival data separate. Full analytical reports still read the entire path."""
    def __init__(self, path):
        super().__init__(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS blocks(id TEXT PRIMARY KEY, body BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS heads(head TEXT PRIMARY KEY, block TEXT NOT NULL,
                checksum TEXT NOT NULL, core BLOB NOT NULL);
        """)

    def _save(self, state, links, count, before_commit):
        head = links[-1]
        cut = state.timeline[count-1]["ms"] if count else -1
        parent = None
        if count:
            parent = self.db.execute("SELECT block FROM heads WHERE head=?", (links[count],)).fetchone()[0]
        paths = []
        cycles = []
        for i,c in enumerate(state.cycles):
            marks = _newer(c.path,cut,lambda item:item["ms"])
            actions = _newer(c.actions,cut,lambda item:item[0])
            if marks or actions:
                paths.append([i,marks,[[ms,vars(f)] for ms,f in actions]])
            cycles.append(replace(c,path=[],actions=[]))
        block = pack(dict(head=head, base=count, parent=parent, marks=state.timeline[count:], paths=paths))
        block_id = digest(block)
        core = state_bytes(replace(state,timeline=[],cycles=cycles))
        checksum = digest((head+block_id).encode()+core)
        with self.db as db:
            db.execute("INSERT OR REPLACE INTO blocks VALUES (?,?)", (block_id,block))
            db.execute("INSERT OR REPLACE INTO heads VALUES (?,?,?,?)", (head,block_id,checksum,core))
            if before_commit is not None:
                before_commit()

    def _chain(self, links, entries, count, block_id):
        # Descending cutoffs rule out self-reference and overlapping coverage.
        blocks = []
        while count:
            row = self.db.execute("SELECT body FROM blocks WHERE id=?", (block_id,)).fetchone()
            if not row or digest(row[0]) != block_id:
                return None
            b = unpack(row[0])
            left = b["base"]
            if not 0 <= left < count or b["head"] != links[count]:
                return None
            if [r["ms"] for r in b["marks"]] != [e.ms for e in entries[left:count]]:
                return None
            blocks.append(b)
            count, block_id = left,b["parent"]
        return blocks[::-1] if block_id is None else None

    def _start(self, links, entries):
        # A local research profile with few checkpoints and many quote frames.
        available = {r[0] for r in self.db.execute("SELECT head FROM heads")}
        for count in range(len(entries),0,-1):
            head = links[count]
            if head not in available:
                continue
            block_id,checksum,core = self.db.execute(
                "SELECT block,checksum,core FROM heads WHERE head=?", (head,)).fetchone()
            if digest((head+block_id).encode()+core) != checksum:
                continue
            blocks = self._chain(links,entries,count,block_id)
            if blocks is None:
                continue
            state = restore(core)
            for block in blocks:
                state.timeline.extend(block["marks"])
                for i,marks,actions in block["paths"]:
                    cycle = state.cycles[i]
                    cycle.path.extend(marks)
                    cycle.actions.extend((ms,Fill(**f)) for ms,f in actions)
            return count,state
        return 0,ReplayState()
