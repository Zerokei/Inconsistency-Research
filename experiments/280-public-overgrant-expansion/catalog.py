"""Freeze bibliographic records from the public C4 catalog and DeFiHackLabs indexes."""
from collections import Counter
from datetime import date
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
CAT = HERE / "catalog"
START, END = "2024-10-01", "2026-11-01"
REV = "3fc50d028dd340f4664348cfb238b59dd97e9217"
DHL = "https://github.com/SunWeb3Sec/DeFiHackLabs/blob/" + REV + "/"


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_bytes())


def incident_identity(record):
    if "anchor_sha256" in record:
        return {"url": record["source"], "anchor_sha256": record["anchor_sha256"]}
    # A detail heading can be absent from the upstream index.
    assert record["index_line"] is None and record["heading_line"] > 0
    assert record["source"] == DHL + record["document"] + "#L" + str(record["heading_line"])
    files = read(CAT / "sources.json")["dhl"]["files"]
    return {"url": record["source"], "heading_line": record["heading_line"],
            "source_document_sha256": files[record["document"]]}


def c4_reports(raw):
    chunks = re.findall(r'self\.__next_f\.push\((\[.*?\])\)</script>', raw.decode())
    stream = "".join(a[1] for chunk in chunks if (a := json.loads(chunk))[0] == 1)
    marker = '"reports":'
    start = stream.index(marker + "[{") + len(marker)
    rows = json.JSONDecoder().raw_decode(stream[start:])[0]
    assert rows and len({r["slug"] for r in rows}) == len(rows)
    reports = []
    for row in rows:
        match = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", row["date"])
        assert match, row["slug"]
        day = date(*map(int, match.groups())).isoformat()
        if START <= day < END:
            assert re.fullmatch(r"[\w-]+", row["slug"]) and not row["alt_url"]
            reports.append(dict(slug=row["slug"], date=day, title=row["title"],
                                url="https://code4rena.com/reports/" + row["slug"]))
    return sorted(reports, key=lambda r: (r["date"], r["slug"])), len(rows)


def name_key(name):
    return "".join(c for c in unescape(name).casefold() if c.isalnum())


def dhl_events(files):
    index_lines = files["README.md"].decode().splitlines()
    items = []
    start = index_lines.index("## List of Past DeFi Incidents")
    for line_no, line in enumerate(index_lines[start + 1:], start + 2):
        if line.startswith("#"):
            break
        if not line.strip():
            continue
        match = re.fullmatch(r"\[(\d{8}) (.+?)\]\((.+?)\)\s*", line)
        if not match:
            if line.startswith("["):
                raise ValueError(f"Unparsed dated index row at {line_no}")
            continue
        compact, project, url = match.groups()
        day = date.fromisoformat(compact).isoformat()
        if START <= day < END:
            filename, anchor = url.split("#", 1)
            items.append(dict(date=day, project=project, document=filename or "README.md",
                              anchor=anchor, index_line=line_no))
    headings = []
    for filename, raw in files.items():
        for line_no, line in enumerate(raw.decode().splitlines(), 1):
            match = re.match(r"^#{1,4}\s+(\d{8})\s+(.+)", line)
            if match:
                day = date.fromisoformat(match[1]).isoformat()
                if START <= day < END:
                    headings.append((filename, day, line_no, match[2].strip()))
    used = set()
    def bind(item, candidate):
        filename, _, line_no, heading = candidate
        used.add((filename, line_no))
        item["heading_line"] = line_no
        item["source"] = DHL + filename + "#L" + str(line_no)
        item["id"] = "dhl/" + item["date"].replace("-", "") + "/" + name_key(item["project"]) + "/" + str(line_no)
    # Prefer the detail anchor to the display title: several index labels changed,
    # and two different vaults share the same date and project heading.
    for item in items:
        available = [h for h in headings if h[0] == item["document"] and (h[0],h[2]) not in used]
        anchor_key = name_key(item["anchor"])[:56]
        candidates = [h for h in available if name_key(h[1].replace("-","") + h[3])[:56] == anchor_key]
        if not candidates:
            candidates = [h for h in available if h[1] == item["date"]
                          and name_key(h[3]).startswith(name_key(item["project"]))]
        if len(candidates) == 1:
            if candidates[0][1] != item["date"]:
                item["detail_date"] = candidates[0][1]
                item["date_status"] = "conflicting_source_dates"
            bind(item, candidates[0])
        else:
            item["source"] = DHL + "README.md#L" + str(item["index_line"])
            item["id"] = "dhl/index/" + str(item["index_line"])
    for h in headings:
        if (h[0],h[2]) not in used:
            item = dict(date=h[1], project=re.split(r'\s+[-–—]\s+', h[3], maxsplit=1)[0],
                        document=h[0], index_line=None)
            bind(item, h)
            items.append(item)
    # The line pointer is sufficient to retrieve the original index label.
    for item in items:
        if "anchor" in item:
            item["anchor_sha256"] = sha256(item.pop("anchor").encode()).hexdigest()
    assert len({i["id"] for i in items}) == len(items)
    return sorted(items,key=lambda i:(i["date"],i["id"]))


def freeze(directory):
    c4 = (directory / "scanner280-c4-reports.html").read_bytes()
    reports,total = c4_reports(c4)
    files = {("README.md" if y=="index" else f"past/{y}/README.md"):
             (directory/f"scanner280-dhl-{y}.md").read_bytes() for y in ("index","2024","2025")}
    events = dhl_events(files)
    write(CAT/"c4-reports.json",reports)
    write(CAT/"dhl-incidents.json",events)
    write(CAT/"sources.json",dict(c4=dict(url="https://code4rena.com/reports",sha256=sha256(c4).hexdigest(),
                                         catalog_reports=total,window_reports=len(reports)),
                                 dhl=dict(revision=REV,files={p:sha256(b).hexdigest() for p,b in files.items()})))
    print("C4",len(reports),"DHL",len(events),"目录未匹配详情",sum("heading_line" not in i for i in events),
          "仅年度详情",sum(i["index_line"] is None for i in events))


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_directory",type=Path)
    freeze(parser.parse_args().source_directory)
