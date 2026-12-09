"""Verify selected E1, E2 and E3 candidates and frozen reviews without model calls."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from frozen import HOME_DIR, compilers, read

sys.path.insert(0, str(HOME_DIR))
from scanner.review import import_receipt, load, parsed_response, validate, verdict
from scanner.source import canonical, digest


def wire(profile, task, cap):
    """Rebuild the exact archived Responses request, including its JSON order."""
    model = load(profile + ".json")
    fmt = model["text"]["format"]
    body = {key: model[key] for key in ("model", "reasoning", "tools", "store")}
    body.update(max_output_tokens=cap, instructions=model["instructions"],
                input=json.dumps(task, ensure_ascii=False),
                text={"format": {key: fmt[key] for key in ("type", "name", "strict", "schema")}})
    return json.dumps(body, ensure_ascii=False).encode()


def pretty(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def fixtures(repo):
    exp = repo / "experiments"
    baseline = exp / "234-economic-taint-regression"
    budget_replay = exp / "238-economic-taint-budget-replay"
    tasks = read(baseline / "inputs.json")
    assert digest((baseline / "inputs.json").read_bytes()) == read(baseline / "manifest.json")["tasks_sha256"]
    cohort = {r["task"]: r for r in read(baseline / "inventory.json") if r["task"]}
    replay = read(budget_replay / "manifest.json")["requests"]
    debit = exp / "220-direct-debit"
    queues = {tuple(s[k] for k in ("sha256", "host", "signature")): q for s, q in
              zip(read(debit / "manifest.json")["samples"], read(debit / "candidates.json"), strict=True)}
    # Cases include a normal third-party approval, an explicit 20,000-token budget replay,
    # inline ERC-20 encoding, signed payment, and ERC-721/1155 issuance callbacks.
    for task, expected in [("8124ade095251fd95edb", "confirmed"),
                           ("eaff223694b7ed0206b5", "refuted"),
                           ("a3ccb37c9e7f40bf2cd8", "refuted"),
                           ("156d89a02f0921b67919", "unresolved")]:
        row = cohort[task]
        sha = row["sha256"]
        packet = tasks[task]
        rec = baseline / "receipts" / (task + ".json")
        cap = 4_000
        if task in replay:
            rec = budget_replay / "receipts" / (replay[task]["request_sha256"] + "-taint.json")
            cap = 20_000
        queue = queues[(sha, row["host"], row["entry"])]
        yield {"key": "E1", "sha": sha, "host": row["host"], "entry": row["entry"],
               "line": packet["observations"]["entry"][1], "receipt": rec,
               "request": wire("E1", packet, cap), "expected": expected, "queue": queue}

    selections = {
        "E2": ("251-order-corpus", {
            ("AnyswapV4Router", 264): "confirmed", ("AnyswapV4Router", 389): "confirmed",
            ("AnyswapV4Router", 483): "confirmed", ("Join", 2050): "refuted", ("Join", 1963): "confirmed"}),
        "E3": ("248-economic-credit-corpus", {
            ("TSURUWrapper", 1821): "refuted", ("TSURUWrapper", 1833): "confirmed",
            ("TSURUWrapper", 1860): "refuted"}),
    }
    for key, (directory, selection) in selections.items():
        folder = exp / directory
        rows = read(folder / "comparison.json")["entries"]
        for row in rows:
            label = row["host"], row["line"]
            if label not in selection:
                continue
            expected = selection.pop(label)
            detail = row["new"]
            h = detail["request"]
            request = folder / "requests" / (h + ".json.gz")
            receipt = folder / "receipts" / (h + "-taint.json")
            if request.is_file():
                raw = gzip.decompress(request.read_bytes())
                assert digest(raw) == h
            elif row.get("identical_receipt"):
                receipt = repo / row["identical_receipt"]
                raw = (receipt.parents[1] / "request.json").read_bytes()
                assert digest(raw) == h
            else:
                receipt = repo / row["historical_budget_receipt"]
                packet = tasks[receipt.stem]
                raw = wire(key, packet, 4_000)
                assert digest(raw) == detail["historical_budget_request"]
                assert digest(wire(key, packet, 20_000)) == h
            yield {"key": key, "sha": row.get("declaring_source") or row["source"], "host": row["host"],
                   "entry": row["entry"], "line": row["line"], "receipt": receipt,
                   "request": raw, "expected": expected, "effects_sha256": detail["effects_sha256"]}
        assert not selection, (key, selection)


def check(repo, unit, module, fixtures):
    sha = unit["sha"]
    source = repo / unit["path"]
    assert digest(source.read_bytes()) == sha, source
    key = fixtures[0]["key"]
    with TemporaryDirectory(prefix="scanner-economic-validation-") as tmp:
        tmp = Path(tmp)
        cache, output = tmp / "cache", tmp / "run"
        sections = (unit.get("target_scope") or {}).get("dependency_only_sections", [])
        config = tmp / "config.json"
        hosts = sorted({f["host"] for f in fixtures}) if key == "E1" else unit["production"]
        config.write_bytes(pretty({"contracts": {source.name: hosts},
                                  "dependency_only_sections": {source.name: [dict(s, sha256=sha) for s in sections]}}))
        for f in fixtures:
            record = read(f["receipt"])
            assert digest(f["request"]) == record["request_sha256"], f["receipt"]
            f["body"] = json.loads(f["request"])
            response = parsed_response(record)
            assert response["status"] == "completed"
            for field in ("model", "max_output_tokens", "store", "tools", "instructions"):
                assert response[field] == f["body"][field], (f["receipt"], field)
            assert response["reasoning"]["effort"] == f["body"]["reasoning"]["effort"]
            result, = [c["text"] for out in response["output"] for c in out.get("content", []) if c["type"] == "output_text"]
            f["answer"] = json.loads(result)
            validate(f["answer"], f["body"]["text"]["format"]["schema"])
            assert f["answer"]["verdict"] == f["expected"], f["receipt"]
            assert 2 <= len(set(f["answer"]["source_lines"])) <= 5, f["receipt"]
            if f["body"]["max_output_tokens"] == 20_000:
                import_receipt(cache, f["request"], record)
        command = [sys.executable, "-m", "scanner", "scan", str(source), "--config", str(config),
                   "--detectors", key, "--output", str(output), "--cache", str(cache), "--solc-js", str(module)]
        run = subprocess.run(command, cwd=HOME_DIR, capture_output=True, text=True)
        assert (output / "report.json").is_file(), run.stderr
        report = read(output / "report.json")
        assert not report["diagnostics"], report["diagnostics"]
        rows = report["detectors"][key]["items"]
        by_entry = {(r["contract"], r["entry"], r["line"]): r for r in rows}
        summary = []
        for f in fixtures:
            name = f["host"], f["entry"], f["line"]
            item = by_entry[name]
            packet = item["task"]
            assert json.dumps(packet, ensure_ascii=False) == f["body"]["input"], name
            cap = f["body"]["max_output_tokens"]
            assert wire(key, packet, cap) == f["request"], name
            obs = packet["observations"]
            candidates = obs["candidates"]
            if key == "E1":
                assert [{k: v for k, v in c.items() if k != "static_hint"} for c in candidates] == f["queue"]["candidates"], name
            else:
                effects = obs["typed_effects"] if key == "E3" else candidates
                assert digest(pretty(effects)) == f["effects_sha256"], name
            expected = verdict(key, packet, f["answer"])
            if cap == 20_000:
                assert item["status"] == expected and item["answer"] == f["answer"], name
                stage, = item["stages"]
                assert stage["source"] == "cache" and stage["request_sha256"] == digest(f["request"]), name
                assert stage["cache_key"] == digest(canonical(f["body"])), name
            else:
                assert item["status"] == "missing_receipt" and not item["answer"], name
                stage, = item["stages"]
                assert stage["request_sha256"] == digest(wire(key, packet, 20_000)), name
            summary.append(dict(detector=key, source=unit["path"], source_sha256=sha, host=f["host"],
                                entry=f["entry"], line=f["line"], effects=len(candidates),
                                frozen_request_sha256=digest(f["request"]), frozen_budget=cap,
                                frozen_verdict=f["expected"], scanner_status=item["status"]))
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("research_repository", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.research_repository.resolve()
    census = {u["sha"]: u for u in read(repo / "experiments/215-entitlement-credit/census.json")}
    modules = compilers(repo)
    modules["0.8.1"] = repo / "experiments/17-generic-expansion-validation/environment/solcjs-exact/0.8.1"
    groups = defaultdict(list)
    for f in fixtures(repo):
        groups[f["key"], f["sha"]].append(f)
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = [pool.submit(check, repo, census[sha], modules[census[sha]["version"]], items)
                for (_, sha), items in groups.items()]
        rows = [row for result in runs for row in result.result()]
    args.output.write_bytes(pretty(dict(registry_version=247, model_calls=0, cases=rows)))
    print(f"Verified {len(rows)} frozen economic entries with zero model calls.")


if __name__ == "__main__":
    main()
