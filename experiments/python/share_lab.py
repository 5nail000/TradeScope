"""SHARE-01. Synthetic disclosure review. Nothing is sent or published."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re


@dataclass(frozen=True)
class Entry:
    uid: str
    time: str
    symbol: str
    hundredths: int
    cents: int
    private: str


def sample():
    rows = [Entry(f"PRIVATE_ID_{i}","2026-01-05 10:00","EURUSD",10,amount,"PRIVATE_NOTE")
            for i,amount in enumerate((22000,17000,-9000,11000,5600,1500))]
    rows.append(Entry("PRIVATE_RARE","2026-01-09 17:43","XAUUSD",37,-73129,"PRIVATE_INSIDE"))
    rows.append(Entry("PRIVATE_OTHER","2026-01-10 01:23","USDJPY",57,912345,"PRIVATE_OUTSIDE"))
    return rows


def review(source, selected, profile, previous=()):
    """Local only. Prior sets use stable internal keys, never part of report bytes."""
    if profile not in ("detail","broad"):
        raise ValueError("Invalid profile")
    index = {}
    for row in source:
        if not row.uid or index.setdefault(row.uid,row) != row:
            raise ValueError("Conflicting observation")
    keys = frozenset(selected)
    if not keys or not keys <= index.keys():
        raise ValueError("Unknown selection")
    rows = [index[k] for k in sorted(keys)]
    for r in rows:
        if (type(r.cents) is not int or type(r.hundredths) is not int or r.hundredths <= 0
                or r.symbol not in ("EURUSD","XAUUSD","USDJPY")
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}",r.time)):
            raise ValueError("Unexpected value")
        datetime.strptime(r.time,"%Y-%m-%d %H:%M")
    counts = Counter((r.time,r.symbol,r.hundredths) for r in rows)
    risks = []
    for earlier in previous:
        other = frozenset(earlier)
        if keys & other:
            risks.append((len(keys & other),len(keys-other),len(other-keys)))
    small = len(rows)<5
    return dict(rows=tuple(rows), profile=profile, unique=sum(n==1 for n in counts.values()),
                overlaps=risks, small=small, blocked=profile=="broad" and (small or bool(risks)),
                net=sum(r.cents for r in rows))


def money(value):
    return f"{'-' if value<0 else ''}{abs(value)//100:,}.{abs(value)%100:02d}".replace(","," ")


def page(title,body):
    return ("""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>TradeScope · Synthetic</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0c141f;color:#e7edf7;font:16px/1.5 system-ui,sans-serif}
main{width:min(94%,880px);margin:5vh auto;padding:1rem}
header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
b{color:#61debe}small{color:#9eafc6;font-weight:600;letter-spacing:.06em}
h1{font-size:clamp(23px,4vw,36px);line-height:1.15;letter-spacing:-.03em}
section{background:#142335;border:1px solid #263d54;padding:1.25rem;border-radius:14px;margin:1rem 0}
strong{font-variant-numeric:tabular-nums;font-size:1.5rem;display:block;margin:.4rem 0}
p{margin:.5rem 0;color:#bdcce1}aside{color:#ffc991;border-left:3px solid #ecae64;padding-left:1rem}
div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:1rem}
article{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{text-align:right;white-space:nowrap;padding:.6rem;border-bottom:1px solid #30445a}
th{color:#9eafc6}td:first-child,th:first-child{text-align:left}
</style><main><header><b>TradeScope</b><small>ДЕМО · SYNTHETIC DATA</small></header><h1>"""
            +title+"</h1>"+body+"</main></html>").encode("utf-8")


def render(source,selected,profile,previous=()):
    r = review(source,selected,profile,previous)
    if r["blocked"]:
        raise ValueError("Small or overlapping release")
    if profile=="broad":
        floor = r["net"]//50000*500
        size = len(r["rows"])//5*5
        return page("Сводка · Summary", f"""<section>Операции / Trades<strong>{size}–{size+4}</strong>
Итог / Net, USD<strong>[{floor}, {floor+500})</strong></section>
<p>Верхняя граница суммы исключена. Upper monetary bound excluded.</p>
<aside>Обобщение не гарантирует анонимности. Aggregation cannot guarantee anonymity.</aside>""")
    rows = "".join(f"<tr><td>{item.time}</td><td>{item.symbol}</td><td>{money(item.hundredths)}</td>"
                   f"<td>{money(item.cents)}</td></tr>" for item in sorted(r["rows"],key=lambda x:x.time))
    return page("Операции · Trades",f"""<aside>Детали могут раскрыть сделку. Details can identify a trade.</aside>
<section>Итог / Net, USD<strong>{money(r["net"])}</strong><article><table>
<tr><th>Время / Time</th><th>Символ / Asset</th><th>Лоты / Lots</th><th>USD</th></tr>
{rows}</table></article></section>""")


def owner_preview():
    rows = sample()
    base = {r.uid for r in rows[:6]}
    full = base | {rows[6].uid}
    a = review(rows,full,"detail")
    b = review(rows,base,"detail",[full])
    broad = review(rows,full,"broad")
    first = broad["net"]//50000*500
    return page("Что видно получателю · Disclosure review",f"""
<p>Только для владельца · Owner only</p>
<div><section><b>01 · Подробный / Detailed</b>
<strong>{money(a['net'])} USD</strong><p>Дата и минута, инструмент, объём, результат каждой сделки.</p>
<p>Date, minute, asset, volume and individual results.</p>
<aside>Уникальных сочетаний / Unique combinations · {a['unique']}</aside></section>
<section><b>02 · Сводка / Summary</b><strong>[{first}, {first+500}) USD</strong>
<p>5–9 операций. Точные значения и отдельные строки исключены.</p>
<p>5–9 trades. No individual records or exact totals.</p>
<aside>Анонимность не гарантирована. Residual risk remains.</aside></section></div>
<section><small>ПЕРЕСЕЧЕНИЕ · OVERLAP</small><h2>Разность двух итогов раскрывает сделку</h2>
<p>В обоих файлах совпадают {b['overlaps'][0][0]} операций. Только в первом есть ещё одна.</p>
<strong>{money(a['net'])} − {money(b['net'])} = {money(a['net']-b['net'])} USD</strong>
<p>One extra trade can be identified by subtracting two totals.</p></section>
<aside>Повторная сводка с пересечением заблокирована в модели. Overlapping summary blocked in this demo.</aside>""")


if __name__=="__main__":
    target = Path(__file__).resolve().parents[1]/"preview"/"TradeScope-Disclosure.html"
    target.write_bytes(owner_preview())
    local = target.parents[2]/"private"/"share-lab"
    local.mkdir(parents=True,exist_ok=True)
    rows = sample()
    for profile,size in (("detail",7),("detail",6),("broad",7)):
        keys = [r.uid for r in rows[:size]]
        (local/f"{profile}-{size}.html").write_bytes(render(rows,keys,profile))
