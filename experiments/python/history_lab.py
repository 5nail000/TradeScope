"""Build only the five built-in synthetic lessons. No external inputs or network."""
import argparse
from pathlib import Path

import history_archive
import history_money
import history_prices
import history_response
import history_stops
from tickmill_dashboard import render

ROOT = Path(__file__).resolve().parents[2]/"prototype"
OUT = ROOT/"dist"/"history-lab"


def page(model):
    if model.get("synthetic") is not True:
        raise ValueError("Expected a synthetic lesson")
    html = render(dict(model,labPage=True))
    return (html.replace("Tickmill Demo","DEMO / SYNTHETIC DATA")
            .replace("Tickmill-Demo","SYNTHETIC").replace("TICKMILL · DEMO","SYNTHETIC")
            .replace("Две выгрузки совпали. Суммы сверены с терминалом.",
                     "Учебный набор. Расчёт на синтетических операциях.")
            .replace("Two matching reads, reconciled against the terminal.",
                     "Synthetic data. No terminal connection."))


def documents():
    day, corrected = history_archive.lessons()
    orders = dict(history_prices.lesson(),previewOrders=False,previewOverview=True)
    return {"index.html":(ROOT/"src"/"pages"/"history-lab.html").read_text(encoding="utf-8"),
            "day.html":page(day), "day-corrected.html":page(corrected),
            "risk.html":page(dict(history_money.lesson(), rolloverExample=history_money.rollover_example())),
            "execution.html":page(orders), "stops.html":page(history_stops.lesson()),
            "response.html":page(history_response.lesson())}


def build(check=False):
    files = documents()
    if not check:
        OUT.mkdir(parents=True,exist_ok=True)
    for name,html in files.items():
        target = OUT/name
        raw = html.encode("utf-8")
        if check:
            if not target.is_file() or target.read_bytes()!=raw:
                raise ValueError(f"Missing or stale build: {name}")
        else:
            target.write_bytes(raw)
        print(name,len(raw))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    build(parser.parse_args().check)
