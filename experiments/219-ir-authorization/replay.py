"""Replay frozen IR and compile six legal controls; compare by default, write with --output."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

from detect import detect

HERE = Path(__file__).resolve().parent
UPSTREAM = HERE.parent / "218-function-semantics"


def pinned(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Input digest mismatch: {path}")
    return data


def compile_control(row, bounds):
    request = {"source": pinned(HERE / row["path"], row["sha256"]).decode(), "compiler_version": row["compiler"],
               "target": {"contract": row["host"], "function": row["signature"].split("(")[0],
                          "signature": row["signature"]}, "bounds": bounds}
    run = subprocess.run(["node", UPSTREAM / "cli.cjs"], input=json.dumps(request), text=True,
                         capture_output=True, check=True)
    packet = json.loads(run.stdout)
    if packet["ir"]["entry"]["evidence"]["source_sha256"] != row["sha256"]:
        raise ValueError("Control compiler source identity differs")
    return packet["ir"]


def replay():
    m = json.loads((HERE / "manifest.json").read_bytes())
    old = json.loads(pinned(UPSTREAM / "manifest.json", m["upstream_manifest_sha256"]))
    registry = gzip.decompress((HERE / m["registry"]).read_bytes())
    if hashlib.sha256(registry).hexdigest() != m["registry_sha256"] or json.loads(registry)["registry_version"] != m["registry_version"]:
        raise ValueError("Frozen registry identity differs")
    for name, digest in m["artifacts_sha256"].items():
        pinned(HERE / name, digest)
    result = {"registry_version": m["registry_version"], "development": [], "controls": []}
    for sample in m["samples"]:
        ir = json.loads(pinned(HERE / sample["packet"], sample["ir_sha256"]))["ir"]
        report = detect(ir)
        if report["source_sha256"] != sample["source_sha256"]:
            raise ValueError("Entry source identity differs")
        result["development"].append({"id": sample["id"], **report})
    for row in m["controls"]:
        result["controls"].append(detect(compile_control(row, old["bounds"])))
    return result


def verified_counts(result):
    """Adjudications are joined only after the detector has finished every entry."""
    oracle = json.loads((HERE / "adjudications.json").read_bytes())
    targets = {row["id"]: row for row in oracle["targets"]}
    if set(targets) != {r["id"] for r in result["development"]}:
        raise ValueError("Evaluation and development entry sets differ")
    tp = fn = 0
    for report in result["development"]:
        target = targets[report["id"]]
        alerts = {o["reason"] for o in report["obligations"] if o["status"] == "alert"}
        if (alerts != set(target["alarm_reasons"]) or any(o["family"] != target["family"]
                for o in report["obligations"] if o["status"] == "alert")):
            raise ValueError(f"Changed alert evidence requires adjudication for {report['id']}")
        if not (HERE / target["reference"]).is_file():
            raise ValueError("Missing historical reference")
        tp += bool(alerts)
        fn += not alerts
    control_alerts = sum("alert" in r["families"].values() for r in result["controls"])
    return dict(TP=tp, FN=fn, legal_control_alerts=control_alerts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write a new results file")
    args = parser.parse_args()
    result = replay()
    data = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    expected = json.loads((HERE / "manifest.json").read_bytes())["results_sha256"]
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit("Output differs from the pinned results digest")
    if args.output:
        with args.output.open("xb") as stream:
            stream.write(data)
    elif data != (HERE / "results.json").read_bytes():
        raise SystemExit("Frozen replay differs")
    print("Replayed 5 pinned development entries and 6 legal controls.", verified_counts(result))
