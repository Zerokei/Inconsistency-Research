"""Check review identities against the complete inventory and summarize decisions."""
from collections import Counter
import argparse
import gzip
from hashlib import sha1, sha256
from json import loads
import re
import subprocess
from catalog import CAT, HERE, incident_identity, read, write
from dhl_history import verify as verify_dhl_history
from review_queue import products
from language_scope import inventory


def audit_exclusions(batches, ledger, frozen_ledger, per_batch):
    audit = read(HERE / "exclusion-audit.json")
    sampled = set()
    for batch in batches:
        originals = read(HERE / "reviews" / (batch + ".json"))
        excluded = [row["id"] for row in originals if row["decision"] == "outside_scope"]
        selected = sorted(excluded, key=lambda key: sha256(("audit-r257/" + key).encode()).digest())[:per_batch]
        sampled.update((batch, key) for key in selected)
    assert len(audit) == len(sampled)
    assert {(row["batch"], row["id"]) for row in audit} == sampled
    assert all(row["check"].strip() and row["sources"] for row in audit)
    def counts(rows):
        return dict(Counter(row["decision"] for row in rows if (row["batch"], row["id"]) in sampled))
    return {"reviewed": len(audit), "batches": len(batches), "decisions_after_review": counts(frozen_ledger),
            "current_decisions": counts(ledger)}


def incident_policy_reviews(frozen_ledger, frozen_hash):
    cohort = read(CAT / "dhl-candidate-policy-r284.json")
    assert cohort["registry_version"] == 284 and cohort["ledger_sha256"] == frozen_hash
    selected = [r["id"] for r in frozen_ledger if r["id"].startswith("dhl/") and r["decision"] == "candidate"]
    groups = cohort["groups"]
    assert selected == sorted(selected) == groups["first"] + groups["last"]
    assert len(selected) == len(set(selected))
    reviews = {}
    for group, keys in groups.items():
        path = f"reviews/dhl-candidate-policy-{group}-r284.json"
        report = read(HERE / path)
        snapshot_hash = (report.get("source_ledger") or {}).get("sha256") or report["input"]["review_ledger_sha256"]
        assert report["registry_version"] == 284 and snapshot_hash == frozen_hash, path
        assert [row["id"] for row in report["records"]] == keys, path
        assert dict(Counter(row["decision"] for row in report["records"])) == report["summary"], path
        for row in report["records"]:
            assert row["decision"] in {"candidate", "outside_scope", "insufficient_evidence"}
            assert (row.get("conclusion") or row.get("reason")) and row["gap"] and row["sources"], row["id"]
            assert all(s["url"].startswith("https://") and s["access"] for s in row["sources"]), row["id"]
            reviews[row["id"]] = {"review": path, "decision": row["decision"]}
    return reviews


def incident_root_relations(policy_reviews):
    relation_file = read(HERE / "reviews/dhl-root-relations-r289.json")
    assert relation_file["catalog_sha256"] == sha256((CAT / "dhl-incidents.json").read_bytes()).hexdigest()
    by_source = {}
    for relation in relation_file["relations"]:
        canonical, other = relation["canonical"], relation["corroborating"]
        assert canonical != other and not {canonical, other}.intersection(by_source)
        assert {canonical, other} <= policy_reviews.keys() and relation["component"] and relation["remaining"]
        assert relation["sources"] and all(url.startswith("https://") for url in relation["sources"])
        by_source.update({canonical: canonical, other: canonical})
    return by_source


def incident_publication_batches():
    snapshot = (CAT / "review-ledger-r331.json.gz").read_bytes()
    original = gzip.decompress(snapshot)
    candidates = {r["id"]: r["source_date"] for r in loads(original)
                  if r["id"].startswith("dhl/") and r["decision"] == "candidate"}
    periods = (("mid2025", "2025-05", "2026-01"), ("early2026", "2026-01", "2026-06"),
               ("late2026", "2026-06", "2026-11"))
    reports = {}
    for label, start, end in periods:
        path = f"reviews/dhl-{label}-publications-r331.json"
        review = read(HERE / path)
        if "source_ledger" in review:
            assert review["source_ledger"]["sha256"] == sha256(original).hexdigest()
        else:
            assert review["inputs_sha256"]["catalog/review-ledger-r331.json.gz"] == sha256(snapshot).hexdigest()
        ids = [r["id"] for r in review["records"]]
        assert len(ids) == len(set(ids)) and set(ids) == {k for k,v in candidates.items() if start <= v < end}
        assert not reports.keys() & set(ids)
        reports.update(dict.fromkeys(ids, path))
    return reports


