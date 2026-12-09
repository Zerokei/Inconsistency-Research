"""Index public Code4rena reports for post-scan adjudication. No scanner inputs are sent."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import URLError

from common import EX, HERE, OLD, digest, read, save

sys.path.insert(0, str(EX / "280-public-overgrant-expansion"))
from c4_headings import Headings


def official_report(case):
    uri = urlsplit(case["primary_url"])
    if uri.hostname == "code4rena.com":
        slug = uri.path.removeprefix("/reports/").strip("/")
    elif uri.hostname == "github.com":
        slug = uri.path.split("/")[2].removesuffix("-findings")
    else:
        raise ValueError(uri.hostname)
    assert re.fullmatch(r"[a-z0-9-]+", slug)
    return slug


def collect(slug):
    url = "https://code4rena.com/reports/" + slug
    cache = Path("/private/tmp/scanner303-audit-reports")
    cache.mkdir(exist_ok=True)
    local = cache / (slug + ".html")
    old = Path("/private/tmp/scanner280-reports") / local.name
    try:
        if local.is_file():
            raw = local.read_bytes()
        elif old.is_file():
            raw = old.read_bytes()
        else:
            req = Request(url, headers={"User-Agent": "Academic-dataset-catalog/1.0"})
            with urlopen(req, timeout=35) as response:
                if urlsplit(response.geturl()).hostname != "code4rena.com":
                    raise ValueError("unexpected report host")
                raw = response.read()
        headings = Headings()
        headings.feed(raw.decode())
        rows = {anchor: title for tag, anchor, title in headings.rows if anchor and
                re.search(r"^\[?[HMF][–-]\d+", title, re.I)}
        if not rows:
            raise ValueError("未提取到可核验的 finding 标题")
        if not local.is_file():
            local.write_bytes(raw)
        return {"url": url, "sha256": digest(raw), "headings": rows}
    except (OSError, URLError, ValueError) as exc:
        return {"url": url, "unavailable": str(exc)}


if __name__ == "__main__":
    refs = read(OLD / "evaluation-roots.json")["cases"]
    projects = read(HERE / "projects.json")
    slugs = {official_report(refs[group][case]) for v in projects.values()
             if v["group"] in {"formal-c4", "pending-c4"} for c in v["cases"] for group, case in [c.split("/", 1)]}
    with ThreadPoolExecutor(max_workers=5) as pool:
        reports = dict(zip(sorted(slugs), pool.map(collect, sorted(slugs))))
    save(HERE / "reference-reports.json", reports)
    print("公开报告", len(reports), "已核到 finding 标题", sum("headings" in r for r in reports.values()), flush=True)
