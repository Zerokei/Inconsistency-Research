"""Locate the first mainline directory evidence for each frozen incident label."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import re
import subprocess

from catalog import CAT, read, write

INDEX = re.compile(r"^\s*\[(\d{8})\s+([^]]+?)\]\(([^)]*#[^)]*)\)")
HEADING = re.compile(r"^#{1,4}\s+(\d{8})\s+(.+?)\s*$")
FILES = ("README.md", "past/2024/README.md", "past/2025/README.md")
ARCHIVE = "dhl-index-history.json"


def git(repo, *args):
    return subprocess.check_output(["git", "--no-lazy-fetch", "--git-dir", str(repo), *args])


def signature(line, repeated):
    hit = INDEX.match(line)
    if hit:
        day, name, link = hit.groups()
        label = (day, name.casefold().strip())
        return ("index", *label, link.partition("#")[2] if label in repeated else "")
    hit = HEADING.match(line)
    if hit:
        return ("heading", hit[1], " ".join(hit[2].casefold().split()))
    return None


def history(repo):
    items = read(CAT / "dhl-incidents.json")
    sources = read(CAT / "sources.json")["dhl"]
    rev = sources["revision"]
    labels = Counter((r["date"].replace("-", ""), r["project"].casefold().strip()) for r in items)
    repeated = {key for key, n in labels.items() if n > 1}
    at_head, keys = {}, defaultdict(set)
    for name, expected in sources["files"].items():
        raw = git(repo, "show", rev + ":" + name)
        assert sha256(raw).hexdigest() == expected
        at_head[name] = raw.decode().splitlines()
    for row in items:
        for name, line in (("README.md", row.get("index_line")), (row["document"], row.get("heading_line"))):
            if line is not None:
                ident = signature(at_head[name][line-1], repeated)
                assert ident, row["id"]
                keys[ident].add(row["id"])
    assert all(len(ids) == 1 for ids in keys.values())
    commits = git(repo, "log", "--first-parent", "--diff-merges=first-parent", "--reverse",
                  "--format=commit %H %cI", "--no-renames", "--raw", "--no-abbrev", rev, "--", *FILES).decode()
    seen, matches, commit_count = set(), {}, 0
    for change in commits.splitlines():
        if change.startswith("commit "):
            _, commit, isotime = change.split()
            commit_count += 1
            timestamp = datetime.fromisoformat(isotime).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        if not change.startswith(":"):
            continue
        fields, name = change.split("\t")
        _, _, _, blob, action = fields.split()
        if action == "D" or blob in seen:
            continue
        seen.add(blob)
        for lineno, line in enumerate(git(repo, "cat-file", "blob", blob).decode().splitlines(), 1):
            if not line.startswith(("#", "[")):
                continue
            ident = signature(line, repeated)
            if ident not in keys:
                continue
            sid, = keys[ident]
            matches.setdefault(sid, dict(first_matching_mainline_commit=commit,committed_at_utc=timestamp,
                                         document=name,git_blob=blob,line=lineno,match_kind=ident[0],
                                         line_sha256=sha256(line.encode()).hexdigest(),
                                         url=f"https://github.com/SunWeb3Sec/DeFiHackLabs/blob/{commit}/{name}#L{lineno}"))
    assert set(matches) == {r["id"] for r in items}
    return dict(source_revision=rev, first_parent_directory_commits=commit_count, unique_readme_blobs=len(seen),
                documents=list(FILES), method="首次在冻结提交第一父链的三个目录文件找到同日期同名索引或完全相符的详情标题。提交时间取 UTC。相同日期及项目重名时还要求匹配索引锚点。旧名或其他目录可能更早出现，Git 提交时间也不等于事件或披露时间。",
                records=[dict(id=r["id"],incident_date=r["date"],**matches[r["id"]]) for r in items])


def verify():
    report = read(CAT / ARCHIVE)
    rows = read(CAT / "dhl-incidents.json")
    assert report["source_revision"] == read(CAT / "sources.json")["dhl"]["revision"]
    assert [(r["id"], r["incident_date"]) for r in report["records"]] == [(r["id"], r["date"]) for r in rows]
    assert report["first_parent_directory_commits"] > 0 and report["unique_readme_blobs"] > 0
    for r in report["records"]:
        assert r["document"] in FILES and r["match_kind"] in {"heading", "index"}
        assert re.fullmatch("[0-9a-f]{40}", r["first_matching_mainline_commit"]) and re.fullmatch("[0-9a-f]{40}", r["git_blob"])
        assert re.fullmatch("[0-9a-f]{64}", r["line_sha256"]) and r["line"] > 0
        assert datetime.fromisoformat(r["committed_at_utc"]).utcoffset().total_seconds() == 0
        assert r["url"] == f"https://github.com/SunWeb3Sec/DeFiHackLabs/blob/{r['first_matching_mainline_commit']}/{r['document']}#L{r['line']}"
    return report


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--git-dir", type=Path, help="run the full reconstruction using a local Git archive")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write and not args.git_dir:
        parser.error("--write requires --git-dir")
    if args.git_dir:
        data = history(args.git_dir)
        if args.write:
            write(CAT / ARCHIVE, data)
        else:
            assert data == read(CAT / ARCHIVE)
    check = verify()
    print(len(check["records"]), "条收录时间证据，来自", check["unique_readme_blobs"], "个目录版本")