def verify_recent_review_archives(ledger):
    review = read(HERE / "reviews/dhl-historical-confirmations-r388.json")
    before = gzip.decompress((CAT / "review-ledger-r388.json.gz").read_bytes())
    assert sha256(before).hexdigest() == review["source_snapshot_sha256"]
    initial_candidates = {r["id"] for r in loads(before) if r["decision"] == "candidate"}
    assert len(initial_candidates) == 103
    current = {r["id"]: r for r in ledger}
    for row in review["admissions"]:
        dossier = HERE / row["dossier"]
        assert row["id"] in initial_candidates and sha256(dossier.read_bytes()).hexdigest() == row["dossier_sha256"]
        assert current[row["id"]]["admission"]["registry_version"] == row["registry_version"]
    for row in [review["corroborating"], *review["scope_or_source_gaps"]]:
        assert row["id"] in initial_candidates
    supplemental = review["second_abracadabra_archive"]
    archive = gzip.decompress((HERE / supplemental["archive"]).read_bytes())
    assert sha256(archive).hexdigest() == supplemental["sha256"]
    metadata = loads(archive)["metadata"]
    assert all(metadata["sources"][path]["keccak256"] == digest for path, digest in supplemental["shared_files"].items())
    for row in review["unilend"]["cross_checks"]:
        archive = gzip.decompress((HERE / row["archive"]).read_bytes())
        assert sha256(archive).hexdigest() == row["metadata_sha256"]
        assert loads(archive)["metadata"]["sources"][row["virtual_input_path"]]["keccak256"] == row["keccak256"]
    for row in read(HERE / "reviews/dhl-pending-archive-index-r396.json")["records"]:
        assert sha256(gzip.decompress((HERE / row["archive"]).read_bytes())).hexdigest() == row["sha256"]
    identities = read(HERE / "reviews/new-versus-baseline-identities-r396.json")
    assert sha256((HERE / identities["previous_review"]).read_bytes()).hexdigest() == identities["previous_review_sha256"]
    for row in identities["preserved_r391_inputs"]:
        assert sha256(gzip.decompress((HERE / row["archive"]).read_bytes())).hexdigest() == row["sha256"]
    prior = read(HERE / identities["previous_review"])
    earlier_roots = {r["root_id"] for r in prior["records"]}
    later_roots = {r["root_id"] for r in identities["records"]}
    assert len(later_roots) == 5 and not earlier_roots & later_roots
    assert len(earlier_roots | later_roots) == identities["current_total_new_roots"]
    for entry in identities["records"]:
        for key in entry["sources"]:
            row = current[key]
            finding = row["canonical_finding_id"] if row["decision"] == "corroborating" else row["admission"]["finding_id"]
            assert finding == entry["root_id"]
    family_review = read(HERE / "reviews/family-primary-r398.json")
    for ref in family_review["source_reviews"]:
        assert sha256((HERE/ref["path"]).read_bytes()).hexdigest() == ref["sha256"]
    for decision in family_review["records"]:
        assert current[decision["id"]]["family_mapping"] == decision["current"]
    for r in read(HERE / "reviews/dhl-release-followup-r399.json")["records"]:
        assert sha256((HERE / r["review"]).read_bytes()).hexdigest() == r["review_sha256"]
        assert r["next_evidence"] and current[r["id"]]["decision"] in {r["disposition"], "insufficient_evidence", "admitted"}
    for path, source_key in (
        ("reviews/dhl-publication-reconciliation-r400.json", "source_review"),
        ("reviews/dhl-primary-records-r401.json", "review"),
        ("reviews/dhl-followup-decisions-r401.json", "citation"),
        ("reviews/dhl-remaining-publisher-decisions-r401.json", "review"),
    ):
        for r in read(HERE / path)["records"]:
            if source_key in r:
                assert sha256((HERE / r[source_key]).read_bytes()).hexdigest() == r[source_key + "_sha256"]
            assert r["id"] in current and r["next_evidence"] and r["basis"]
    latest_identities = read(HERE / "reviews/new-versus-baseline-identities-r403.json")
    assert latest_identities["registry_version"] == 403
    earlier = gzip.decompress((CAT / "admitted-roots-r396.json.gz").read_bytes())
    assert sha256(earlier).hexdigest() == latest_identities["previous_admissions_sha256"]
    baseline = read(HERE / "manifest.json")
    assert sha256(gzip.decompress((HERE.parents[1] / baseline["registry_snapshot"]).read_bytes())).hexdigest() == latest_identities["baseline_sha256"]
    new = {a["finding_id"] for r in ledger if r["decision"] == "admitted"
           for a in [r["admission"], *r.get("additional_admissions", [])] if 396 < a["registry_version"] <= 403}
    assert {r["root_id"] for r in latest_identities["records"]} == new
    uncx = read(HERE / "reviews/uncx-evaluation-reference-r401.json")
    local = HERE.parents[1]
    for item in (uncx["source"], uncx["registry_reference"], uncx["publication"]["registered_excerpt"]):
        assert sha256((local / item["path"]).read_bytes()).hexdigest() == item["sha256"]
    lines = (local / uncx["source"]["path"]).read_text().splitlines()
    for place in uncx["locations"]:
        assert "function " + place["function"] + "(" in lines[place["start_line"] - 1]
        assert lines[place["end_line"] - 1].strip() == "}"
    main = read(HERE / "reviews/primary-identity-reconciliation-r395.json")
    assert main["input_sha256"] == identities["previous_review_sha256"]
    assert [g["source_ids"] for g in main["groups"]] == [g["source_ids"] for g in prior["requires_main_review"]]
    huma = read(HERE / "reviews/huma-historical-builds-r396.json")
    primary, secondary = huma["builds"]
    local = HERE.parents[1] / "datasets/test_cases" / current[huma["source_id"]]["admission"]["case_id"] / "buggy"
    original = gzip.decompress((HERE / secondary["production_files_archive"]).read_bytes())
    assert sha256(original).hexdigest() == secondary["uncompressed_sha256"]
    for build in (primary, secondary):
        archive = gzip.decompress((HERE / build["metadata_archive"]).read_bytes())
        assert sha256(archive).hexdigest() == build["metadata_sha256"]
        record = loads(archive)
        assert record["runtimeMatch"] == record["creationMatch"] == "exact_match"
        for asset in build["assets"]:
            path = asset["upstream_path"]
            data = (local / path).read_bytes() if build is primary else loads(original)[path].encode()
            assert sha256(data).hexdigest() == asset["sha256"]
            digest = subprocess.check_output(["openssl", "dgst", "-keccak-256", "-binary"], input=data)
            assert "0x" + digest.hex() == record["metadata"]["sources"][path]["keccak256"]


def c4_policy_reviews():
    selection = read(CAT / "c4-candidate-policy-r291.json")
    raw = gzip.decompress((HERE / selection["ledger"]).read_bytes())
    ledger_hash = sha256(raw).hexdigest()
    assert selection["registry_version"] == 291 and ledger_hash == selection["ledger_sha256"]
    selected = sorted(r["id"] for r in loads(raw) if r["id"].startswith("c4/") and r["decision"] == "candidate")
    assert selected == selection["ids"]
    split = selection["split_at"]
    reviews = {}
    for group, keys in (("early", selected[:split]), ("late", selected[split:])):
        path = f"reviews/c4-candidate-policy-{group}-r291.json"
        doc = read(HERE / path)
        frozen_hash = doc.get("source_ledger", {}).get("sha256") or doc["inputs_sha256"]["review-ledger.json"]
        assert doc["registry_version"] == 291 and frozen_hash == ledger_hash, path
        assert [r["id"] for r in doc["records"]] == keys, path
        assert dict(Counter(r["decision"] for r in doc["records"])) == (doc.get("decision_counts") or doc["summary"])
        for row in doc["records"]:
            assert row["decision"] in {"proceed", "outside_scope", "insufficient_evidence", "same_root_candidate"}
            assert (row.get("context") or row.get("evidence")) and (row.get("gap") or row.get("open_gap"))
            assert row["sources"] and all(url.startswith("https://") for url in row["sources"])
            reviews[row["id"]] = {"review": path, "decision": row["decision"]}
    return reviews


