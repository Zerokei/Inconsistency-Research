"""Read only public audit-report heading metadata. No contract or test execution."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html.parser import HTMLParser
from html import unescape
from pathlib import Path
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from catalog import CAT, read, write


class Headings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = None
        self.rows = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h1","h2","h3","h4","h5","h6"):
            self.active = (tag,dict(attrs).get("id",""))
            self.parts = []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if self.active and self.active[0] == tag:
            self.rows.append((*self.active, " ".join("".join(self.parts).split())))
            self.active = None


def extract(report, raw):
    parser=Headings()
    parser.feed(raw.decode())
    declared = {}
    findings = []
    section_key = None
    for tag,anchor,text in parser.rows:
        section=re.fullmatch(r"(High|Medium)(?: Risk| Severity)? Findings?\s*\((\d+)\)",text,re.I)
        if section:
            section_key = section[1][0].upper()
            declared[section_key] = declared.get(section_key,0) + int(section[2])
        if re.match(r"^(low risk|quality assurance|gas optimizations|audit analysis|disclosures)",text,re.I):
            section_key = None
        finding=re.match(r"^\[?([HMF])[-–](\d+)\]?\s*[:.\-–]?\s*(.+)",text,re.I)
        if section_key and finding and finding[1].upper() in (section_key,"F") and tag in ("h1","h2","h3"):
            ref=f"{finding[1]}-{finding[2]}"
            ref=ref.upper()
            if not any(f["ref"] == ref for f in findings):
                findings.append(dict(id=f"c4/{report['slug']}/{ref}",ref=ref,severity=section_key,title=finding[3],
                                     source=report["url"]+("#"+anchor if anchor else "")))
    # A missing closing fence in the published GTE page renders one original
    # Markdown heading as code. Require both its original ref and submission URL.
    if report["slug"]=="2025-08-gte-perps-and-launchpad" and not any(f["ref"]=="M-22" for f in findings):
        match=re.search(r'## \[\[(M-22)\] ([^\]<]+)\]\((https://code4rena.com/audits/2025-08-gte-perps-and-launchpad/submissions/F-62)\)',raw.decode())
        if match:
            findings.append(dict(id=f"c4/{report['slug']}/M-22",ref=match[1],severity="M",title=match[2],source=match[3]))
    counts={k:sum(f["severity"]==k for f in findings) for k in ("H","M")}
    summary=re.search(r'<h[12] id="summary".*?</h[12]>(.*?)<h[12]\b',raw.decode(),re.S|re.I)
    plain=unescape(re.sub(r"<[^>]*>", " ",summary[1])) if summary else ""
    stated={level[0].upper():int(n) for n,level in re.findall(
        r"(\d+)\s+received a risk rating in the category of\s+(HIGH|MEDIUM)\s+severity",plain,re.I)}
    zero=bool(re.search(r"(?:(?:total of|yielded)\s+0\s+(?:unique vulnerabilities|vulnerabilities with a risk rating|HIGH (?:or|and) MEDIUM (?:(?:risk|severity) )?vulnerabilities)|(?:no|zero)\s+(?:high\s+or\s+medium|unique vulnerabilities))",plain,re.I))
    valid=(bool(declared) or zero or stated=={"H":0,"M":0}) and all(
        counts[k]==stated.get(k,declared.get(k,0)) for k in counts)
    valid=valid and len(set(f["id"] for f in findings))==len(findings)
    return dict(slug=report["slug"],date=report["date"],sha256=sha256(raw).hexdigest(),
                status="reconciled" if valid else "check",declared=declared,summary_counts=stated,zero_summary=zero,
                headings=[t[:110] for tag,_,t in parser.rows if tag=="h1"] if not valid else [],
                findings=findings)


def collect(report):
    folder=CAT/"reports"
    path=folder/(report["slug"]+".json")
    if path.exists():
        previous = read(path)
        if previous.get("status") == "reconciled" and "summary_counts" in previous and all(
            "severity" in finding for finding in previous["findings"]
        ):
            return
    try:
        assert re.fullmatch(r"https://code4rena\.com/reports/[\w-]+",report["url"])
        req=Request(report["url"],headers={"User-Agent":"Academic-dataset-catalog/1.0"})
        cache = Path("/private/tmp/scanner280-reports") / (report["slug"]+".html")
        if cache.exists():
            raw=cache.read_bytes()
        else:
            with urlopen(req,timeout=55) as response:
                raw=response.read()
            cache.parent.mkdir(exist_ok=True)
            cache.write_bytes(raw)
        entry=extract(report,raw)
    except (HTTPError,URLError,TimeoutError,ConnectionError) as exc:
        entry=dict(slug=report["slug"],date=report["date"],status="unavailable",error=str(exc),findings=[])
    write(path,entry)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch",action="store_true",required=True)
    parser.parse_args()
    (CAT/"reports").mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(collect,read(CAT/"c4-reports.json")))
