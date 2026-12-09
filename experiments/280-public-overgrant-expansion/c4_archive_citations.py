"""Recover finding-specific historical source citations from the frozen final reports."""
import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit

from catalog import CAT, HERE, read, write


class CitationParser(HTMLParser):
    def __init__(self, slug, anchors):
        super().__init__()
        self.slug = slug
        self.anchors = anchors
        self.finding = None
        self.heading_level = 0
        self.skip = 0
        self.citations = defaultdict(set)

    def handle_starttag(self, tag, attrs):
        if tag in {"pre", "script", "style", "code"}:
            self.skip += 1
        if self.skip:
            return
        attrs = dict(attrs)
        if re.fullmatch(r"h[1-6]", tag):
            level = int(tag[1])
            anchor = attrs.get("id")
            if anchor in self.anchors:
                self.finding = self.anchors[anchor]
                self.heading_level = level
            elif level <= self.heading_level:
                self.finding = None
        if not self.finding or tag != "a":
            return
        url = urlsplit(attrs.get("href") or "")
        if url.scheme != "https" or url.netloc != "github.com":
            return
        parts = unquote(url.path).strip("/").split("/", 4)
        if len(parts) != 5 or parts[:3] != ["code-423n4", self.slug, "blob"]:
            return
        _, _, _, commit, name = parts
        path = PurePosixPath(name)
        if not re.fullmatch(r"[a-f0-9]{40}", commit) or path.suffix != ".sol":
            return
        if any(re.search(r"test|mock|poc|exploit|script|example|fixture|harness|attack", p, re.I) for p in path.parts):
            return
        self.citations[self.finding].add(f"https://github.com/code-423n4/{self.slug}/blob/{commit}/{name}")

    def handle_endtag(self, tag):
        if tag in {"pre", "script", "style", "code"} and self.skip:
            self.skip -= 1


def extract(archives):
    snapshot = CAT / "review-ledger-r304.json.gz"
    raw = gzip.decompress(snapshot.read_bytes())
    by_project = defaultdict(list)
    for row in json.loads(raw):
        if row["decision"] == "candidate" and row["id"].startswith("c4/"):
            by_project[row["id"].split("/")[1]].append(row["id"])
    previous = {}
    for suffix in ["early", "late", "reopened-r284"]:
        for row in read(HERE / "reviews" / f"c4-provenance-{suffix}.json"):
            previous[row["source_id"]] = row["audited_version"]["status"]
    records = []
    for slug, selected in sorted(by_project.items()):
        report = read(CAT / "reports" / f"{slug}.json")
        html = (archives / f"{slug}.html").read_bytes()
        if sha256(html).hexdigest() != report["sha256"]:
            raise ValueError(f"Report edition mismatch for {slug}")
        anchors = {urlsplit(f["source"]).fragment: f["id"] for f in report["findings"] if urlsplit(f["source"]).fragment}
        parser = CitationParser(slug, anchors)
        parser.feed(html.decode())
        parser.close()
        for key in sorted(selected):
            records.append(dict(id=key, report_sha256=report["sha256"], previous_status=previous[key],
                                source_files_cited=sorted(parser.citations[key])))
    return dict(registry_version=304, ledger_sha256=sha256(raw).hexdigest(),
                method="冻结终审 HTML 内该 finding 标题以下、下个同级或上级标题以前的正文链接。仅保留指向同名审计仓库固定提交的 Solidity 文件，排除测试等路径。只记录引用；取得原件、核对范围与文件身份另行登记。",
                candidates=len(records), with_citations=sum(bool(r["source_files_cited"]) for r in records),
                previous_status_of_cited=dict(Counter(r["previous_status"] for r in records if r["source_files_cited"])),
                records=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = extract(args.archives)
    path = HERE / "reviews/c4-original-archive-citations-r304.json"
    if args.write:
        write(path, result)
    elif read(path) != result:
        raise ValueError("Historical citation ledger differs")
    print(result["candidates"], result["with_citations"], result["previous_status_of_cited"])