def expansion_cohort(ledger, new_roots, confirmed):
    baseline_file = HERE.parents[1] / "datasets/cohorts/overgrant-r257.json"
    baseline = read(baseline_file)
    old = baseline["included"]
    family_text = gzip.decompress((CAT / "detector-definitions-r257.md.gz").read_bytes()).decode()
    families = tuple(dict.fromkeys(re.findall(r"^\|[^\n|]*\| \[?([A-E][1-3]) ", family_text, re.M)))
    assert len(families) == 12
    targets = {name: [] for name in families}
    existing = {r["admission"]["paper_root"]: [] for r in ledger if r["decision"] == "already_registered"}
    for row in ledger:
        if row["decision"] == "already_registered":
            key = row["admission"]["paper_root"]
            assert row["admission"]["finding_id"] in old[key]["findings"]
            existing[key].append(row["id"])
    members = {key: dict(project=value["project"], finding_ids=value["findings"], source_ids=existing.get(key, []),
                         origin="baseline") for key,value in old.items()}
    assert not members.keys() & new_roots.keys()
    for key, root in new_roots.items():
        members[key] = dict(project=root["project"],finding_ids=root["finding_ids"],source_ids=root["source_ids"],
                            origin="expansion",receipt=root["receipt"])
        for family in root["family_mapping"]:
            targets[family].append(key)
    finding_ids = [finding for row in members.values() for finding in row["finding_ids"]]
    assert len(finding_ids) == len(set(finding_ids))
    window = [key for key, row in members.items() if row["source_ids"]]
    assert len(window) == confirmed["independent_roots_lower_bound"]
    return dict(baseline_registry=baseline["registry_version"],baseline_path=str(baseline_file.relative_to(HERE.parents[1])),
                baseline_sha256=sha256(baseline_file.read_bytes()).hexdigest(),registry_version=confirmed["registry_version"],
                counts=dict(baseline=len(old),new=len(new_roots),in_window=len(window),combined=len(members),combined_findings=len(finding_ids)),
                root_id_note="原基线沿用数字根因 ID，新增沿用独立根因 ID。finding_ids 用于与登记库关联。",
                family_scope="仅为新增根因对冻结家族定义的映射，各家族可交叠。原基线工具成绩另见实验 279。",
                roots=members,in_window=window,new_family_targets=targets,
                new_without_direct_family=[k for k,v in new_roots.items() if not v["family_mapping"]])


def economic_exclusion_rechecks(batches):
    reconciliation_path = HERE / "reviews/economic-exclusion-reconciliation-r283.json"
    if not reconciliation_path.is_file():
        return {}

    frozen_path = CAT / "economic-exclusion-recheck-r283.json"
    frozen = read(frozen_path)
    reconciled = read(reconciliation_path)
    assert frozen["snapshot_registry_version"] == reconciled["snapshot_registry_version"] == 283
    assert frozen["selection"]["decision"] == "outside_scope"
    assert frozen["selection"]["exclude_previously_audited"]
    allowed = {"outside_scope", "candidate", "insufficient_evidence"}
    audited = {row["id"] for row in read(HERE / "exclusion-audit.json")}
    paths = [frozen_path]
    selected = {}
    for group, items in frozen["groups"].items():
        path = HERE / "reviews" / f"economic-exclusion-{group}-r283.json"
        paths.append(path)
        rows = read(path)
        assert [row["id"] for row in rows] == [item["id"] for item in items], group
        for item, row in zip(items, rows, strict=True):
            key = item["id"]
            assert key in batches[item["batch"]] and key not in selected and key not in audited, key
            assert row["decision"] in allowed and row["rationale"].strip() and row["sources"], key
            selected[key] = (item, row)
    assert reconciled["inputs_sha256"] == {
        path.relative_to(HERE).as_posix(): sha256(path.read_bytes()).hexdigest() for path in paths
    }

    records = reconciled["records"]
    assert [row["id"] for row in records] == list(selected)
    for row in records:
        key = row["id"]
        item, preliminary = selected[key]
        assert row["batch"] == item["batch"] and row["initial_reason"] == item["initial_reason"], key
        assert row["review_decision"] == preliminary["decision"] and row["decision"] in allowed, key
        assert row["rationale"].strip() and set(preliminary["sources"]) <= set(row["sources"]), key
        assert all(url.startswith("https://") for url in row["sources"]), key
    return {row["id"]: row for row in records}


