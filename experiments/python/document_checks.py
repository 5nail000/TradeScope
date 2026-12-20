"""Repository-local documentation preflight. No external links are fetched."""
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]


class PageAnchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for key,value in attrs:
            if key == "id" and value:
                self.ids.add(value)


def guide_rows(texts):
    """Validate metadata where findings live. Never infer portability from a passing check."""
    areas = {"Платформа", "Брокер", "Конфигурация", "Стенд", "TradeScope"}
    statuses = {"Документация", "Наблюдение", "Воспроизведено", "Гипотеза",
                "Противоречие", "Опровергнуто", "Устарело"}
    ids, issues = set(), []
    for path, text in texts.items():
        for line in text.splitlines():
            if not re.match(r"^\|\s*MT5G-", line):
                continue
            row = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(row) != 8 or not all(row) or not re.fullmatch(r"MT5G-\d{3}", row[0]):
                issues.append("Malformed MT5 Guide row: "+path.name)
                continue
            key, _, tags, source, stamp, _, status, _ = row
            if key in ids:
                issues.append("Duplicate MT5 Guide ID: "+key)
            ids.add(key)
            if not {x.strip() for x in tags.split(",")} <= areas or status not in statuses:
                issues.append("Unknown MT5 Guide classification: "+key)
            if not re.search(r"\[[^\]]+\]\([^)]+\)", source):
                issues.append("Missing MT5 Guide source: "+key)
            try:
                day, version = stamp.split(" · ", 1)
                if date.fromisoformat(day).isoformat() != day or not version.strip():
                    raise ValueError
            except ValueError:
                issues.append("Invalid MT5 Guide date or version: "+key)
    return len(ids), issues


