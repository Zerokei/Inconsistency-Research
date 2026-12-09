"""Recompute the frozen publication denominator from bibliographic evidence."""
import argparse
from collections import Counter
from datetime import date
import gzip
from hashlib import sha256
from html import escape, unescape
import json
from pathlib import Path
import re

from c4_headings import Headings, extract
from catalog import CAT, END, REV, START, c4_reports, dhl_events, name_key, read


C4_EVIDENCE = CAT / "c4-report-evidence.json.gz"
DHL_EVIDENCE = CAT / "dhl-index-evidence.json.gz"
DHL_DOCUMENTS = ("README.md", "past/2024/README.md", "past/2025/README.md")
DHL_MARKER = "## List of Past DeFi Incidents"
DHL_INDEX = re.compile(r"\[(\d{8}) (.+?)\]\((.+?)\)\s*")
DHL_INDEX_PREFIX = re.compile(r"\[(\d{8}) (.+?)\]\((.*?)#")
DHL_HEADING = re.compile(r"^#{1,4}\s+(\d{8})\s+(.+)")
DHL_TITLE_SPLIT = re.compile(r"\s+[-–—]\s+")
C4_SECTION = re.compile(r"(High|Medium)(?: Risk| Severity)? Findings?\s*\((\d+)\)", re.I)
C4_RESET = re.compile(r"^(low risk|quality assurance|gas optimizations|audit analysis|disclosures)", re.I)
C4_FINDING = re.compile(r"^\[?([HMF])[-–](\d+)\]?\s*[:.\-–]?\s*(.+)", re.I)
C4_SUMMARY = re.compile(r'<h[12] id="summary".*?</h[12]>(.*?)<h[12]\b', re.S | re.I)
C4_COUNT = re.compile(
    r"\d+\s+received a risk rating in the category of\s+(?:HIGH|MEDIUM)\s+severity", re.I
)
C4_ZERO = re.compile(
    r"(?:(?:total of|yielded)\s+0\s+(?:unique vulnerabilities|vulnerabilities with a risk rating|"
    r"HIGH (?:or|and) MEDIUM (?:(?:risk|severity) )?vulnerabilities)|"
    r"(?:no|zero)\s+(?:high\s+or\s+medium|unique vulnerabilities))", re.I
)
GTE_SLUG = "2025-08-gte-perps-and-launchpad"
GTE_SUBMISSION = f"https://code4rena.com/audits/{GTE_SLUG}/submissions/F-62"
GTE_HEADING = re.compile(r"## \[\[M-22\] ([^\]<]+)\]\(" + re.escape(GTE_SUBMISSION) + r"\)")
HTML_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text_hash(value):
    return sha256(value.encode("utf-8")).hexdigest()