def c4_provenance(ledger):
    records = []
    for name in ("early", "late", "reopened-r284"):
        records.extend(read(HERE / "reviews" / f"c4-provenance-{name}.json"))
    ids = {row["source_id"] for row in records}
    assert len(records) == len(ids)
    repairs = {r["source_id"]:r["repair"]["independent"] for r in records}
    for update in read(HERE / "reviews/c4-mitigation-updates-r291.json"):
        key = update["source_id"]
        dossier = HERE / update["dossier"]
        assert sha256(dossier.read_bytes()).hexdigest() == update["dossier_sha256"]
        data = read(dossier)
        assert key in ids and data["source_id"] == key and data["report_sha256"] == update["report_sha256"]
        assert data["fix"]["review_sha256"] == update["review_sha256"] and data["fix"]["issue_number"] == update["issue_number"]
        assert data["fix"]["review_status"] == update["status"] == "Resolved" and update["independent"] == "confirmed"
        repairs[key] = update["independent"]
    queued = {row["id"]: row["batch"] for row in ledger}
    pages = {path.stem: read(path) for path in (CAT / "reports").glob("*.json")}
    for row in records:
        key = row["source_id"]
        page = pages[key.split("/")[1]]
        finding = next(f for f in page["findings"] if f["id"] == key)
        assert row["report_sha256"] == page["sha256"] and row["report"] == finding["source"], key
        assert queued[key] == row["batch"], key
    candidates = {row["id"] for row in ledger if row["id"].startswith("c4/") and row["decision"] == "candidate"}
    citations = read(HERE / "reviews/c4-original-archive-citations-r304.json")
    snapshot = gzip.decompress((CAT / "review-ledger-r304.json.gz").read_bytes())
    assert sha256(snapshot).hexdigest() == citations["ledger_sha256"]
    selected = {r["id"] for r in loads(snapshot) if r["decision"] == "candidate" and r["id"].startswith("c4/")}
    assert len(citations["records"]) == citations["candidates"] == len(selected)
    assert {r["id"] for r in citations["records"]} == selected
    previous = {r["source_id"]: r["audited_version"]["status"] for r in records}
    for r in citations["records"]:
        assert pages[r["id"].split("/")[1]]["sha256"] == r["report_sha256"] and r["previous_status"] == previous[r["id"]]
    cited = [r for r in citations["records"] if r["source_files_cited"]]
    assert len(cited) == citations["with_citations"] and Counter(r["previous_status"] for r in cited) == citations["previous_status_of_cited"]
    return {
        "indexed_source_items": len(records),
        "current_candidates_with_provenance": len(candidates & ids),
        "current_candidates_without_provenance": sorted(candidates - ids),
        "current_candidate_version_references": dict(Counter(r["audited_version"]["status"] for r in records if r["source_id"] in candidates)),
        "original_report_citations_r304": {"reviewed": len(selected), "with_fixed_file_reference": len(cited),
                                          "previously_unknown": [r["id"] for r in cited if r["previous_status"] == "unknown"],
                                          "current_candidates_with_direct_citation": sum(r["id"] in candidates for r in cited)},
        "external_repair_review": dict(Counter(repairs.values())),
    }


def verify_release_attribution(root, decision, admission):
    version = decision["historical_version"]
    evidence = read(root / version["cross_chain_review"])
    previous = evidence["input"]
    assert sha256((root / previous["file"]).read_bytes()).hexdigest() == previous["sha256"]
    study = next(row for row in evidence["records"] if row["id"] == decision["source_id"])
    assert study["archive_release"]["revision"] == version["release_commit"] == decision["audit_commit"]
    records = {r["path"]: r for r in study["archived_compiler_metadata"]["file_identity_checks"]}
    archives = {r["path"]: r for r in study["archived_compiler_metadata"]["archive_metadata_checks"]}
    local = {r["path"]: r for r in admission["sources"]}
    source_dir = f"datasets/test_cases/{admission['case_id']}/buggy/"
    selected_archives = {a["path"] for a in version["compiler_archives"]}
    for record in version["compiler_archives"]:
        saved = archives[record["path"]]
        assert saved["git_blob"] == record["git_blob"] and saved["url"] == record["url"]
    production = [asset for asset in decision["assets"] if asset["kind"] == "production"]
    assert set(records) == {asset["upstream_path"] for asset in production}
    for asset in production:
        path = asset["upstream_path"]
        expected = records[path]
        raw = (root / source_dir / path).read_bytes()
        assert sha256(raw).hexdigest() == local[source_dir + path]["sha256"] == asset["sha256"]
        assert sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == expected["git_blob"] == asset["git_blob_sha"]
        assert expected["keccak256"] == asset["compiler_source_keccak256"]
        matched = selected_archives.intersection(expected["matching_archive_artifacts"])
        assert matched and matched == set(asset["archived_compiler_inputs"])
    doc = decision["report_document"]
    if doc.get("capture_scope") == "verified_excerpt":
        saved = root / source_dir / "../description/assets/report-excerpt.txt"
        assert sha256(saved.read_bytes()).hexdigest() == doc["sha256"]


def verify_named_implementation(decision, source_dir=None):
    version = decision["historical_version"]
    archive = gzip.decompress((HERE / version["metadata_archive"]).read_bytes())
    assert sha256(archive).hexdigest() == version["metadata_sha256"]
    record = loads(archive)
    assert record["address"].lower() == version["implementation"] == decision["deployment"]["address"]
    deployment = decision["deployment"]
    assert deployment["contract_role"] in {"direct", "implementation"}
    assert record["chainId"] == {"eth": "1", "bsc": "56", "opt": "10", "arb": "42161", "sei": "1329", "poly": "137"}[deployment["chain"]]
    mode = version["source_matching"]
    git_support = mode == "incident_named_contract_and_corroborated_git_files"
    declaration_support = mode == "incident_named_contract_and_corroborated_git_declaration"
    if git_support or declaration_support:
        assert record["creationMatch"] in {"match", "exact_match"} and record["runtimeMatch"] in {"match", "exact_match"}
    elif mode == "incident_named_contract_and_exact_runtime":
        assert record["runtimeMatch"] == "exact_match" and record["creationMatch"] is None
    else:
        assert record["creationMatch"] == record["runtimeMatch"] == "exact_match"
    assert record["matchId"] == version["match_id"] and record["verifiedAt"] == version["verified_at"]
    block = (record.get("deployment") or {}).get("blockNumber")
    assert (int(block) if block is not None else None) == version["deployment_block"]
    metadata = record["metadata"]
    assert metadata["compiler"]["version"] == version["compiler_version"]
    assets = {a["upstream_path"]: a for a in decision["assets"] if a["kind"] == "production"}
    targets = metadata["settings"]["compilationTarget"]
    compiler_paths = {a.get("compiler_input_path", path) for path, a in assets.items()}
    assert targets and targets.keys() <= compiler_paths
    for path, asset in assets.items():
        compiler_path = asset.get("compiler_input_path", path)
        assert compiler_path in {path, "/" + path}
        assert metadata["sources"][compiler_path]["keccak256"] == asset["compiler_source_keccak256"]
        if source_dir is not None:
            raw = (source_dir / path).read_bytes()
            assert sha256(raw).hexdigest() == asset["sha256"]
            digest = subprocess.check_output(["openssl", "dgst", "-keccak-256", "-binary"], input=raw)
            assert "0x" + digest.hex() == asset["compiler_source_keccak256"]
        if declaration_support:
            review = read(HERE / version["declaration_review"])
            assert review["source_id"] == decision["source_id"] and review["git_url"] in decision["primary_sources"]
            original = {}
            for name, ref in review["archives"].items():
                archived = gzip.decompress((HERE / ref["path"]).read_bytes())
                assert sha256(archived).hexdigest() == ref["sha256"]
                original[name] = archived
            assert original["compiler-metadata.json"] == archive
            assert sha256(original["compiler-input.sol"]).hexdigest() == asset["sha256"]
            assert len(assets) == 1 and review["compiler_source_keccak256"] == asset["compiler_source_keccak256"]
            git_file = original["git-file.sol"]
            assert sha1(b"blob " + str(len(git_file)).encode() + b"\0" + git_file).hexdigest() == review["git_blob"]
            assert review["git_url"].endswith("/blob/" + review["git_revision"] + "/" + review["git_path"])
            name = targets[compiler_path].encode()
            for content in (git_file, original["compiler-input.sol"]):
                normalized = content.replace(b"\r\n", b"\n")
                markers = list(re.finditer(rb"^contract " + re.escape(name) + rb"\b", normalized, re.M))
                assert len(markers) == 1
                assert sha256(normalized[markers[0].start():].rstrip()).hexdigest() == review["normalized_declaration_sha256"]
        if git_support:
            git = asset["independent_git_source"]
            assert git["commit"] == version["corroborating_git_revision"] and git["path"] == path
            assert git["url"] in decision["primary_sources"]
            assert re.fullmatch(r"https://github\.com/[^/]+/[^/]+/blob/" + re.escape(git["commit"] + "/" + path), git["url"])
            assert re.fullmatch(r"[0-9a-f]{40}", git["git_blob"])
            if "archive" in git:
                assert git["compiler_line_endings"] == "CRLF_to_LF"
                blob = gzip.decompress((HERE / git["archive"]).read_bytes())
                assert b"\r\n" in blob and sha256(blob).hexdigest() == git["sha256"]
                assert sha1(b"blob " + str(len(blob)).encode() + b"\0" + blob).hexdigest() == git["git_blob"]
                compiler_input = blob.replace(b"\r\n", b"\n")
                assert sha256(compiler_input).hexdigest() == asset["sha256"]
                if source_dir is not None:
                    assert raw == compiler_input
            else:
                assert git["sha256"] == asset["sha256"] and git["git_blob"] == asset["git_blob_sha"]
                if source_dir is not None:
                    assert sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == git["git_blob"]


