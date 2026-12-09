"""Bind a main-reviewed publication dossier to the current registry and apply one transaction."""
import argparse
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from pathlib import Path
from catalog import CAT, HERE, incident_identity, read
from register_case import ROOT, apply, finding_decisions, wb


def publication_date(data, source_dir):
    if data["dataset"] == "DeFiHackLabsCVEs":
        catalog = next(row for row in read(CAT / "dhl-incidents.json") if row["id"] == data["source_id"])
        if (data["incident_date"], data["project"], data["catalog_identity"]) != (
            catalog["date"], catalog["project"], incident_identity(catalog)
        ):
            raise ValueError("incident identity differs from the frozen directory")
        deployment = data["deployment"]
        if data["audit"] != f"DeFiHackLabsCVEs/{deployment['chain']}@{deployment['address']}":
            raise ValueError("registry and historical deployment differ")
        record = data["historical_version"]
        if record["source_url"] not in data["primary_sources"] or record["history_url"] not in data["primary_sources"]:
            raise ValueError("historical version has no indexed source")
        document = data["report_document"]
        name = document["file"]
        if Path(name).name != name or wb.sha256(source_dir / name) != document["sha256"]:
            raise ValueError("original disclosure differs from the reviewed edition")
        return data.get("report_date")
    if data["dataset"] != "Code4rena":
        raise ValueError("unknown source catalog")
    slug = data["audit"].removeprefix("Code4rena/")
    report = read(CAT / "reports" / (slug + ".json"))
    finding = next(f for f in report["findings"] if f["id"] == data["source_id"])
    if finding["source"] != data["report"] or finding["ref"] != data["finding_id"]:
        raise ValueError("publication identity mismatch")
    if data["severity"] != {"H": "High", "M": "Medium"}[finding["severity"]]:
        raise ValueError("severity differs from the final report")
    if data.get("report_sha256", report["sha256"]) != report["sha256"]:
        raise ValueError("different edition of final report")
    return report["date"]


def register_dossier(dossier, source_dir, data, date):
    """Register the reviewed case after its own catalog has established the date."""
    if data["status"] not in {"ready_for_main_review","confirmed_historical_candidate"} or not data.get("category"):
        raise ValueError("the dossier still has an open admission question")
    run = ROOT / "misc/dataset-workbench/case-imports" / ("exp280-" + data["case_id"])
    decision_path = run / "decision.json"
    if decision_path.exists():
        if read(decision_path).get("dossier_sha256") != wb.sha256(dossier):
            raise ValueError("dossier changed since the transaction was prepared")
    else:
        baseline_path = ROOT / "datasets/manifest.json"
        parent = baseline_path.read_bytes()
        now = datetime.now(timezone.utc)
        run.mkdir(parents=True,exist_ok=True)
        snapshot = run / "registry-before.json.gz"
        wb.atomic_write(snapshot,gzip.compress(parent,mtime=0))
        for asset in data["assets"]:
            asset.pop("archive_path",None)
        data.update(registry_before=read(baseline_path)["registry_version"],registry_before_sha256=sha256(parent).hexdigest(),
                    registry_before_snapshot=wb.rel(snapshot),categories_before_sha256=wb.sha256(ROOT/"datasets/ac_categories.json"),
                    report_date=date,date=now.date().isoformat(),reviewed_at=now.isoformat(timespec="seconds"),
                    user_decision="授权按现有类别定义登记，边界案例单列给我",dossier=wb.rel(dossier),dossier_sha256=wb.sha256(dossier))
        wb.atomic_write(decision_path,wb.json_bytes(data))
    apply(run,source_dir)
    return run


def admit(dossier, source_dir):
    data = read(dossier)
    date = publication_date(data, source_dir)
    run = register_dossier(dossier, source_dir, data, date)
    receipt=read(run/"applied.json")
    decision=read(run/"decision.json")
    row=next(r for r in read(ROOT/"datasets/manifest.json")["cases"] if r["case_id"]==decision["case_id"])
    reviews=HERE/"adjudications.json"
    history=read(reviews)
    entry=dict(id=decision["source_id"],decision="admitted",reason="historical_production_source_checked",
               rationale=decision["category_reason"],family_mapping=decision["family_mapping"],
               admission=dict(case_id=row["case_id"],finding_id=row["case_id"]+"/"+row["ref"],registry_version=receipt["registry_after"],
                              receipt=wb.rel(run/"applied.json"),sources=[dict(path=s["path"],sha256=s["sha256"]) for s in row["source_files"]]))
    if decision.get("additional_findings"):
        entry["additional_admissions"] = [
            {**entry["admission"], "finding_id": row["case_id"] + "/" + item["finding_id"],
             "family_mapping": item["family_mapping"]}
            for item in finding_decisions(decision)[1:]
        ]
    previous=next((r for r in history if r["id"]==entry["id"]),None)
    if previous is None:
        wb.atomic_write(reviews,wb.json_bytes(history+[entry]))
    elif previous["decision"] in {"candidate", "insufficient_evidence", "outside_scope"} and previous["admission"] is None:
        entry["prior_adjudication"] = previous
        if previous.get("sources"):
            entry["sources"] = list(dict.fromkeys(previous["sources"] + decision["primary_sources"]))
        history[history.index(previous)] = entry
        wb.atomic_write(reviews, wb.json_bytes(history))
    elif previous["admission"] != entry["admission"] or previous["decision"] != entry["decision"] or previous.get("additional_admissions", []) != entry.get("additional_admissions", []):
        raise ValueError("published adjudication already exists; compare before updating")
    print(row["case_id"],"registry",receipt["registry_after"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dossier",type=Path)
    parser.add_argument("source_dir",type=Path)
    args=parser.parse_args()
    admit(args.dossier.resolve(), args.source_dir.resolve())