def read_evidence(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def write_evidence(path, evidence):
    payload = json.dumps(evidence, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(gzip.compress(payload.encode("utf-8"), mtime=0))


def in_window(compact):
    return START <= date.fromisoformat(compact).isoformat() < END


def project_dhl(paths, source):
    documents = {}
    originals = {}
    index_rows = []
    headings = []
    index_projects = {}
    for filename, path in zip(DHL_DOCUMENTS, paths, strict=True):
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        require(digest == source["files"][filename], f"DHL original SHA-256 mismatch: {filename}")
        originals[filename] = raw
        lines = raw.decode("utf-8").splitlines()
        document = {"source_sha256": digest, "line_count": len(lines), "headings": []}
        documents[filename] = document
        if filename == "README.md":
            start = lines.index(DHL_MARKER) + 1
            stop = next(n for n, line in enumerate(lines[start:], start + 1) if line.startswith("#"))
            document["index"] = {
                "start": {"line": start, "text": lines[start - 1]},
                "end": {"line": stop, "text": lines[stop - 1]},
                "rows": index_rows,
            }
            for line_no, line in enumerate(lines[start:stop - 1], start + 1):
                match = DHL_INDEX.fullmatch(line)
                require(match or not line.startswith("["), f"Unparsed DHL index row at {line_no}")
                if match and in_window(match[1]):
                    target, anchor = match[3].split("#", 1)
                    index_rows.append({
                        "line": line_no,
                        "prefix": line[:match.start(3)] + target + "#",
                        "anchor_sha256": text_hash(anchor),
                        "anchor_key_sha256": text_hash(name_key(anchor)[:56]),
                    })
                    index_projects.setdefault((target or "README.md", match[1]), set()).add(
                        name_key(match[2])
                    )
        for line_no, line in enumerate(lines, 1):
            match = DHL_HEADING.match(line)
            if match and in_window(match[1]):
                title = match[2].strip()
                label = DHL_TITLE_SPLIT.split(title, maxsplit=1)[0]
                key = text_hash(name_key(match[1] + title)[:56])
                document["headings"].append({
                    "line": line_no,
                    "prefix": line[:match.start(2)] + label,
                    "heading_key_sha256": key,
                })
                headings.append((filename, match[1], title, label, key))

    require(dhl_events(originals) == read(CAT / "dhl-incidents.json"),
            "DHL original extraction differs")
    # Check that redacting the title suffix preserves all same-day project-prefix
    # candidates, including candidates that were later consumed by other rows.
    for filename, day, title, label, key in headings:
        display_key = name_key(surrogate_title(label, key))
        for project_key in index_projects.get((filename, day), ()):
            require(
                display_key.startswith(project_key) == name_key(title).startswith(project_key),
                f"DHL title projection changes a project-prefix candidate: {filename} {day}",
            )
    return {"schema": 1, "revision": source["revision"], "documents": documents}


def surrogate_title(label, heading_key):
    return label + " - z" + heading_key[:16]


def verify_dhl(evidence, source):
    require(evidence["schema"] == 1, "Unknown DHL evidence schema")
    require(evidence["revision"] == source["revision"] == REV, "DHL revision mismatch")
    documents = evidence["documents"]
    require(tuple(documents) == DHL_DOCUMENTS, "DHL document set or order mismatch")
    lines = {}
    anchors_by_fingerprint = {}
    seen_keys = {}

    def put(filename, location, value):
        require(
            1 <= location <= len(lines[filename]) and not lines[filename][location - 1],
            f"DHL invalid or duplicate line: {filename} {location}",
        )
        lines[filename][location - 1] = value

    for filename, doc in documents.items():
        require(doc["source_sha256"] == source["files"][filename], f"DHL SHA-256 mismatch: {filename}")
        lines[filename] = [""] * doc["line_count"]
        for heading in doc["headings"]:
            match = DHL_HEADING.fullmatch(heading["prefix"])
            require(match and in_window(match[1]), f"DHL invalid heading in {filename}")
            fingerprint = heading["heading_key_sha256"]
            shadow = surrogate_title(match[2], fingerprint)
            anchor = name_key(match[1] + shadow)[:56]
            require(
                anchors_by_fingerprint.setdefault(fingerprint, anchor) == anchor
                and seen_keys.setdefault(anchor, fingerprint) == fingerprint,
                f"DHL heading fingerprint collision: {filename} {heading['line']}",
            )
            put(filename, heading["line"], heading["prefix"] + shadow[len(match[2]):])

    index = documents["README.md"]["index"]
    start, stop = index["start"], index["end"]
    require(start["text"] == DHL_MARKER and stop["text"].startswith("#"), "DHL index markers changed")
    for marker in (start, stop):
        put("README.md", marker["line"], marker["text"])
    original_anchor_hashes = {}
    for row in index["rows"]:
        line_no = row["line"]
        match = DHL_INDEX_PREFIX.fullmatch(row["prefix"])
        require(
            start["line"] < line_no < stop["line"]
            and match and in_window(match[1]) and (match[3] or "README.md") in documents,
            f"DHL invalid index row at {line_no}",
        )
        key = row["anchor_key_sha256"]
        # The unmatched synthetic anchor starts with a letter. Every synthetic
        # heading anchor starts with its eight-digit date.
        shadow_anchor = anchors_by_fingerprint.get(key, "z" + key[:55])
        put("README.md", line_no, row["prefix"] + shadow_anchor + ")")
        original_anchor_hashes[line_no] = row["anchor_sha256"]

    sparse_markdown = {filename: ("\n".join(rows) + "\n").encode("utf-8")
                       for filename, rows in lines.items()}
    incidents = dhl_events(sparse_markdown)
    for incident in incidents:
        if incident["index_line"] is not None:
            incident["anchor_sha256"] = original_anchor_hashes[incident["index_line"]]
    require(incidents == read(CAT / "dhl-incidents.json"), "DHL reconstructed records differ")
    return incidents


class LocatedHeadings(Headings):
    def __init__(self):
        super().__init__()
        self.position = None
        self.positions = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag in HTML_HEADINGS:
            line, column = self.getpos()
            self.position = [line, column + 1]

    def handle_endtag(self, tag):
        start = self.active and self.active[0] == tag
        super().handle_endtag(tag)
        if start:
            self.positions.append(self.position)


def location(html, offset):
    return [html.count("\n", 0, offset) + 1, offset - html.rfind("\n", 0, offset)]


def project_c4(report, expected, raw):
    slug = report["slug"]
    digest = sha256(raw).hexdigest()
    require(digest == expected["sha256"], f"C4 original SHA-256 mismatch: {slug}")
    require(extract(report, raw) == expected, f"C4 original extraction differs: {slug}")
    html = raw.decode("utf-8")
    parser = LocatedHeadings()
    parser.feed(html)
    headings = []
    for (tag, anchor, heading), position in zip(parser.rows, parser.positions, strict=True):
        item = {"at": position, "tag": tag}
        if C4_SECTION.fullmatch(heading):
            headings.append(dict(item, section=heading))
        elif match := C4_RESET.match(heading):
            headings.append(dict(item, boundary=match[0]))
        elif tag in ("h1", "h2", "h3") and (match := C4_FINDING.match(heading)):
            headings.append(dict(
                item,
                ref=f"{match[1].upper()}-{match[2]}",
                title_sha256=text_hash(match[3]),
                fragment_sha256=text_hash(anchor) if anchor else "",
            ))
    evidence = {"source_sha256": digest, "headings": headings}
    if match := C4_SUMMARY.search(html):
        plain = unescape(re.sub(r"<[^>]*>", " ", match[1]))
        zero = C4_ZERO.search(plain)
        evidence["summary"] = {
            "at": location(html, match.start()),
            "count_phrases": [" ".join(phrase.split()) for phrase in C4_COUNT.findall(plain)],
            "zero_phrase": " ".join(zero[0].split()) if zero else "",
        }
    if slug == GTE_SLUG and (match := GTE_HEADING.search(html)):
        evidence["escaped_heading"] = {
            "at": location(html, match.start()),
            "ref": "M-22",
            "title_sha256": text_hash(match[1]),
        }
    return evidence


def verify_c4_report(report, expected, evidence):
    slug = report["slug"]
    require(evidence["source_sha256"] == expected["sha256"], f"C4 SHA-256 mismatch: {slug}")
    html = []
    if summary := evidence.get("summary"):
        phrases = summary["count_phrases"] + [summary["zero_phrase"]]
        html.extend(['<h2 id="summary">Summary</h2>', escape(" ".join(phrases)), "<h2></h2>"])
    previous = (0, 0)
    for heading in evidence["headings"]:
        at = tuple(heading["at"])
        tag = heading["tag"]
        require(at > previous and all(n > 0 for n in at) and tag in HTML_HEADINGS,
                f"C4 invalid heading position or tag: {slug} {at}")
        previous = at
        anchor = heading.get("fragment_sha256", "")
        title = heading.get("section") or heading.get("boundary")
        if title is None:
            title = f"[{heading['ref']}] {heading['title_sha256']}"
        html.append(f'<{tag} id="{escape(anchor)}">{escape(title)}</{tag}>')
    if escaped := evidence.get("escaped_heading"):
        require(slug == GTE_SLUG and escaped["ref"] == "M-22", f"C4 invalid escaped heading: {slug}")
        html.append(f"## [[M-22] {escaped['title_sha256']}]({GTE_SUBMISSION})")

    # Reuse the original parser on metadata-only HTML. Opaque title and anchor
    # digests carry the comparison to the separately frozen bibliographic records.
    actual = extract(report, "\n".join(html).encode("utf-8"))
    actual.pop("sha256")
    frozen = {key: value for key, value in expected.items() if key not in ("findings", "sha256")}
    frozen["findings"] = []
    for finding in expected["findings"]:
        url, fragment, anchor = finding["source"].partition("#")
        source = url + fragment + text_hash(anchor) if fragment else url
        frozen["findings"].append(dict(finding, title=text_hash(finding["title"]), source=source))
    require(actual == frozen and actual["status"] == "reconciled", f"C4 reconstructed report differs: {slug}")
    return actual["findings"]


def publication_catalog():
    source = read(CAT / "sources.json")
    raw = gzip.decompress((CAT / "c4-public-index.html.gz").read_bytes())
    require(sha256(raw).hexdigest() == source["c4"]["sha256"], "C4 index SHA-256 mismatch")
    reports, total = c4_reports(raw)
    require(
        total == source["c4"]["catalog_reports"]
        and len(reports) == source["c4"]["window_reports"]
        and reports == read(CAT / "c4-reports.json"),
        "C4 report catalog differs",
    )
    return source, reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--c4-html", type=Path, help="directory with the 81 original report HTML files")
    parser.add_argument("--dhl-readmes", type=Path, nargs=3, metavar=("INDEX", "YEAR2024", "YEAR2025"))
    parser.add_argument("--write", action="store_true", help="rebuild projected evidence from original files")
    args = parser.parse_args()
    if args.write and not (args.c4_html and args.dhl_readmes):
        parser.error("--write requires --c4-html and --dhl-readmes")

    source, reports = publication_catalog()
    expected = {r["slug"]: read(CAT / "reports" / (r["slug"] + ".json")) for r in reports}
    c4 = {"schema": 1, "reports": {}} if args.write else read_evidence(C4_EVIDENCE)
    require(c4["schema"] == 1, "Unknown C4 evidence schema")
    severities = Counter()
    for report in reports:
        slug = report["slug"]
        if args.c4_html:
            raw = (args.c4_html / (slug + ".html")).read_bytes()
            rebuilt = project_c4(report, expected[slug], raw)
            if args.write:
                c4["reports"][slug] = rebuilt
            else:
                require(rebuilt == c4["reports"][slug], f"C4 original projection differs: {slug}")
        reconstructed = verify_c4_report(report, expected[slug], c4["reports"][slug])
        severities.update(finding["severity"] for finding in reconstructed)
    require(c4["reports"].keys() == expected.keys(), "C4 evidence report set differs")

    dhl = project_dhl(args.dhl_readmes, source["dhl"]) if args.dhl_readmes else None
    if not args.write:
        frozen = read_evidence(DHL_EVIDENCE)
        if dhl is not None:
            require(dhl == frozen, "DHL original projection differs")
        dhl = frozen
    incidents = verify_dhl(dhl, source["dhl"])
    if args.write:
        write_evidence(C4_EVIDENCE, c4)
        write_evidence(DHL_EVIDENCE, dhl)

    finding_total = severities.total()
    index_only = sum("heading_line" not in event for event in incidents)
    heading_only = sum(event["index_line"] is None for event in incidents)
    conflicts = sum(event.get("date_status") == "conflicting_source_dates" for event in incidents)
    print(f"C4: {len(reports)} reports, {finding_total} findings ({severities['H']} H, {severities['M']} M)")
    print(f"DHL: {len(incidents)} records ({index_only} index only, "
          f"{heading_only} detail only, {conflicts} conflicting dates)")
    print(f"Publication denominator: {finding_total + len(incidents)}")


if __name__ == "__main__":
    main()
