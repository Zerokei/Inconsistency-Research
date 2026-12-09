"""Attach single-function property observations to existing static call witnesses."""
import argparse
from collections import Counter
import fcntl
import json
import os
from pathlib import Path
import sys

from dotenv import dotenv_values
import httpx

import run as bench
from feedback import apply_feedback
from proposals import propose
from score import score

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP71 = HERE.parent / "71-forwarding-census"
sys.path.insert(0, str(EXP71))
from flows import _body_tokens, _call_sites, _local_calls, parse


def load(path):
    return json.loads(path.read_bytes())


def gate():
    manifest, _ = bench.build_manifest()
    if manifest != load(HERE / "manifest.json"):
        raise ValueError("The capability benchmark differs from its freeze")
    return {family for family, data in score(HERE)["families"].items() if data["eligible_for_shadow_recording"]}


def prepare(staging_path, scope_path, output):
    staging = load(staging_path)
    selection = load(scope_path)
    enabled = gate()
    tasks = {}
    observed = set()
    seen_frames = set()
    registry = load(ROOT / "datasets/manifest.json")
    registered = {s["path"]: s["sha256"] for c in registry["cases"] for s in c["source_files"]}
    scopes = [(s, family) for s in selection["scopes"] for family in sorted(enabled)]
    for scope, family in scopes:
        if registered.get(scope["path"]) != scope["sha256"] or not scope["path"].startswith("datasets/test_cases/"):
            raise ValueError("Expected a registered source within the test cohort")
        raw = (ROOT / scope["path"]).read_bytes()
        if bench.sha(raw) != scope["sha256"]:
            raise ValueError("Source hash mismatch")
        source = raw.decode()
        functions = {(c["name"], fn["signature"]): fn for c in parse(source)["contracts"]
                     for fn in c["functions"] if fn.get("has_body")}
        frames = {}
        for candidate in staging["all_candidates"]:
            for variant in candidate["variants"]:
                if variant["source_sha256"] != scope["sha256"] or scope["path"] not in variant["paths"]:
                    continue
                for witness in variant["forwarding_paths"]:
                    for frame in witness["call_path"]:
                        if scope["start_line"] <= frame["line"] <= scope["end_line"]:
                            key = (frame["declaration"], frame["function"], frame["line"])
                            frames.setdefault(key, set()).add(candidate["candidate_key"])
                            observed.add(candidate["candidate_key"])
        # Inspect local observations before the old selector/type gates as well.
        # These sites can request a local fact without creating a risk candidate.
        for name, fn in functions.items():
            if fn["end_line"] < scope["start_line"] or fn["start_line"] > scope["end_line"]:
                continue
            body = _body_tokens(source, fn)
            if family == "prefix":
                lines = [edge["line"] for edge in _call_sites(body) if edge["kind"] == "call"]
            else:
                local_names = {f["name"] for n, f in functions.items() if n[0] == name[0]}
                lines = [edge["line"] for edge in _local_calls(body, {}, {}, {})
                         if edge["qualifier"] is None and edge["name"] in local_names]
            for line in lines:
                if scope["start_line"] <= line <= scope["end_line"]:
                    frames.setdefault((*name, line), set())
        for frame, keys in frames.items():
            contract, signature, location = frame
            identity = (scope["sha256"], *frame, family)
            if identity in seen_frames:
                continue
            seen_frames.add(identity)
            fn = functions[contract, signature]
            for prop in propose(source, fn["start_line"], fn["end_line"], location, family):
                start = prop["start_line"]
                end = start - 1 + len(prop["source"])
                if (not fn["start_line"] <= start <= end <= fn["end_line"]
                        or source.splitlines()[start-1:end] != prop["source"]):
                    raise ValueError("Expected an exact contiguous single-function slice")
                key = bench.sha(bench.serialize([*identity, prop["property"], prop["branch"]]))
                if key in tasks:
                    raise ValueError("Duplicate local property identity")
                tasks[key] = {**prop, "fact_id": key, "scope_sha": scope["sha256"],
                              "declaration": contract, "function": signature, "observed_line": location,
                              "static_candidate_keys": sorted(keys)}
    selected = []
    counts = Counter()
    skip_unique = 0
    for task in sorted(tasks.values(), key=lambda t: (not t["static_candidate_keys"], t["scope_sha"], t["observed_line"], t["property"], t["branch"])):
        if len(set(task["choices"]) - {"证据不足"}) < 2:
            skip_unique += 1
            continue
        if counts[task["family"]] < selection["max_per_family"]:
            selected.append(task)
            counts[task["family"]] += 1
    requests = [{"id": t["fact_id"], "order": order, "sha256": bench.sha(bench.serialize(bench.make_request(t, order)))}
                for t in selected for order in ("forward", "reverse")]
    projection = {"capability_gate": sorted(enabled), "scope_sha256": bench.sha(scope_path.read_bytes()),
                  "staging_sha256": bench.sha(staging_path.read_bytes()), "frames": len(seen_frames),
                  "candidate_keys_in_scope": sorted(observed), "proposed_before_budget": len(tasks),
                  "skipped_without_competing_sources": skip_unique, "tasks": selected, "requests": requests}
    if output.exists() and load(output) != projection:
        raise ValueError("Existing projection differs; use a separate output")
    bench.write_json(output, projection)
    print(f"{len(observed)} candidate entries, {len(seen_frames)} frames, {len(selected)} local properties, {len(requests)} requests")


