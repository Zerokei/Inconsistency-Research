"""Apply one source-reviewed decision through the dataset workbench, under its directory lock."""
import argparse
from contextlib import ExitStack
import fcntl
import gzip
from hashlib import sha1, sha256
from pathlib import Path
import os
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
import workbench as wb
from migrate import build_html


def finding_decisions(decision):
    extra = decision.get("additional_findings", [])
    items = [decision]
    required = {"finding_id", "description", "authorization", "locations", "report_excerpt",
                "category", "category_reason", "family_mapping", "family_rationale", "qualifications"}
    for finding in extra:
        if not required <= finding.keys() or not finding.keys() <= required | {"report_excerpt_source", "scope_note"}:
            raise ValueError("additional root requires its own authorization and source evidence")
        if not re.fullmatch(r"[A-Za-z0-9-]+", finding["finding_id"]):
            raise ValueError("invalid additional finding ID")
        items.append({**decision, **finding})
    if len({item["finding_id"] for item in items}) != len(items):
        raise ValueError("duplicate finding ID")
    return items


def build_finding(d, by_name, files, suffix):
    locations, evidence = [], []
    for name, contract, function, start, end, role in d["locations"]:
        path, original = by_name[name]
        locations.append(dict(path=path, contract=contract, function=function, start_line=start, end_line=end, role=role))
        # Reference the declaration; the full range is independently bound in locations.
        lines = files[path].decode().splitlines()
        offset = next(i for i in range(start-1,end) if lines[i].strip())
        line = lines[offset]
        evidence.append(dict(id=f"source-{len(evidence)+1}", kind="source", path=path, sha256=original["sha256"],
                             origin_url=original["url"], capture_scope="excerpt" if original["scope_pruned"] else "full_document",
                             start_line=offset+1, end_line=offset+1,
                             quote=line, supports=["root_cause"] if role=="root_cause" else ["path"]))
    report_file = f"description/assets/report-excerpt{suffix}.txt"
    files[report_file] = (d["report_excerpt"] + "\n").encode()
    evidence.append(dict(id="report", kind="original_report", path=report_file,
                         sha256=sha256(files[report_file]).hexdigest(), origin_url=d.get("report_excerpt_source", d["report"]), capture_scope="excerpt",
                         start_line=1, end_line=1, quote=d["report_excerpt"], supports=["authorization_boundary"]))
    editorial = f"description/assets/authorization-review{suffix}.txt"
    files[editorial] = (d["category_reason"] + "\n").encode()
    evidence.append(dict(id="review",kind="secondary",path=editorial,sha256=sha256(files[editorial]).hexdigest(),
                         origin_url=None,capture_scope="full_document",start_line=1,end_line=1,
                         quote=d["category_reason"],supports=["authorization_boundary","root_cause"]))
    scope = dict(files=[dict(path=path, sha256=a["sha256"]) for path,a in by_name.values()],
                 deployment=d.get("deployment", dict(chain=None, address=None, block_number=None, contract_role="unknown")))
    finding = dict(id=d["finding_id"], description=d["description"], source_scope=scope,
                   locations=locations, evidence=evidence, qualifications=[
                       dict(kind="inference",affects="impact",statement=note,evidence_ids=["report"])
                       for note in d.get("qualifications", [])
                   ])
    finding["review"] = dict(status="source_checked", review_type="agent_source_review", reviewer="Codex",
                             reviewed_at=d["reviewed_at"], reviewed_content_sha256=wb.evaluation_references.content_hash(finding),
                             note=d["scope_note"])
    return finding


