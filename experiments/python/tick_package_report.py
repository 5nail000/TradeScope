"""TICKS-14. Only temporary synthetic streams and test subprocesses."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
import json
from multiprocessing import get_context, parent_process
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from stage_report import check
from tick_anchor_store import evaluate_stored, load, provision, transfer
from tick_anchors_report import EDGE, save, source, start
from tick_excursions import Position
from tick_package import pack, recover, stage_batch
from tick_recovery import FIRST, connect
from tick_versions import sealed_view


def writer(files, point, deferred, shared):
    if parent_process() is None:
        raise RuntimeError("Test child required")

    def cut(stage):
        if stage == point:
            os._exit(88)

    path, mark, store = files
    stage_batch(store, (path, mark, source()), load(store), (source("4"), source()), cut)
    if point == "reserved":
        os._exit(88)
    recover(*files, hook=cut, defer_verdict=deferred, shared=shared)


def interrupt(files, point, deferred=False, shared=False):
    proc = get_context("spawn").Process(target=writer, args=(files, point, deferred, shared))
    proc.start()
    try:
        proc.join(45)
        check(proc.exitcode == 88, "Writer did not reach checkpoint")
    finally:
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def cold(files, expected, deferred=False, shared=False):
    # The independent interpreter sees no parent objects and receives no quotes.
    script = Path(__file__).with_name("tick_package.py").resolve()
    options = ["--shared-pages"] if shared else ["--defer-verdict"] if deferred else []
    proc = subprocess.run([sys.executable, "-B", script, *options, *files], capture_output=True,
                          text=True, timeout=45, cwd=files[0].parent)
    code = 0 if expected in ("recovered", "already_confirmed") else 2
    check((proc.returncode, proc.stdout.strip()) == (code, expected),
          f"Expected {expected}, got {proc.stdout} {proc.stderr}")
    return proc.stdout.strip()


def report(deferred=False, shared=False):
    positions = [Position(k, symbol, "SELL", Decimal(100), Decimal(1), FIRST, end, 0, 0)
                 for k, symbol, end in (("before", "S", EDGE), ("hit", "S", EDGE+1),
                                        ("peer", "T", EDGE+1))]
    advisers = {p.key: "one" for p in positions}
    results = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        peer = start(folder, "peer", replace(source(), symbol="T", role=1))
        peer_store = folder/"peer-proof.sqlite"
        peer_head = provision(peer_store, peer)
        for point in ("packet_written", "reserved", "written_1", "updated", "committed"):
            journal = start(folder, point, source())
            store = folder/(point+"-proof.sqlite")
            files = (*journal[:2], store)
            initial = provision(store, journal)
            saved = save(journal)
            interrupt(files, point, deferred, shared)
            peer_head = transfer(peer_store, peer_head)

            def sample(reason):
                s = evaluate_stored(positions, advisers, {"S": journal, "T": peer},
                                    {"S": store, "T": peer_store})
                status = s["coverage"]["S"]
                check(status.get("error", status["status"]) == reason, "Wrong store status")
                check(s["coverage"]["T"]["status"] == "verified" and "peer" in s["eligible"],
                      "Other instrument was affected")
                return s["eligible"]

            if point == "packet_written":
                check(load(store) == initial and save(journal) == saved, "Reservation torn")
                check(cold(files, "MissingPackage", deferred, shared) and sample("verified") == ["before", "hit", "peer"],
                      "Uncommitted batch affected history")
                results[point] = "unchanged"
                continue
            if point != "committed":
                check(sample("PendingUpdate") == ["peer"], "Premature recovery")
                transfer(store, load(store))
            if point == "updated":
                for path, content in zip(files[:2], saved):
                    path.write_bytes(content)
                pending = load(store)
                with closing(connect(store)) as db:
                    raw = db.execute("SELECT body FROM package").fetchone()[0]
                controls = [(None, "MissingPackage"), (raw[:-1], "InvalidPackage"),
                            (pack(source(), 1, (source("2"), source())), "DifferentBranch")]
                results["blocked"] = []
                for packet, expected in controls:
                    with closing(connect(store)) as db, db:
                        db.execute("DELETE FROM package")
                        if packet is not None:
                            db.execute("INSERT INTO package VALUES(1,?)", (packet,))
                    results["blocked"].append(cold(files, expected, deferred, shared))
                    check(sample("PendingUpdate") == ["peer"] and load(store) == pending
                          and save(journal) == saved, "Failed attempt changed the history")
                with closing(connect(store)) as db, db:
                    db.execute("UPDATE package SET body=?", (raw,))
            results[point] = cold(files, "already_confirmed" if point == "committed" else "recovered", deferred, shared)
            check(sample("conflict") == ["before", "peer"], "Disputed tick was lost")
            _, verdict, _ = sealed_view(*journal)
            check(verdict["arrivals"] == 3 and set(verdict["conflicts"]) == {EDGE}, "Wrong chain")
            stable = tuple(p.read_bytes() for p in files)
            cold(files, "already_confirmed", deferred, shared)
            check(stable == tuple(p.read_bytes() for p in files), "Duplicate replay wrote files")
    return results


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
