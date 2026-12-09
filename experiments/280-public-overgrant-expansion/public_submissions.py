"""Recover primary publication pointers for the NOYA report's index-only findings."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from urllib.error import URLError
from catalog import CAT, read, write


SLUG = "2024-04-noya"
REPO = "code-423n4/2024-04-noya-findings"


def pointers(html):
    report = read(CAT / "reports" / (SLUG + ".json"))
    assert sha256(html).hexdigest() == report["sha256"]
    text = html.decode()
    rows = []
    for finding in report["findings"]:
        fragment = finding["source"].split("#", 1)[1]
        header = re.search(r'<h[123]\b[^>]*\bid="' + re.escape(fragment) + r'"[^>]*>(.*?)</h[123]>', text, re.S)
        assert header, finding["id"]
        target = re.search(r'href="(https://github\.com/' + REPO + r'/issues/(\d+))"', header[1])
        assert target, finding["id"]
        rows.append(dict(id=finding["id"], report=finding["source"], submission=target[1], number=int(target[2])))
    return rows


def impact(row, cache):
    # Keep only the author's impact/summary paragraph for private editorial review.
    # Test code, addresses and reproductions have no role in this bibliographic check.
    dst = cache / (str(row["number"]) + ".json")
    if dst.exists() and read(dst).get("status")=="read":
        return
    url = f"https://api.github.com/repos/{REPO}/issues/{row['number']}"
    request = Request(url, headers={"Accept":"application/vnd.github+json", "User-Agent":"Historical-audit-review"})
    try:
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
        assert result["html_url"] == row["submission"]
        body = result["body"]
        header = re.search(r"^#{1,5}\s+(?:impact|summary|brief)\s*\r?$", body, re.M|re.I)
        source = body[header.end():] if header else ""
        section = re.split(r"^\s*#{1,5}\s|\x60\x60\x60", source, maxsplit=1, flags=re.M)[0]
        lines = [line for line in section.splitlines() if line.strip() and not line.strip().startswith(("http","- http","!["))]
        excerpt = " ".join(" ".join(lines).split())[:900]
        state = dict(status="read", updated=result["updated_at"], impact=excerpt, sha256=sha256(body.encode()).hexdigest())
    except (URLError, TimeoutError, ConnectionError) as exc:
        state = dict(status="unavailable", reason=str(exc))
    write(dst, state)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--report-html",type=Path,required=True)
    cli.add_argument("--write",action="store_true")
    cli.add_argument("--impact-cache",type=Path)
    args=cli.parse_args()
    rows=pointers(args.report_html.read_bytes())
    target=CAT/"noya-primary-submissions.json"
    if args.write:
        write(target,rows)
    else:
        assert read(target)==rows
    if args.impact_cache:
        args.impact_cache.mkdir(exist_ok=True,parents=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda row:impact(row,args.impact_cache), rows))
    print(len(rows),"final findings bound to their original publication")