def run(pilot):
    frozen_bytes = pilot.read_bytes()
    projection = json.loads(frozen_bytes)
    tasks = {t["fact_id"]: t for t in projection["tasks"]}
    enabled = gate()
    if set(projection["capability_gate"]) != enabled:
        raise ValueError("Capability gate changed")
    dest = pilot.parent / "shadow-responses"
    dest.mkdir(exist_ok=True)
    key = os.environ.get("OPENAI_API_KEY") or dotenv_values(ROOT / ".env", interpolate=False).get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Missing OPENAI_API_KEY")
    with (dest / ".run.lock").open("a") as lock, httpx.Client(timeout=40, follow_redirects=False) as client:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for row in projection["requests"]:
            t = tasks[row["id"]]
            if t["family"] not in enabled:
                raise ValueError("An unvalidated family cannot be submitted")
            payload = bench.serialize(bench.make_request(t, row["order"]))
            if bench.sha(payload) != row["sha256"]:
                raise ValueError("Property request changed")
            path = dest / f"{row['id']}--{row['order']}.json"
            if path.exists():
                saved = load(path)
                if saved["request_sha256"] != row["sha256"] or "body" not in saved:
                    raise SystemExit("Existing attempt incomplete; no automatic replay")
                continue
            record = {"request_sha256": row["sha256"], "state": "sending"}
            bench.write_json(path, record)
            try:
                response = client.post(bench.ENDPOINT, content=payload, headers={
                    "Content-Type": "application/json", "Authorization": f"Bearer {key}",
                })
            except (httpx.ConnectError, httpx.ConnectTimeout):
                path.unlink()
                raise SystemExit("No service connection before delivery")
            except httpx.RequestError as error:
                raise SystemExit(f"Delivery uncertain: {type(error).__name__}")
            if not response.is_success:
                bench.write_json(path, {**record, "state": f"http_{response.status_code}"})
                raise SystemExit(f"Decision service returned HTTP {response.status_code}")
            bench.write_json(path, {**record, "state": "received", "body": response.json()})
    summarize(pilot)


def summarize(pilot):
    projection = load(pilot)
    enabled = gate()
    tasks = {t["fact_id"]: t for t in projection["tasks"]}
    observations = {}
    tokens = 0
    for row in projection["requests"]:
        item = tasks[row["id"]]
        path = pilot.parent / "shadow-responses" / f"{row['id']}--{row['order']}.json"
        body = None
        if path.is_file():
            record = load(path)
            if row["sha256"] != record["request_sha256"] or row["sha256"] != bench.sha(bench.serialize(bench.make_request(item, row["order"]))):
                raise ValueError("Response attached to different request")
            body = record.get("body")
        if body:
            tokens += body.get("usage", {}).get("total_tokens", 0)
        observations.setdefault(item["fact_id"], {})[row["order"]] = apply_feedback(item, body, enabled)
    from feedback import reconcile_feedback
    reconciled = {key: reconcile_feedback(results["forward"], results["reverse"]) for key, results in observations.items()}
    linked = {key: [] for key in projection["candidate_keys_in_scope"]}
    for fid, task in tasks.items():
        for candidate in task["static_candidate_keys"]:
            linked[candidate].append(fid)
    bench.write_json(pilot.parent / "shadow-feedback.json", {
        "token_total": tokens, "by_existing_candidate": linked, "observations": observations,
        "reconciled": reconciled,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run", "report"))
    parser.add_argument("--staging", type=Path)
    parser.add_argument("--scope", type=Path, default=HERE / "pilot-scope.json")
    parser.add_argument("--pilot", type=Path, default=HERE / "shadow-input.json")
    args = parser.parse_args()
    if args.command == "prepare":
        if not args.staging:
            parser.error("prepare requires the experiment-71 --staging file")
        prepare(args.staging, args.scope, args.pilot)
    elif args.command == "run":
        run(args.pilot)
    else:
        summarize(args.pilot)