def materialize(decision, source_dir, case, category, categories=None):
    d = decision
    categories = categories or {d["category"]: category}
    prefix = wb.rel(case)
    files = {"fixed/.gitkeep": b""}
    sources, registry_sources = [], []
    by_name = {}
    for asset in d["assets"]:
        name = asset["file"]
        upstream = Path(asset["upstream_path"])
        if Path(name).name != name or upstream.is_absolute() or ".." in upstream.parts:
            raise ValueError("invalid source name")
        archived = source_dir / upstream
        if not archived.is_file():
            archived = source_dir / name
        raw = archived.read_bytes()
        if sha256(raw).hexdigest() != asset["sha256"]:
            raise ValueError("source changed: " + name)
        if asset.get("git_blob_sha") and sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != asset["git_blob_sha"]:
            raise ValueError("file differs from the cited Git blob: " + name)
        if asset["kind"] == "license":
            files["description/assets/" + name] = raw
            continue
        if asset["kind"] != "production" or upstream.suffix != ".sol":
            raise ValueError("unreviewed source role")
        flags = []
        if (asset.get("scope_evidence") or {}).get("non_production"):
            projection = asset["production_prefix"]
            start = projection["end_line"]
            lines = raw.splitlines(keepends=True)
            excluded = asset["scope_evidence"]["non_production"]
            if len(excluded) != 1 or excluded[0]["role"] != "test_helper" or excluded[0]["end_line"] != len(lines):
                raise ValueError("the reviewed test declaration does not match the excluded suffix")
            declaration = excluded[0]["start_line"] - 1
            comments = b"".join(lines[start:declaration])
            if not 0 < start <= declaration or re.sub(rb"/\*.*?\*/|//[^\n]*", b"", comments, flags=re.S).strip():
                raise ValueError("the projection would remove code before the reviewed test declaration")
            if sha256(b"".join(lines[start:])).hexdigest() != projection["suffix_sha256"]:
                raise ValueError("the archived test declaration differs")
            original_path = "description/assets/upstream/" + upstream.as_posix()
            if projection["original_archive"] != original_path:
                raise ValueError("the original archive path does not match the projection")
            files[original_path] = raw
            raw = b"".join(lines[:start])
            if sha256(raw).hexdigest() != projection["sha256"]:
                raise ValueError("the production prefix differs")
            flags = ["scope-pruned"]
        local = "buggy/" + upstream.as_posix()
        files[local] = raw
        source = dict(sha256=sha256(raw).hexdigest(), line_count=len(raw.decode().splitlines()),
                      source_origin=asset["url"], source_provenance=asset.get("source_provenance", "historical_audit_commit"),
                      source_flags=flags)
        by_name[name] = (local, dict(sha256=source["sha256"], url=asset["url"], scope_pruned=bool(flags)))
        sources.append(dict(source, path="../" + local))
        registry_sources.append(dict(source, path=prefix + "/" + local))
    decisions = finding_decisions(d)
    findings = []
    for index, item in enumerate(decisions):
        suffix = "-" + item["finding_id"] if index else ""
        findings.append(build_finding(item, by_name, files, suffix))
    all_categories = {categories[item["category"]]["id"]: categories[item["category"]] for item in decisions}
    policies = list(dict.fromkeys(item["category_reason"] for item in decisions))
    ref = dict(schema_version=1, revision=1, findings=findings)
    identity = {k:d[k] for k in ("case_id","dataset","audit","project","severity")}
    records = {k:d[k] for k in ("source_id","finding_id","report","report_date","audit_commit","assets","primary_sources","origin","scope_note")}
    for key in ("incident_date", "catalog_identity", "historical_version", "report_document"):
        if key in d:
            records[key] = d[key]
    if d.get("additional_findings"):
        records["additional_findings"] = [{key: item[key] for key in ("finding_id", "authorization", "category_reason")}
                                          for item in decisions[1:]]
    if "fix" in d:
        records["published_remediation"] = d["fix"]
    meta, details = wb.case_metadata.split_metadata(dict(**identity, title=d["title"], source_url=d["report"],
                                                        sources=sources, source_records=records, evaluation_reference=ref))
    summary = dict(summary=d["title"], reason=" ".join(policies), patternIds=list(all_categories))
    links = [dict(url=url, label="原报告" if i==0 else f"公开复核 {i}") for i,url in enumerate(d["primary_sources"])]
    page = build_html(d["case_id"], dict(title=d["title"], shortDescription=d["description"]),
                      dict(description=[*(item["description"] for item in decisions), d["scope_note"]], primarySources=links),
                      summary, dict(patterns=[dict(id=cat["id"], name=cat["label"]) for cat in all_categories.values()]),
                      [], [], {}, {}, [], status="classified")
    page = page.replace("</article></body>", wb.evaluation_references.render(ref) + "</article></body>")
    files["description/case.json"] = wb.json_bytes(meta)
    files["description/index.html"] = page.encode()
    assets = [dict(path=prefix+"/"+p, sha256=sha256(b).hexdigest(), bytes=len(b))
              for p,b in files.items() if p.startswith("description/assets/")]
    files.update({"description/"+p:b for p,b in details.items()})
    row = dict(**identity, directory=prefix, ref=d["finding_id"], status="classified", pattern_ids=list(all_categories),
               source_files=registry_sources, snippets=[], reviewed_snippets=[], ground_truth=dict(summary=d["title"], reason=" ".join(policies)),
               evaluation_reference=wb.evaluation_references.summary(ref), assets=assets)
    for target,fields in (("case.json",("case_json","metadata_path")),("index.html",("description_html","detail_path","detail_ref"))):
        for field in fields:
            row[field] = prefix+"/description/"+target
    for key,target in (("case_json_sha256","case.json"),("metadata_sha256","case.json"),("description_sha256","index.html"),("detail_sha256","index.html")):
        row[key] = sha256(files["description/"+target]).hexdigest()
    wb.case_metadata.register_details(row, case, ROOT, details)
    return files, row


