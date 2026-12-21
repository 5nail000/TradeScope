"""Compare local SQLite growth for full and shared histories. Only synthetic USD deals."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from tickmill_dashboard import imported_snapshot
from order_timing import PROFILE
import tickmill_store as store


def fixture(orders=False):
    deals = []
    for i in range(14161):
        day = i * 326 // 14161
        entry = dict(ticket=str(i*2+1), order=str(i*2+1), time_msc=1704067200000+day*86400000+i*2,
                     type=0, entry=0, position_id=str(i+1), magic=str(i % 148), reason=3,
                     volume=0.1, price=1.01, commission=-0.1, profit=0, fee=0, swap=0,
                     symbol=f"TEST{i % 30}")
        exit_id = str(i*2+2)
        deals.extend([entry, dict(entry, ticket=exit_id, order=exit_id, time_msc=entry["time_msc"]+1,
                                  type=1, entry=1, price=1.02, profit=0.2)])
    data = dict(profile="tickmill-demo-history-v1", server="Tickmill-Demo", currency="USD",
                deals=deals, positions=[], balance="0", equity="0", credit="0",
                source_ref="f"*64, captured="2024-12-01T00:00:00+00:00", build=0, orders=len(deals))
    if orders:
        data.update(profile=PROFILE, order_rows=[
            dict(ticket=d["order"], position_id=d["position_id"], position_by_id="0",
                 magic=d["magic"], reason=d["reason"], type=d["type"], state=4,
                 time_setup_msc=d["time_msc"], time_done_msc=d["time_msc"],
                 volume_initial=d["volume"], volume_current=0, symbol=d["symbol"])
            for d in deals])
    first = imported_snapshot(data, orders=orders)
    second = dict(first, captured="2024-12-01T00:00:01+00:00")
    deposit = dict(deals[-1], ticket="28323", type=2, commission=0, profit=1)
    third = imported_snapshot(dict(data, deals=deals+[deposit], balance="1", equity="1",
                                   captured="2024-12-01T00:00:02+00:00"), orders=orders)
    return data["profile"], (first, second, third)


def measure(orders=False):
    profile, versions = fixture(orders)
    with TemporaryDirectory() as folder, closing(store.connect(Path(folder)/"sample.sqlite")) as db:
        size = db.execute("PRAGMA page_size").fetchone()[0]
        def allocated():
            return db.execute("PRAGMA page_count").fetchone()[0]*size

        for index, model in enumerate(versions):
            before = allocated()
            saved = store.publish(db, profile, model)
            key = store.identity(saved)
            physical = db.execute("SELECT count(*) FROM bookings WHERE snapshot=?", (key,)).fetchone()[0]
            shared = db.execute("SELECT count(*) FROM day_refs WHERE snapshot=?", (key,)).fetchone()[0]
            assert saved == model and len(saved["importedDays"]) == 326
            assert shared == (0, 326, 325)[index]
            assert physical == (28322, 0, model["importedDays"][max(model["importedDays"])]["count"]+1)[index]
            print("synthetic", profile, index+1, "added bytes", allocated()-before,
                  "bookings", physical, "shared days", shared)
        for model in versions:
            assert store.read(db, store.identity(model)) == model
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


if __name__ == "__main__":
    measure()
    measure(orders=True)
