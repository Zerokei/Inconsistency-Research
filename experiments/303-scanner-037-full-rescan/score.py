"""Score the frozen Scanner reports by authorization root and independent false-positive claim."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import re

from common import BASE, EX, HERE, OLD, PRODUCT, ROOT, canonical, digest, file_hash, manifest, read, rel, save
from scanner.evidence import SourceIndex, citations
from scanner.reporting import FINAL, completion
from scanner.review import parsed_response


COHORTS = ("paper", "window", "old_window")
RETESTS = ("compiler-retest","runtime-retest")


def ids(values):
    return sorted(values, key=lambda v: (not str(v).isdigit(), int(v) if str(v).isdigit() else str(v)))


def ratio(numerator, denominator):
    return round(100 * numerator / denominator, 2) if denominator else None


def project_identity(key, job):
    # A single contest commit can be processed in several Solidity compilation units.
    if job["group"] == "deployments":
        return [job["project"], job["scenario"]]
    return [re.sub(r"-part-[0-9]+$", "", key)]


def prior_sets(roots):
    paper = {k for k, root in roots.items() if root["scope"] == "paper"}
    previous = read(BASE / "scores.json")["roots"]
    development = read(EX / "301-overgrant-evaluation-r412/results.json")
    assert set(development["roots"]) == paper
    old_targets = read(EX / "294-target-candidate-review/scores.json")["roots"]
    later = read(EX / "299-recovered-candidate-review/results.json")
    gap = paper & (old_targets.keys() | {k for k, row in later["roots"].items() if row["original_target_gap"]}
                   | set(later["summary"]["original_roots_without_review"]))
    best = {k for k, v in development["roots"].items() if "scanner" in v["hit_by"]}
    assert len(best) == development["tools"]["scanner"]["tp"]
    return {
        "full_032": {k for k in roots if k in previous and previous[k]["status"] == "matched"},
        "development": best,
        "retained_target_gap": gap,
    }


def selected_runs():
    selected = {}
    for name in RETESTS:
        run = HERE / name
        jobs = read(run/"projects.json")
        assert not selected.keys() & jobs.keys()
        selected.update({key:run for key in jobs})
    return selected


def request_counts(wires):
    counts = {stage: Counter() for stage in ("decider", "taint")}
    for (stage, wire), key in sorted(wires.items()):
        available = [folder for folder in (HERE,*(HERE / n for n in RETESTS))
                     if (folder/"requests"/wire[:2]/(wire+".json")).is_file()]
        if not available:
            counts[stage]["missing"] += 1
            continue
        directory=available[0]
        row=read(directory/"requests"/wire[:2]/(wire+".json"))
        assert row["stage"] == stage and row["wire"] == wire
        if row["sha256"]:
            cached = directory / "receipts" / key / (wire + ".json")
            assert file_hash(cached) == row["sha256"]
            if row["origin"] != "live":
                origin = ROOT / row["origin"]
                if origin.name == wire + ".json" and origin.parent.name == key:
                    assert file_hash(origin) == row["sha256"]
                else:
                    record = read(origin)
                    assert record["request_sha256"] == wire
                    assert parsed_response(record) == read(cached)["response"]
        label = "new" if row["origin"] == "live" else "reused"
        counts[stage][label if row.get("sha256") else "missing"] += 1
    return {s: dict(sorted(c.items())) for s, c in counts.items()}


@lru_cache(maxsize=96)
def source_text(sha):
    archived = next(folder/"sources"/sha[:2]/(sha+".gz") for folder in (HERE,*(HERE/n for n in RETESTS))
                    if (folder/"sources"/sha[:2]/(sha+".gz")).is_file())
    raw = gzip.decompress(archived.read_bytes())
    assert digest(raw) == sha
    return raw.decode()


def complete_profile(report, rows):
    if any(v["status"] != "static_only" for v in report["detectors"].values()):
        return False
    if any(r["status"] not in FINAL for r in rows):
        return False
    index = SourceIndex([{**s, "text": source_text(s["sha256"])} for s in report["sources"]])
    for row in rows:
        det = row["detector"]
        original = report["detectors"][det]["items"][row["index"]]
        item = {**original, "status": row["status"], "answer": row.get("answer"), "stages": row["stages"]}
        if item["review_task_id"] and completion(det,item)["status"] in ("partial","unresolved","pending"):
            return False
        if any(c["resolution"] != "resolved" for c in citations(det,item,index)):
            return False
    return True


def reference_covered(root, reference, production, inherited):
    # Exact production bytes, or a replay-verified relocation from the earlier project scan.
    for case in root["cases"]:
        group, name = case.split("/", 1)
        by_finding = reference["cases"][group][name]["findings"]
        anchored = False
        for finding in root["findings"]:
            if finding not in by_finding:
                continue
            for loc in by_finding[finding]["locations"]:
                if loc["role"] in {"root_cause", "entry_point"} and loc["sha256"] in production:
                    anchored = True
            for relocated in inherited.get((case, finding), ()):
                if relocated["sha256"] in production:
                    anchored = True
        if not anchored:
            return False
    return True


def detector_scores(roots, hits, labels, reports):
    targets = read(EX / "301-overgrant-evaluation-r412/results.json")["roots"]
    by_scope = {}
    for scope in COHORTS:
        domain = {k for k, row in roots.items() if row["scope"] == scope}
        rows = {}
        for d in read(PRODUCT / "scanner/catalog.json"):
            det = d["id"]
            detected = {k for k in domain if any(r[2] == det for r in hits.get(k, ()))}
            groups = {kind: [group for group, alerts in bucket.items() if any(r[2] == det for r in alerts)]
                      for kind, bucket in labels[scope].items()}
            row = dict(title=d["title"], reports=reports[scope, det], all_gt_hits=ids(detected),
                       fp=len(groups["fp_groups"]), outside_known=len(groups["other"]), pending=len(groups["pending"]))
            if scope == "paper":
                target = {k for k, old in targets.items() if d["key"] in old["detector_targets"]}
                tp = detected & target
                row.update(targets=len(target),target_hits=ids(tp), other_gt_hits=ids(detected-target),
                           target_recall_pct=ratio(len(tp),len(target)),
                           target_precision_pct=ratio(len(tp),len(tp)+row["fp"]))
            rows[det]=row
        by_scope[scope]=rows
    return by_scope


def score(progress=False,first_pass=False):
    plan = manifest()
    roots = read(HERE / "roots.json")
    projects = read(HERE / "projects.json")
    case_roots = defaultdict(set)
    for root, row in roots.items():
        for case in row["cases"]:
            case_roots[case].add(root)
    hits = defaultdict(list)
    labels = {scope: {kind: defaultdict(list) for kind in ("fp_groups", "other", "pending")} for scope in COHORTS}
    unjudged = defaultdict(list)
    waiting = defaultdict(list)
    scope_counts = defaultdict(Counter)
    stage_counts = defaultdict(Counter)
    det_states = Counter()
    wires = {}
    seals = {}
    case_projects = defaultdict(set)
    job_gaps = defaultdict(set)
    clean_sources = defaultdict(set)
    original_ref = read(OLD / "evaluation-roots.json")
    detector_reports = Counter()
    selected = {} if first_pass else selected_runs()
    relocations = defaultdict(list)
    for path in (BASE / "evaluation" / "production-coordinates").glob("*/*/*/*.json"):
        for finding, rows in read(path).items():
            case = ("pending_review/" if path.parts[-4] == "pending-c4" else "test_cases/") + path.stem
            if path.parts[-4] == "deployments" and path.stem in original_ref["cases"]["pending_review"]:
                case = "pending_review/" + path.stem
            relocations[case, finding].extend(row["scanned"] for row in rows)
    for job, meta in sorted(projects.items()):
        directory=selected.get(job,HERE)
        allowed = set.union(*(case_roots[c] for c in meta["cases"]))
        scopes = {roots[r]["scope"] for r in allowed}
        assert len(scopes) == 1
        scope = scopes.pop()
        bucket = scope_counts[scope]
        bucket["projects"] += 1
        bucket["complete_source_scope"] += int(meta["scope_complete"])
        if not meta["scope_complete"]:
            job_gaps[job].add("source_scope_partial")
        for root in allowed:
            case_projects[root].add(job)
        outcome = directory / "outcomes" / (job + ".json.gz")
        is_final_run = outcome.is_file()
        packet = directory / "alerts" / (job + ".json")
        if not is_final_run and progress:
            outcome = directory / "probe" / (job + ".json.gz")
        if not (outcome.is_file() and packet.is_file()):
            if not progress:
                raise ValueError(f"缺项目检测记录 {job}")
            waiting[scope].append(job)
            job_gaps[job].add("scan_pending")
            continue
        bucket["outcome_scopes"] += int(is_final_run)
        stats = read(outcome)
        alerts = read(packet)
        assert stats["job"] == alerts["job"] == job
        assert alerts["cases"] == meta["cases"]
        raw = {a["id"]: a for a in alerts["alerts"]}
        confirmed = {o["alert"] for o in stats["items"] if o["status"] == "confirmed"}
        assert set(raw) == confirmed and len(raw) == len(alerts["alerts"]), job
        bucket["confirmed_claims_before_root_matching"] += len(raw)
        bucket["confirmed_entries_and_profiles"] += sum(o["status"] == "confirmed" for o in stats["items"])
        profile_rows = defaultdict(list)
        for o in stats["items"]:
            profile_rows[o["profile"]].append(o)
            stage_counts[scope][o["status"]] += 1
            for s in o["stages"]:
                if s.get("request_sha256"):
                    request_key = (s["stage"], s["request_sha256"])
                    assert wires.setdefault(request_key, s["cache_key"]) == s["cache_key"]
        index = directory / "runs" / job / "index.json"
        for number, profile in enumerate(read(index)["profiles"], 1):
            bucket["compiler_profiles"] += 1
            det_states.update(profile["stages"].values())
            if "incomplete" in profile["stages"].values():
                job_gaps[job].add("static_analysis_partial")
                continue
            raw_profile = read(ROOT / profile["path"])
            rows = profile_rows[number]
            assert sum(len(d["items"]) for d in raw_profile["detectors"].values()) == len(rows)
            if not complete_profile(raw_profile, rows):
                job_gaps[job].add("review_partial")
            else:
                clean_sources[job].update(s["sha256"] for s in raw_profile["sources"] if s["role"] == "production")
        judgments = directory / "judgments" / (job + ".json")
        decisions = read(judgments) if judgments.exists() else {}
        if set(decisions) - confirmed:
            raise ValueError(f"裁决引用未报告的报警 {job} {set(decisions) - confirmed}")
        for aid, a in raw.items():
            dest = (job, aid)
            detector_reports[scope, a["detector"]] += 1
            if aid not in decisions:
                unjudged[scope].append(dest)
                job_gaps[job].add("root_review_pending")
                continue
            d = decisions[aid]
            assert isinstance(d["basis"], str) and d["basis"].strip() and d["evidence"], dest
            assert all(isinstance(d[k],list) and all(isinstance(x,str) and x.strip() for x in d[k])
                       for k in ("matches","fp_groups","other","pending")), dest
            assert any(d[k] for k in ("matches","fp_groups","other","pending")), dest
            assert set(d["matches"]) <= allowed, (dest, set(d["matches"]) - allowed)
            locator = [job, aid, a["detector"]]
            for root in set(d["matches"]):
                hits[root].append(locator)
            for kind in labels[scope]:
                for group in set(d[kind]):
                    identity = "/".join([*project_identity(job, meta), group])
                    labels[scope][kind][identity].append(locator)
        for f in (index, outcome, packet, judgments):
            if f.exists():
                seals[rel(f)]=file_hash(f)
    assert set(case_projects) == set(roots)
    if not progress and (any(unjudged.values()) or any(waiting.values())):
        raise ValueError(f"尚有 {sum(map(len, unjudged.values()))} 条报警或 {sum(map(len, waiting.values()))} 个场景待完成")
    prior = prior_sets(roots)
    statistics = {}
    incomplete_roots = {}
    for root, details in roots.items():
        if root in hits:
            continue
        applicable = case_projects[root]
        gaps = set().union(*(job_gaps[key] for key in applicable))
        if not gaps:
            sources = set.union(*(clean_sources[key] for key in applicable))
            if not reference_covered(details, original_ref, sources, relocations):
                gaps.add("reference_source_unverified")
        if gaps:
            incomplete_roots[root] = sorted(gaps)
    for scope in COHORTS:
        domain = {k for k, r in roots.items() if r["scope"] == scope}
        matched = set(hits) & domain
        fp = len(labels[scope]["fp_groups"])
        previous = domain & prior["full_032"]
        unknown = domain & incomplete_roots.keys()
        fn = domain - matched - unknown
        assert matched.isdisjoint(unknown) and len(matched) + len(fn) + len(unknown) == len(domain)
        bucket = scope_counts[scope]
        statistics[scope] = dict(
            **dict(bucket), cases=len({case for k in domain for case in roots[k]["cases"]}),
            roots=len(domain), tp=len(matched), fp=fp, fn=len(fn), unresolved=len(unknown), without_confirmed_detection=len(domain-matched),
            recall_pct=ratio(len(matched),len(domain)), adjudicated_precision_pct=ratio(len(matched),len(matched)+fp),
            outside_known=len(labels[scope]["other"]), pending_claims=len(labels[scope]["pending"]),
            unjudged_alerts=len(unjudged[scope]), missing_scopes=waiting[scope],
            statuses=dict(sorted(stage_counts[scope].items())), matched=ids(matched), missed=ids(fn), unresolved_ids=ids(unknown),
            versus_full_032=dict(previous=len(previous), gained=ids(matched-previous), lost=ids(previous-matched)))
    gap = prior["retained_target_gap"]
    previous_target = read(EX / "302-downstream-context-retest/results.json")["gap"]
    restored = gap - set(previous_target["remaining"])
    assert len(gap) == previous_target["retained"] and len(restored) == previous_target["after"]
    current_paper = {k for k in hits if roots[k]["scope"] == "paper"}
    comparison = dict(development_tp=len(prior["development"]),
                      gained_from_development=ids(current_paper-prior["development"]),
                      lost_from_development=ids(prior["development"]-current_paper),
                      original_target_gap=ids(gap), target_gap_hit_now=ids(gap & current_paper),
                      previously_recovered_lost=ids(restored-current_paper),
                      newly_recovered_in_gap=ids((gap & current_paper)-restored))
    return dict(scanner=plan["scanner"],registry_version=plan["registry_version"],statistics=statistics,
                comparisons=comparison, requests=request_counts(wires), static_detector_statuses=dict(sorted(det_states.items())),
                detectors=detector_scores(roots,hits,labels,detector_reports),
                hits={k: sorted(hits[k]) for k in ids(hits)}, unresolved_roots=incomplete_roots,
                claim_groups=labels, unjudged=unjudged,
                evaluation_inputs_sha256=digest(canonical(seals)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--record", action="store_true", help="首次冻结全库实际运行结果")
    mode.add_argument("--progress", action="store_true", help="只读查看当前进度，允许仅有离线盘点的项目")
    args = parser.parse_args()
    result = score(args.progress)
    target = HERE / "scores.json"
    if args.record:
        if target.exists():
            assert read(target) == result
        else:
            save(target, result)
    elif not args.progress:
        assert result == read(target)
    for name, s in result["statistics"].items():
        print(name, {k: s[k] for k in ("projects", "tp","fp","fn","unresolved","pending_claims","unjudged_alerts")})
    print(result["requests"])