def c4_archive_decisions(ledger):
    archive = read(HERE / "reviews/c4-archive-reconciliation-r331.json")
    snapshot = gzip.decompress((HERE / archive["snapshot"]).read_bytes())
    assert sha256(snapshot).hexdigest() == archive["snapshot_sha256"]
    selected = {r["id"] for r in loads(snapshot) if r["id"].startswith("c4/") and r["decision"] == "candidate"}
    reviews = {}
    for path, digest in archive["reviews"].items():
        raw = (HERE / path).read_bytes()
        assert sha256(raw).hexdigest() == digest, path
        for record in loads(raw)["records"]:
            source = record.get("id") or record["source_id"]
            assert source not in reviews
            reviews[source] = (path, record["decision"])
    current = {r["id"]: r["decision"] for r in ledger}
    assert selected == set(reviews) == {r["id"] for r in archive["records"]}
    assert len(archive["records"]) == len(selected)
    for row in archive["records"]:
        assert reviews[row["id"]] == (row["review"], row["review_decision"])
        assert current[row["id"]] == row["decision"]
    counts = Counter(current[key] for key in selected)
    assert counts == archive["decisions"]
    return {"frozen_registry": archive["frozen_registry"], "reviewed": len(selected), "decisions": dict(counts)}


def progress():
    months, batches = products()
    assert read(CAT / "months.json") == months and read(CAT / "batches.json") == batches
    assert not months["unreconciled_reports"]
    manifest = read(HERE / "manifest.json")
    root = HERE.parents[1]
    snapshot = gzip.decompress((root / manifest["registry_snapshot"]).read_bytes())
    assert sha256(snapshot).hexdigest() == manifest["inputs"]["datasets/manifest.json"]
    for original, archive in manifest["catalog_snapshots"].items():
        frozen = gzip.decompress((HERE / archive).read_bytes())
        assert sha256(frozen).hexdigest() == manifest["inputs"][original], archive
    baseline = root / manifest["reference_root"]
    assert sha256(baseline.read_bytes()).hexdigest() == manifest["inputs"][manifest["reference_root"]]
    assert len(read(baseline)["included"]) == manifest["baseline_roots"]
    assert sha256(gzip.decompress((CAT / "c4-public-index.html.gz").read_bytes())).hexdigest() == read(CAT / "sources.json")["c4"]["sha256"]
    decisions = {"candidate", "outside_scope", "insufficient_evidence", "already_registered", "admitted", "corroborating"}
    language = inventory()
    assert language == read(CAT / "language-scope.json")
    originals = {row["id"]: row for row in read(HERE / "reviews/noya-original-review.json")}
    original_pointers = read(CAT / "noya-primary-submissions.json")
    assert set(originals) == {row["id"] for row in original_pointers}
    for item in original_pointers:
        assert item["submission"] in originals[item["id"]]["sources"]
    adjudications = read(HERE / "adjudications.json")
    final_reviews = {row["id"]:row for row in adjudications}
    assert len(final_reviews) == len(adjudications)
    baseline_cases = {row["case_id"]:row for row in loads(snapshot)["cases"]}
    incidents = read(CAT / "dhl-incidents.json")
    incident_rows = {row["id"]: row for row in incidents}
    for row in adjudications:
        admissions = [row["admission"]] if row["admission"] else []
        assert bool(admissions) == (row["decision"] in {"already_registered", "admitted"})
        assert admissions or not row.get("additional_admissions")
        for acc in [*admissions, *row.get("additional_admissions", [])]:
            for source in acc["sources"]:
                assert sha256((root / source["path"]).read_bytes()).hexdigest() == source["sha256"]
            if row["decision"] == "already_registered":
                assert acc["case_id"] in baseline_cases
                assert acc["finding_id"] in read(baseline)["included"][acc["paper_root"]]["findings"]
            elif row["decision"] == "admitted":
                receipt = read(root / acc["receipt"])
                assert receipt["case_id"] == acc["case_id"] and receipt["registry_after"] == acc["registry_version"]
                decision_path = root / receipt["decision"]
                assert sha256(decision_path.read_bytes()).hexdigest() == receipt["decision_sha256"]
                decision = read(decision_path)
                assert decision["source_id"] == row["id"] and acc["case_id"] == decision["case_id"]
                if row["id"] in incident_rows and decision.get("catalog_identity"):
                    assert decision["catalog_identity"] == incident_identity(incident_rows[row["id"]])
                ordered = [decision, *decision.get("additional_findings", [])]
                registered = read(root / "datasets/test_cases" / acc["case_id"] / "description/assets/evaluation-reference.json")["findings"]
                assert [f["id"] for f in registered] == [f["finding_id"] for f in ordered]
                source_admissions = [row["admission"], *row.get("additional_admissions", [])]
                assert [a["finding_id"] for a in source_admissions] == [acc["case_id"] + "/" + f["finding_id"] for f in ordered]
                for extra, finding in zip(source_admissions[1:], ordered[1:], strict=True):
                    assert extra["family_mapping"] == finding["family_mapping"]
                if decision.get("historical_version", {}).get("source_matching") == "project_attribution_and_archived_compiler_metadata":
                    verify_release_attribution(root, decision, acc)
                if decision.get("historical_version", {}).get("source_matching") in {
                    "incident_named_implementation_and_archived_compiler_match", "incident_named_contract_and_archived_compiler_match",
                    "incident_named_contract_and_exact_runtime", "incident_named_contract_and_corroborated_git_files",
                    "incident_named_contract_and_corroborated_git_declaration",
                }:
                    verify_named_implementation(decision, root / "datasets/test_cases" / acc["case_id"] / "buggy")
    all_ids = [key for batch in batches.values() for key in batch]
    assert len(all_ids) == len(set(all_ids))
    rechecks = economic_exclusion_rechecks(batches)
    previous_ledger = gzip.decompress((CAT / "review-ledger-r284.json.gz").read_bytes())
    frozen_ledger = loads(previous_ledger)
    policy_reviews = incident_policy_reviews(frozen_ledger, sha256(previous_ledger).hexdigest())
    audit_reviews = c4_policy_reviews()
    incident_relations = incident_root_relations(policy_reviews)
    applied_rechecks = set()
    summaries, totals, ledger = {}, Counter(), []
    languages_screened = 0
    for name, ids in batches.items():
        path = HERE / "reviews" / (name + ".json")
        rows = read(path) if path.is_file() else []
        checked = [row["id"] for row in rows]
        individually_checked = set(checked)
        assert len(checked) == len(set(checked)) and set(checked) <= set(ids), name
        individual_count = len(rows)
        for key in ids:
            if key in checked or not key.startswith("c4/"):
                continue
            scope = language.get(key.split("/")[1], {})
            if scope.get("exclusively_non_solidity"):
                rows.append(dict(id=key, decision="outside_scope", reason="language_inventory",
                                 rationale="审计范围逐文件清点均为 " + "、".join(scope["languages"]) + "。",
                                 sources=[scope["scope_section"],scope["source"]], admission=None))
                checked.append(key)
        screened_count = len(rows)-individual_count
        languages_screened += screened_count
        counts = Counter()
        for row in rows:
            key = row["id"]
            stage = "publication_review" if key in individually_checked else "source_file_inventory"
            if key in originals:
                row = originals[key]
                stage = "original_submission_review"
            if key in rechecks:
                recheck = rechecks[key]
                assert key in individually_checked and recheck["batch"] == name, key
                assert row["decision"] == "outside_scope" and row["reason"] == recheck["initial_reason"], key
                decision = recheck["decision"]
                reason = row["reason"] if decision == "outside_scope" else "economic_exclusion_" + decision
                row = {**row, "decision": decision, "reason": reason, "rationale": recheck["rationale"],
                       "sources": list(dict.fromkeys([*row["sources"], *recheck["sources"]]))}
                stage = "economic_exclusion_recheck"
                applied_rechecks.add(key)
            if key in final_reviews:
                row = {**row, **final_reviews[key]}
                stage = "primary_reviewer"
            assert row["decision"] in decisions and row["reason"] and row["rationale"].strip(), row["id"]
            assert row["sources"] and all(url.startswith("https://") for url in row["sources"]), row["id"]
            if row["decision"] in {"already_registered", "admitted"}:
                assert row["admission"] and row["admission"]["finding_id"], row["id"]
            else:
                assert row["admission"] is None, row["id"]
            counts[row["decision"]] += 1
            scope = language.get(row["id"].split("/")[1], {}) if row["id"].startswith("c4/") else {}
            ledger.append(dict(id=row["id"], batch=name, stage=stage, decision=row["decision"],
                               reason=row["reason"], rationale=row["rationale"], sources=row["sources"], family_mapping=row.get("family_mapping"),
                               outside_solidity_inventory=bool(scope.get("exclusively_non_solidity")),
                               admission=row["admission"], additional_admissions=row.get("additional_admissions",[])))
        pending = [key for key in ids if key not in checked]
        ledger.extend(dict(id=key, batch=name, stage="pending", decision=None) for key in pending)
        totals.update(counts)
        summaries[name] = dict(size=len(ids), reviewed=len(rows), individual_reviews=individual_count,
                               language_inventory_only=screened_count, decisions=dict(counts), pending=pending)
    assert set(final_reviews) <= set(all_ids)
    assert applied_rechecks == set(rechecks)
    summary = dict(baseline_registry=manifest["baseline_registry_version"], source_items=len(all_ids),
                   reviewed=sum(totals.values()), pending=len(all_ids)-sum(totals.values()),
                   authored_item_records=sum(totals.values())-languages_screened, language_inventory_only=languages_screened,
                   in_verified_non_solidity_inventories=sum(bool(row.get("outside_solidity_inventory")) for row in ledger),
                   decisions=dict(totals), batches=summaries)
    dates = {row["id"]:row["date"] for row in incidents}
    citations = {row["id"]: row["source"] for row in incidents}
    c4_titles = {}
    for page in (CAT / "reports").glob("*.json"):
        report = read(page)
        dates.update({row["id"]:report["date"] for row in report["findings"]})
        citations.update({r["id"]: r["source"] for r in report["findings"]})
        c4_titles.update({r["id"]: r["title"] for r in report["findings"]})
    titles = {r["id"]: c4_titles[r["id"]] for r in ledger if r["id"] in c4_titles
              and r["decision"] in {"admitted", "already_registered"}}
    label = re.compile(r"\baccess[ -]+control\b", re.IGNORECASE)
    summary["c4_confirmed_finding_titles"] = {
        "source_items": len(titles), "pattern": label.pattern,
        "matching_ids": sorted(key for key, title in titles.items() if label.search(title)),
    }
    heading_review = read(HERE / "reviews/dhl-catalogue-coverage-r331.json")
    heading_ids = set(heading_review["access_control_heading_source_ids"])
    assert len(heading_ids) == heading_review["access_control_heading_total"]
    assert heading_ids <= {r["id"] for r in incidents}
    assert sha256(("\n".join(sorted(heading_ids)) + "\n").encode()).hexdigest() == heading_review["matched_heading_id_set_sha256"]
    assert heading_review["matched_heading_id_set_sha256"] == read(
        HERE / "reviews/dhl-access-control-labels-r291.json"
    )["matched_id_set_sha256"]
    summary["dhl_access_control_headings"] = {
        "source_items": len(incidents), "matching_titles": len(heading_ids),
        "decisions": dict(Counter(r["decision"] for r in ledger if r["id"] in heading_ids)),
    }
    publication_reports = incident_publication_batches()
    history = verify_dhl_history()
    first_appearances = {r["id"]: r for r in history["records"]}
    summary["dhl_directory_history"] = {
        "source_items": len(first_appearances), "first_parent_directory_commits": history["first_parent_directory_commits"],
        "unique_readme_blobs": history["unique_readme_blobs"],
        "first_matching_label_after_window": [r["id"] for r in history["records"]
                                              if r["committed_at_utc"][:10] >= manifest["dates"]["end_exclusive"]],
    }
    summary["dhl_r331_candidate_publication_batches"] = dict(sorted(Counter(publication_reports.values()).items()))
    for row in ledger:
        row["source_date"] = dates[row["id"]]
        if row["id"] in first_appearances:
            observed = first_appearances[row["id"]]
            row["first_matching_directory_commit_at"] = observed["committed_at_utc"]
            row["first_matching_directory_citation"] = observed["url"]
        if row["id"] in publication_reports:
            row["publication_version_review"] = publication_reports[row["id"]]
        if row["id"] in audit_reviews:
            row["audit_policy_review"] = audit_reviews[row["id"]]
        if row["decision"] == "corroborating":
            confirmation = final_reviews[row["id"]]
            canonical = final_reviews[confirmation["canonical_source_id"]]
            assert canonical["decision"] == "admitted" and row["admission"] is None
            assert confirmation["canonical_finding_id"] == canonical["admission"]["finding_id"]
            assert citations[row["id"]] in row["sources"] and citations[canonical["id"]] in row["sources"]
            row["canonical_source_id"] = canonical["id"]
            row["canonical_finding_id"] = confirmation["canonical_finding_id"]
            row["publication_url"] = citations[row["id"]]
        if row["id"] in policy_reviews:
            row["incident_policy_review"] = policy_reviews[row["id"]]
        if row["id"] in incident_relations:
            row["same_published_root_as"] = incident_relations[row["id"]]
    years = sorted({date[:4] for date in dates.values()})
    sources = ("c4", "dhl")
    summary["by_year"] = {
        year: dict(Counter(row["decision"] or "pending" for row in ledger if row["source_date"][:4]==year))
        for year in years
    }
    summary["by_source"] = {
        source: dict(Counter(row["decision"] or "pending" for row in ledger if row["id"].startswith(source + "/")))
        for source in sources
    }
    summary["reason_counts"] = {
        source: {label: dict(Counter(r["reason"] for r in ledger
                                    if r["id"].startswith(source + "/") and r["decision"] == label).most_common())
                 for label in ("outside_scope", "insufficient_evidence")}
        for source in sources
    }
    summary["by_source_year"] = {
        source: {
            year: dict(Counter(row["decision"] or "pending" for row in ledger
                               if row["id"].startswith(source + "/") and row["source_date"][:4] == year))
            for year in years
        }
        for source in sources
    }
    summary["by_source_month"] = {}
    for source, count_field in (("c4", "c4_verified_findings"), ("dhl", "dhl_source_items")):
        counts = {m["month"]: Counter() for m in months["monthly"]}
        for row in ledger:
            if row["id"].startswith(source + "/"):
                counts[row["source_date"][:7]][row["decision"] or "pending"] += 1
        assert all(sum(counts[m["month"]].values()) == m[count_field] for m in months["monthly"])
        summary["by_source_month"][source] = {month: dict(counter) for month, counter in counts.items()}
    summary["exclusion_audit"] = audit_exclusions(batches, ledger, frozen_ledger, manifest["review"]["excluded_audit_per_batch"])
    summary["c4_candidate_policy_review"] = {
        "reviewed": len(audit_reviews),
        "literature_decisions": dict(Counter(review["decision"] for review in audit_reviews.values())),
        "current_decisions": dict(Counter(row["decision"] for row in ledger if row["id"] in audit_reviews)),
    }
    summary["dhl_candidate_policy_review"] = {
        "reviewed": len(policy_reviews),
        "literature_decisions": dict(Counter(review["decision"] for review in policy_reviews.values())),
        "current_decisions": dict(Counter(row["decision"] for row in ledger if row["id"] in policy_reviews)),
        "same_published_root_groups": len(set(incident_relations.values())),
        "source_items_in_those_groups": len(incident_relations),
    }
    if rechecks:
        summary["economic_exclusion_recheck"] = {
            "reviewed": len(rechecks),
            "review_decisions": dict(Counter(row["review_decision"] for row in rechecks.values())),
            "reconciled_decisions": dict(Counter(row["decision"] for row in rechecks.values())),
            "decisions_after_primary_review": dict(Counter(row["decision"] for row in ledger if row["id"] in rechecks)),
            "primary_reviewed": len(set(rechecks) & set(final_reviews)),
        }
    summary["c4_provenance"] = c4_provenance(ledger)
    summary["c4_historical_archive_review"] = c4_archive_decisions(ledger)
    verify_recent_review_archives(ledger)
    return summary, sorted(ledger,key=lambda item:item["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update the progress checkpoint")
    result, ledger = progress()
    rebuild = parser.parse_args().write
    quality = read(HERE / "reviews/admission-quality-r396.json")
    editorial = {r["root_id"]: r["authorization"]["editorial_proposal"] for r in quality["entries"]
                 if "editorial_proposal" in r["authorization"]}
    unique = {}
    for row in ledger:
        if row["decision"] != "admitted":
            continue
        for admission in [row["admission"], *row["additional_admissions"]]:
            key = admission.get("root_id",admission["finding_id"])
            receipt = read(HERE.parents[1] / admission["receipt"])
            decision = read(HERE.parents[1] / receipt["decision"])
            family = admission.get("family_mapping", row["family_mapping"])
            items = [decision, *decision.get("additional_findings", [])]
            item = next(f for f in items if decision["case_id"] + "/" + f["finding_id"] == admission["finding_id"])
            authorization = editorial[key] if key in editorial else item["authorization"]
            assert all(authorization[k] for k in ("operation", "policy_holder", "effective_decider", "exceeded_scope"))
            root = unique.setdefault(key,dict(root_id=key,project=decision["project"],finding_ids=[],source_ids=[],
                                              publications=[],receipt=admission["receipt"],family_mapping=family,
                                              authorization=authorization,authorization_source="r396_narrative_review" if key in editorial else "admission"))
            root["family_mapping"] = sorted(set(root["family_mapping"]) | set(family))
            if decision["case_id"] == "uncx-vesting-v2-2026-10":
                root["full_function_evidence"] = "reviews/uncx-evaluation-reference-r401.json"
            if admission["finding_id"] not in root["finding_ids"]:
                root["finding_ids"].append(admission["finding_id"])
            if row["id"] not in root["source_ids"]:
                root["source_ids"].append(row["id"])
                root["publications"].append(dict(source_id=row["id"],date=row["source_date"],url=decision["report"]))
    by_finding = {finding: entry for entry in unique.values() for finding in entry["finding_ids"]}
    for row in ledger:
        if row["decision"] == "corroborating":
            entry = by_finding[row["canonical_finding_id"]]
            assert row["canonical_source_id"] in entry["source_ids"] and row["id"] not in entry["source_ids"]
            entry["source_ids"].append(row["id"])
            entry["publications"].append(dict(source_id=row["id"], date=row["source_date"], url=row["publication_url"]))
    recall_review = "reviews/recall-three-archive-r304.json"
    overlap = read(HERE / recall_review)["root_reconciliation"]
    primary = {r["id"]: r for r in ledger if r["decision"] == "admitted"}
    source, target = primary[overlap["from"]], primary[overlap["to"]]
    assert overlap["relation"] == "same_root_in_part" and source["admission"]["finding_id"] != target["admission"]["finding_id"]
    by_finding[target["admission"]["finding_id"]]["additional_publication_branches"] = [
        {"source_id": source["id"], "scope": overlap["scope"], "review": recall_review}
    ]
    gte_review = "reviews/gte-archives-r331.json"
    effect = next(r for r in read(HERE / gte_review)["relations"] if r["decision"] == "same_root_different_reported_effect")
    companion = "c4/2025-08-gte-perps-and-launchpad/H-08"
    assert next(r for r in ledger if r["id"] == companion)["decision"] == "outside_scope"
    target_finding = primary[effect["counted_source"]]["admission"]["finding_id"]
    by_finding[target_finding]["additional_publication_branches"] = [
        {"source_id": companion, "scope": effect["basis"], "review": gte_review}
    ]
    roots = {"baseline_registry":result["baseline_registry"],"new_independent_roots":len(unique),
             "projects":dict(sorted(Counter(r["project"] for r in unique.values()).items())),
             "family_memberships":dict(sorted(Counter(f for r in unique.values() for f in r["family_mapping"]).items())),
             "without_direct_family":sum(not r["family_mapping"] for r in unique.values()),"entries":list(unique.values())}
    previous_roots = {}
    for row in ledger:
        if row["decision"] == "already_registered":
            previous_roots.setdefault(row["admission"]["paper_root"], []).append(row["source_date"])
    # Use the earliest in-window disclosure or incident date for multiply documented roots.
    first_publications = [min(entry["publications"], key=lambda pub:(pub["date"], pub["source_id"])) for entry in unique.values()]
    dates = [pub["date"] for pub in first_publications]
    by_source_year = {}
    for pub in first_publications:
        source = pub["source_id"].split("/", 1)[0]
        by_source_year.setdefault(source, Counter())[pub["date"][:4]] += 1
    dates.extend(min(group) for group in previous_roots.values())
    result["confirmed_in_window"] = {
        "registry_version": max((a["registry_version"] for row in primary.values()
                                 for a in [row["admission"], *row["additional_admissions"]]), default=result["baseline_registry"]),
        "new_independent_roots": len(unique),
        "new_roots_by_first_source_year": by_source_year,
        "previously_registered_independent_roots": len(previous_roots),
        "independent_roots_lower_bound": len(dates),
        "year_of_first_in_window_source": dict(sorted(Counter(date[:4] for date in dates).items())),
        "month_of_first_in_window_source": {m: sum(date.startswith(m) for date in dates)
                                           for m in result["by_source_month"]["c4"]},
    }
    cohort = expansion_cohort(ledger, unique, result["confirmed_in_window"])
    for fname, data in (("progress.json", result), ("review-ledger.json", ledger), ("admitted-roots.json",roots),
                        ("expansion-cohort.json", cohort)):
        if rebuild:
            write(HERE / fname, data)
        else:
            assert read(HERE / fname) == data, f"{fname} does not match review files"
    print(result["source_items"], "来源条目；", result["reviewed"], "已初审；", result["pending"], "待初审。", result["decisions"])
