"""Recompute experiment 280's DeFiHackLabs bibliography from its frozen metadata."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


EXPERIMENT = Path(__file__).resolve().parent
ROOT = EXPERIMENT.parent.parent
REPORT = EXPERIMENT / "reviews/dhl-bibliography-index.json"
YEARS = ("2024", "2025", "2026", "unknown")
DECISIONS = ("candidate", "outside_scope", "insufficient_evidence")
TRACKING_PARAMETER = re.compile(r"^(utm_[^=]*|s|t|embed|single|ref|source)=", re.I)
DIGEST_LABEL = re.compile(
    r"weekly|roundup|monthly|notorious-bug-digest|suspicious-incident-summary|"
    r"june-2026-incidents|deep-dive-into-eight-habitual|overview|compendium",
    re.I,
)


def read_inputs(specs: list[dict]) -> dict[str, object]:
    """Check exact inputs and the captured DeFiHackLabs decision projection."""
    inputs = {}
    for spec in specs:
        path = ROOT / spec["file"]
        projection = spec.get("hash_scope") == "frozen_dhl_projection"
        frozen = EXPERIMENT / "catalog/dhl-bibliography-adjudications.json" if projection else path
        data = frozen.read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError(f"Input fingerprint changed: {frozen}")
        obj = json.loads(data)
        if projection and [row["id"] for row in obj] != spec["ids"]:
            raise ValueError("Bibliography adjudication IDs differ from the frozen edition")
        inputs[path.relative_to(EXPERIMENT).as_posix()] = obj
    return inputs


def normalize_link(link: str) -> tuple[str, str, str] | None:
    parts = urlsplit(link.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None
    host = parts.netloc.lower().removeprefix("www.")
    host = "x.com" if host == "twitter.com" else host
    path = parts.path.rstrip("/") or "/"
    if host == "x.com":
        path = path.lower()
    params = sorted(
        pair for pair in parts.query.split("&") if pair and not TRACKING_PARAMETER.match(pair)
    )
    suffix = "?" + "&".join(params) if params else ""
    return host, path, f"{host}{path}{suffix}"


def classify_link(identity: tuple[str, str, str] | None, rules: dict) -> str:
    if identity is None:
        return "unclassified"
    host, path, key = identity
    key = key.lower()
    if key.startswith(tuple(rules["postmortemMarkers"])):
        return "project_postmortem"
    if host in rules["projectNoticeHosts"] or key.startswith(tuple(rules["projectNoticePrefixes"])):
        return "project_governance_or_notice"
    if host in rules["projectDocHosts"]:
        return "project_documentation"
    if host == "github.com" and re.match(r"^/sunweb3sec/defihacklabs(?:/|$)", path, re.I):
        return "directory"
    if host == "chainclarity.cc" and not path.startswith("/scam-database/"):
        return "directory"
    if host in rules["researchHosts"] or key.startswith(tuple(rules["researchPrefixes"])):
        return "third_party_research"
    if host == "t.me" and re.fullmatch(r"/defimon_alerts/\d+", path, re.I):
        return "third_party_alert_or_news"
    if host == "x.com" and path.split("/")[1] in rules["alertHandles"]:
        return "third_party_alert_or_news"
    if host in rules["alertHosts"]:
        return "third_party_alert_or_news"
    return "directory" if host in rules["directoryHosts"] else "unclassified"


def bibliography_level(types: set[str], levels: list[str]) -> str:
    for level in levels[:5]:
        if level in types:
            return level
    if "directory" in types:
        return "directory_with_unclassified" if "unclassified" in types else "directory_only"
    if "unclassified" in types:
        return "unclassified_only"
    return "no_links"


def exact_sources(initial: dict, override: dict, rules: dict) -> list[dict]:
    documents = {}
    for section, row in (("review", initial), ("adjudication", override)):
        for position, url in enumerate(row.get("sources") or [], start=1):
            identity = normalize_link(url)
            host, path, key = identity or (None, None, f"unknown:{section}:{position}")
            if key not in documents:
                documents[key] = {
                    "host": host,
                    "path": path,
                    "key": key,
                    "type": classify_link(identity, rules),
                    "ref": {"source": section, "number": position},
                }
    return list(documents.values())


def normalized_label(label: str) -> str:
    normalized = unicodedata.normalize("NFKC", label).lower()
    return "".join(character for character in normalized if character.isalnum())


def individual_document(doc: dict) -> bool:
    host, path, source_type = doc["host"], doc["path"], doc["type"]
    if host is None or host == "blockthreat.com":
        return False
    if source_type == "third_party_alert_or_news":
        return host in {"x.com", "t.me"} and bool(re.fullmatch(r"/[^/]+/(?:status/)?\d+", path))
    return source_type in {"project_postmortem", "third_party_research"} and not DIGEST_LABEL.search(path)


def identity_conflicts(records: list[dict], documents: dict) -> dict:
    by_label = defaultdict(list)
    by_document = defaultdict(list)
    date_conflicts = []
    for row in records:
        ident = {key: row[key] for key in ("id", "date", "batch")}
        ident["label"] = row["project"]
        by_label[normalized_label(row["project"])].append(ident)
        for doc in documents[row["id"]]:
            if individual_document(doc):
                by_document[doc["key"]].append((doc, ident))
        if "detail_date" in row:
            date_conflicts.append({
                "id": row["id"], "project": row["project"], "batch": row["batch"],
                "index_date": row["date"], "detail_date": row["detail_date"],
            })

    repeated_labels = [
        {
            "normalized_alias": label,
            "kind": "generic_label_reused" if label.startswith(("unverified", "unknown", "proxy"))
            else "same_label_multiple_records",
            "records": group,
        }
        for label, group in sorted(by_label.items()) if label and len(group) > 1
    ]
    shared_links = []
    for group in by_document.values():
        if len({row["id"] for _, row in group}) < 2:
            continue
        first_doc, _ = group[0]
        shared_links.append({
            "source_type": first_doc["type"], "host": first_doc["host"],
            "records": [{**row, "ref": doc["ref"]} for doc, row in group],
            "has_multiple_aliases": len({normalized_label(row["label"]) for _, row in group}) > 1,
            "has_conflicting_dates": len({row["date"] for _, row in group}) > 1,
        })
    shared_links.sort(key=lambda item: (item["records"][0]["id"], item["host"]))
    return {
        "same_normalized_label": repeated_labels,
        "shared_named_document_or_alert": shared_links,
        "source_date_conflicts": date_conflicts,
    }


def summarize(records: list[dict], method: dict) -> dict:
    def count_group(field: str, keys) -> dict:
        return dict.fromkeys(keys, 0) | Counter(row[field] for row in records)

    by_link_type = Counter(source["type"] for row in records for source in row["sources"])
    by_record_type = Counter(source_type for row in records for source_type in {s["type"] for s in row["sources"]})
    return {
        "records": len(records),
        "years": count_group("year", YEARS),
        "levels": count_group("level", method["levels"]),
        "source_types": {
            category: {"records": by_record_type[category], "source_links": by_link_type[category]}
            for category in method["document_types"]
        },
        "decision": count_group("decision", DECISIONS),
    }


def rebuild(report: dict) -> dict:
    inputs = read_inputs(report["inputs"])
    method = report["method"]
    catalog = {row["id"]: row for row in inputs["catalog/dhl-incidents.json"]}
    overrides = {row["id"]: row for row in inputs["adjudications.json"]}
    batches = {k: v for k, v in inputs["catalog/batches.json"].items() if k.startswith("dhl-")}
    order = ["dhl-pilot", *sorted(k for k in batches if k != "dhl-pilot")]
    records = []
    documents = {}
    for batch in order:
        initial = inputs[f"reviews/{batch}.json"]
        if [row["id"] for row in initial] != batches[batch]:
            raise ValueError(f"Review order does not match batch: {batch}")
        for row in initial:
            identifier = row["id"]
            event = catalog[identifier]
            date = event["date"]
            override = overrides.get(identifier, {})
            docs = exact_sources(row, override, method["type_rules"])
            documents[identifier] = docs
            record = {
                "id": identifier,
                "batch": batch,
                "project": event["project"],
                "date": date,
                "year": date[:4] if re.match(r"^\d{4}-", date or "") else "unknown",
            }
            if event.get("detail_date") and event["detail_date"] != date:
                record["detail_date"] = event["detail_date"]
            records.append(record | {
                "initial_decision": row["decision"],
                "decision": override.get("decision", row["decision"]),
                "level": bibliography_level({doc["type"] for doc in docs}, method["levels"]),
                "sources": [{key: doc[key] for key in ("type", "host", "ref")} for doc in docs],
            })
    if len(records) != len(catalog) or set(catalog) != {row["id"] for row in records}:
        raise ValueError("Catalog IDs and review IDs do not match")

    def summarize_candidates(rows: list[dict]) -> dict:
        candidates = [row for row in rows if row["decision"] == "candidate"]
        return {"all": summarize(rows, method), "candidates": summarize(candidates, method)}

    unknown_links = []
    for row in records:
        links = [doc for doc in row["sources"] if doc["type"] == "unclassified"]
        if links:
            unknown_links.append({key: row[key] for key in ("id", "batch", "decision")} | {"links": links})
    return report | {
        "all": summarize_candidates(records),
        "by_incident_year": {year: summarize_candidates([row for row in records if row["year"] == year]) for year in YEARS},
        "batches": {batch: summarize_candidates([row for row in records if row["batch"] == batch]) for batch in order},
        "alias_conflicts": report["alias_conflicts"] | identity_conflicts(records, documents),
        "unknown": report["unknown"] | {
            "unknown_incident_year_ids": [row["id"] for row in records if row["year"] == "unknown"],
            "no_link_ids": [row["id"] for row in records if row["level"] == "no_links"],
            "unclassified_review_links": unknown_links,
        },
        "records": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Rewrite the report from its frozen inputs")
    args = parser.parse_args()
    report = json.loads(REPORT.read_bytes())
    try:
        rebuilt = rebuild(report)
    except (ValueError, KeyError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from error
    if args.write:
        header_data = {key: value for key, value in rebuilt.items() if key != "records"}
        header = json.dumps(header_data, ensure_ascii=False, indent=2).removesuffix("\n}")
        rows = ",\n".join(
            "    " + json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rebuilt["records"]
        )
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=REPORT.parent, delete=False) as stream:
            temporary_path = Path(stream.name)
        try:
            temporary_path.write_text(f'{header},\n  "records": [\n{rows}\n  ]\n}}\n', encoding="utf-8")
            temporary_path.replace(REPORT)
        finally:
            temporary_path.unlink(missing_ok=True)
    elif rebuilt != report:
        changed = ", ".join(key for key in rebuilt if rebuilt[key] != report.get(key))
        raise SystemExit(f"Bibliography needs rebuilding: {changed}")
    print(f"Bibliography verified: {rebuilt['all']['all']['records']} records, "
          f"{rebuilt['all']['candidates']['records']} candidates")


if __name__ == "__main__":
    main()