def verify(root=ROOT):
    files = [root/name for name in ("README.md","AGENTS.md","CHANGELOG.md","PROJECT_STATUS.md",
                                    "PROJECT_CONTEXT.md","ROADMAP.md","experiments/README.md")]
    files.extend(sorted((root/"docs").rglob("*.md")))
    texts = {f.resolve():f.read_text(encoding="utf-8-sig") for f in files}
    issues = []

    def check(ok,message):
        if not ok:
            issues.append(message)

    def source(name):
        return texts[(root/"docs"/name).resolve()]

    def declared(text,pattern,label):
        counts=Counter(re.findall(pattern,text,re.M))
        check(bool(counts), "Empty "+label)
        for key,n in counts.items():
            check(n==1,f"Duplicate {label}: {key}")
        return set(counts)

    def reference(values,expected,label):
        for key in sorted(values-expected):
            issues.append(f"Unknown {label}: {key}")
        for key in sorted(expected-values):
            issues.append(f"Unlinked {label}: {key}")

    links=0
    html_ids={}
    for f,text in texts.items():
        check("\\n\\n" not in text, "Escaped newline in "+f.name)
        for url in re.findall(r"\]\(([^)]+)\)",text):
            if re.match(r"^(?:https?|mailto):",url):
                continue
            links+=1
            base,_,anchor=unquote(url).partition("#")
            target=(f.parent/base).resolve() if base else f
            if not target.is_relative_to(root) or not target.is_file():
                issues.append(f"Missing path {f.name} -> {url}")
            elif anchor and target.suffix.lower()==".html":
                if target not in html_ids:
                    parser=PageAnchors()
                    parser.feed(target.read_text(encoding="utf-8-sig"))
                    parser.close()
                    html_ids[target]=parser.ids
                check(anchor in html_ids[target],f"Missing HTML id {f.name} -> {url}")
            elif anchor:
                headings=re.findall(r"^#{1,6}\s+(.+)$",texts.get(target,""),re.M)
                slugs=[re.sub(r"\s+","-",re.sub(r"[^\w -]","",h.strip().lower())) for h in headings]
                anchors=re.findall(r'<a\s+id="([^"]+)"',texts.get(target,""))
                check(anchor in slugs or anchor in anchors,f"Missing heading {f.name} -> {url}")

    spec=source("specification/00-index.md")
    for f in sorted((root/"docs/specification").glob("*.md")):
        if f.name!="00-index.md":
            check("("+f.name+")" in spec,"Section not indexed: "+f.name)
    br=source("specification/02-business-requirements.md")
    goals=declared(br,r"^\| (BR-\d{3}) \|","business goal")
    cases=declared(br,r"^\| (UC-\d{3}) \|","use case")
    relation=dict(re.findall(r"^\| (UC-\d{3}) \| (BR-\d{3}) \|",br,re.M))
    functional=source("specification/03-functional-requirements.md")
    nfr=source("specification/04-non-functional-requirements.md")
    requirements=declared(functional+"\n"+nfr,r"^\| (N?FR-[A-Z]+-\d{3}) \|","requirement")
    matrix=source("specification/20-traceability.md")
    tests=declared(matrix,r"^### (TEST-[A-Z]+-\d{3})$","scenario")
    decisions=declared(source("architecture/adr/README.md"),r"^\| (ADR-\d{3}) \|","ADR")
    protocols=source("research/technical-experiments.md")
    pocs=declared(protocols,r"^## (POC-\d{3})$","protocol")
    reference(declared(protocols,r"^\| \[(POC-\d{3})\]","protocol row"),pocs,"protocol")
    rows=[line for line in matrix.splitlines() if line.startswith("| BR-")]
    covered="\n".join(rows)
    for pattern,expected,label in [(r"BR-\d{3}",goals,"goal"),(r"UC-\d{3}",cases,"case"),
                                   (r"N?FR-[A-Z]+-\d{3}",requirements,"requirement"),
                                   (r"TEST-[A-Z]+-\d{3}",tests,"scenario")]:
        reference(set(re.findall(pattern,covered)),expected,label)
    for row in rows:
        match=re.fullmatch(r"(BR-\d{3}) → (UC-\d{3})",row.split("|")[1].strip())
        if not match:
            issues.append("Malformed business mapping")
            continue
        goal,case=match.groups()
        check(relation.get(case)==goal,"Mismatched business goal: "+case)
        check(bool(re.search(r"\[TEST-[A-Z]+-\d{3}\]\(#test-",row)),"Missing scenario: "+case)
        for pattern,allowed in [(r"ADR-\d{3}",decisions),(r"POC-\d{3}",pocs)]:
            check(set(re.findall(pattern,row))<=allowed,"Unknown dependency: "+case)

    catalog=source("analytics/metric-catalog.md")
    metrics=declared(catalog,r"^\| (MET-[A-Z]+-\d{3}) \|","metric")
    methods=declared(catalog,r"^\| ([a-zA-Z0-9-]+-v\d+) \|","method")
    refs=set()
    for line in catalog.splitlines():
        if line.startswith("| MET-"):
            columns=[cell.strip() for cell in line.split("|")[1:-1]]
            if len(columns)!=4:
                issues.append("Malformed metric row")
                continue
            key,name,version,test=columns
            refs.add(version)
            check(bool(name) and test.split("]")[0][1:] in tests,"Missing control: "+key)
    reference(refs,methods,"method")
    check(set(re.findall(r"MET-[A-Z]+-\d{3}",matrix))<=metrics,"Unregistered metric in matrix")
    tasks=declared("\n".join(p.name for p in (root/"docs/tasks").glob("TASK-*.md")),r"^(TASK-\d{3})-","task")
    guide, guide_issues = guide_rows(texts)
    check(guide > 0, "Missing MT5 Guide findings")
    issues.extend(guide_issues)
    return dict(documents=len(files),links=links,guide_findings=guide,goals=len(goals),cases=len(cases),requirements=len(requirements),
                scenarios=len(tests),metrics=len(metrics),methods=len(methods),protocols=len(pocs),
                decisions=len(decisions),tasks=len(tasks)-1,issues=issues)


if __name__=="__main__":
    result=verify()
    print(json.dumps(result,indent=2))
    raise SystemExit(bool(result["issues"]))
