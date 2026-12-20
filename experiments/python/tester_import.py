"""POC-012: local, non-executing reader for single-test HTML. No terminal access."""
import argparse
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re

LABELS = {
    "ru": ("Время Сделка Символ Тип Направление Объем Цена Ордер Комиссия Своп Прибыль Баланс Комментарий",
           "Валюта:", "Чистая прибыль:", "Всего сделок:", "Начальный депозит:", "Период:", "Советник:"),
    "en": ("Time Deal Symbol Type Direction Volume Price Order Commission Swap Profit Balance Comment",
           "Currency:", "Total Net Profit:", "Total Deals:", "Initial Deposit:", "Period:", "Expert:")
}


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).replace("ё", "е").split()))
            self.cell = None
        elif tag == "tr":
            if self.row and any(self.row):
                self.rows.append(self.row)
            self.row = self.cell = None


def number(text):
    if not re.fullmatch(r"[+-]?(?:\d{1,3}(?: \d{3})+|\d+)(?:[.,]\d+)?", text):
        raise ValueError("unsupported numeric format")
    return D(text.replace(" ", "").replace(",", "."))


def parse(raw):
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    source = raw.decode(encoding)
    if re.search(r"<(?:\?xml|Workbook\b)|optimization results|результаты оптимизации", source, re.I):
        raise ValueError("optimization or XML")
    parser = Table()
    parser.feed(source)
    parser.close()
    headers = [(i, lang) for i, row in enumerate(parser.rows) for lang, labels in LABELS.items()
               if row == labels[0].split()]
    if len(headers) != 1:
        raise ValueError("unknown locale or deal columns")
    index, lang = headers[0]
    _, unit, net, count, deposit, period, expert = LABELS[lang]

    def field(name):
        values = [r[j+1] for r in parser.rows[:index] for j, value in enumerate(r[:-1]) if value == name]
        if len(values) > 1:
            raise ValueError("ambiguous field")
        return values[0] if values and values[0] else None

    if not all(field(k) for k in (unit, net, count, deposit)):
        raise ValueError("incomplete test totals")
    balance = number(field(deposit))
    amounts = [D(0)]*3
    ids, trades, footer = set(), [], None
    funded = False
    for row in parser.rows[index+1:]:
        if footer is not None:
            raise ValueError("unexpected rows after totals")
        if len(row) == 6 and not row[0] and not row[-1]:
            footer = [number(x) for x in row[1:5]]
            continue
        if len(row) != 13:
            raise ValueError("incomplete deal row")
        when, ticket, symbol, kind, direction, size, price, order, *rest = row
        moment = datetime.strptime(when, "%Y.%m.%d %H:%M:%S")
        if not ticket or ticket in ids:
            raise ValueError("duplicate or empty ticket")
        ids.add(ticket)
        commission, swap, profit, reported = map(number, rest[:4])
        if kind == "balance":
            if funded or trades or reported != balance or profit != balance or commission or swap:
                raise ValueError("unsupported cash event")
            funded = True
            continue
        if kind not in ("buy", "sell") or not symbol or not order or not direction or number(size) <= 0:
            raise ValueError("unsupported trade")
        balance += commission + swap + profit
        if balance != reported:
            raise ValueError("balance mismatch")
        amounts = [a+b for a, b in zip(amounts, [commission, swap, profit])]
        trades.append(dict(time=moment, ticket=ticket, symbol=symbol, kind=kind, direction=direction,
                           volume=number(size), price=number(price), order=order, commission=commission,
                           swap=swap, profit=profit, balance=reported))
    if number(field(count)) != len(trades) or number(field(net)) != sum(amounts):
        raise ValueError("summary mismatch")
    if footer is not None and footer != amounts + [balance]:
        raise ValueError("footer mismatch")
    match = re.search(r"\bBuild\s+(\d+)\b", source, re.I)
    return dict(locale=lang, encoding=encoding, build=int(match[1]) if match else None,
                currency=field(unit), period=field(period), expert=field(expert), trades=trades,
                version=None, settings_hash=None, mode=None, exact_match=False,
                footer_checked=footer is not None, net=sum(amounts))


def ingest(tests, raw):
    """Deduplicate identical files only, isolated from account history."""
    key = sha256(raw).hexdigest()
    if key not in tests:
        tests[key] = parse(raw)
    return tests[key]


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reports", type=Path, nargs="+")
    tests = {}
    for path in cli.parse_args().reports:
        raw = path.read_bytes()
        result = ingest(tests, raw)
        if ingest(tests, raw) is not result:
            raise AssertionError("repeated import")
        print(json.dumps({k: result[k] for k in ("locale", "encoding", "build", "footer_checked", "exact_match")}
                         | dict(trades=len(result["trades"]), files=len(tests))))