def apply(run, source_dir):
    decision_file = run / "decision.json"
    d = wb.read_json(decision_file)
    if not re.fullmatch(r"[a-z0-9-]+", d["case_id"]):
        raise ValueError("invalid case ID")
    manifest_path, categories_path = wb.DATA/"manifest.json", wb.DATA/"ac_categories.json"
    case = wb.DATA/"test_cases"/d["case_id"]
    receipt = run/"applied.json"
    with ExitStack() as resources:
        lock = os.open(wb.DATA, os.O_RDONLY)
        resources.callback(os.close,lock)
        fcntl.flock(lock,fcntl.LOCK_EX)
        m, categories, rows = wb.load_state()
        if d["case_id"] in rows:
            saved = wb.read_json(receipt)
            if saved["decision_sha256"] == wb.sha256(decision_file) and saved["reference_sha256"] == rows[d["case_id"]]["evaluation_reference"]["sha256"]:
                return
            raise ValueError("already registered under a different decision")
        parent = manifest_path.read_bytes()
        if case.exists() or receipt.exists() or m["registry_version"] != d["registry_before"] or wb.sha256(categories_path)!=d["categories_before_sha256"]:
            raise ValueError("registry or case identity has changed")
        if sha256(parent).hexdigest()!=d["registry_before_sha256"] or gzip.decompress((ROOT/d["registry_before_snapshot"]).read_bytes())!=parent:
            raise ValueError("frozen parent registry mismatch")
        if any((row["audit"],row["ref"])==(d["audit"],d["finding_id"]) for row in rows.values()):
            raise ValueError("original finding already registered")
        category = categories[d["category"]]
        files, row = materialize(d, source_dir, case, category, categories)
        items = finding_decisions(d)
        for name in dict.fromkeys(item["category"] for item in items):
            reasons = [item["category_reason"] for item in items if item["category"] == name]
            categories[name]["cases"][d["case_id"]] = dict(summary=" ".join(reasons))
        m["cases"].append(row)
        wb.refresh_counts(m)
        wb.refresh_evaluation_reference_counts(m)
        m["metadata_layout"]["cases"] = len(m["cases"])
        m["registry_version"] += 1
        m["updated_at"] = d["date"]
        stamp = {k:d[k] for k in ("case_id","registry_before","registry_before_sha256","registry_before_snapshot")}
        stamp.update(registry_after=m["registry_version"], decision=wb.rel(decision_file), decision_sha256=wb.sha256(decision_file))
        m.setdefault("case_imports", []).append(stamp)
        ledger = ROOT/"misc/dataset-workbench/GT_ADDITIONS.md"
        finding_ids = "、".join(item["finding_id"] for item in items)
        note = f'{d["date"]}，registry {m["registry_version"]} 收录 {d["project"]} {finding_ids}。{d["origin"]}[准入记录](case-imports/{run.name}/applied.json)\n\n'
        head, rest = ledger.read_text().split("\n\n",1)
        with TemporaryDirectory(dir=wb.DATA) as tmp, ExitStack() as rollback:
            stage = Path(tmp)/case.name
            for path,raw in files.items():
                wb.atomic_write(stage/path,raw)
            stage.rename(case)
            rollback.callback(case.rename,stage)
            for path,raw in ((categories_path,wb.json_bytes(categories)),(manifest_path,wb.json_bytes(m)),(ledger,(head+"\n\n"+note+rest).encode())):
                rollback.callback(wb.atomic_write,path,path.read_bytes())
                wb.atomic_write(path,raw)
            errors=wb.validate_dataset()
            if errors:
                raise ValueError("\n".join(errors))
            wb.atomic_write(receipt,wb.json_bytes(dict(**stamp,reference_sha256=row["evaluation_reference"]["sha256"],
                                                     manifest_sha256=wb.sha256(manifest_path),categories_sha256=wb.sha256(categories_path))))
            rollback.pop_all()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run",type=Path)
    cli.add_argument("source_dir",type=Path)
    args=cli.parse_args()
    apply(args.run.resolve(),args.source_dir.resolve())
