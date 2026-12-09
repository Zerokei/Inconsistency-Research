"""Frozen, archived external-identity reviews. No source discovery or tool use."""
import argparse
import json
import importlib.util
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfile
from assessment import ADDITIONAL_CONTROLS, evaluate

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "92-authorization-effect-review/scoped"
sys.path.insert(0, str(OLD))
from current import requests, read, digest, freeze, outcome, send_once, summarize

DEV = frozenset("""0102b2e5e5cd03888699 80907581bfb71de9a142 928d2dec58a399d1cdfc
64962530fdd2962f975b 31b4eda44b66bf84c4df ad30c2fd8521dc2b3cbc f9868eeff20e0a35088d
01a2067067549022d533 7160c4400f2c2465856d 43c08797cf7750eb6489""".split())


def development(version):
    if version in ("v1", "v2", "v3"):
        return DEV
    batch_two = DEV | {"2eddbfddc48bdc0aaa74", "389a1f1bb672ec74019c",
                       "df2e1fbda6e97d8d3065", "f6aba21d7a464517fc16"}
    return batch_two | ADDITIONAL_CONTROLS if int(version[1:]) >= 12 else batch_two


def archived_jobs(version):
    directory = HERE / version
    prompt = (directory / "prompt.txt").read_text()
    base = read(OLD / "manifest.json")
    jobs = {}
    renderer = directory / "render.py"
    if renderer.exists():
        spec = importlib.util.spec_from_file_location("version_renderer", renderer)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    for key, task, wire in requests():
        assert digest(wire) == base["requests"][key]["body_sha256"]
        payload = json.loads(wire)
        payload["instructions"] = module.render(prompt, task) if renderer.exists() else prompt
        jobs[key] = task, json.dumps(payload, ensure_ascii=False).encode()
    assert len(jobs) == 126 and len(DEV) == 10 and DEV <= jobs.keys()
    return jobs


def run(version, phase, mode):
    directory = HERE / version
    base = read(OLD / "manifest.json")
    scores = read(OLD / "scores.json")
    prompt = (directory / "prompt.txt").read_text()
    renderer = directory / "render.py"
    jobs = archived_jobs(version)
    manifest = {field: base[field] for field in ("model", "effort", "max_output_tokens", "source_hashes",
                                                 "registry_version", "registry_sha256")}
    manifest.update(experiment=94, version=version, protocol_sha256=digest((HERE / "PROTOCOL.md").read_bytes()),
                    selection="All frozen experiment 92 entries; development IDs listed separately",
                    budget="10 development requests; up to 116 further requests only after development gate",
                    baseline_manifest_sha256=digest((OLD / "manifest.json").read_bytes()),
                    prompt_sha256=digest(prompt.encode()), development=sorted(DEV),
                    requests={key:digest(body) for key, (_,body) in jobs.items()})
    path = directory / "manifest.json"
    dev = development(version)
    if dev != DEV:
        manifest.update(development=sorted(dev), batch2_protocol_sha256=digest((HERE/"PROTOCOL-batch2.md").read_bytes()),
                        budget="14 development requests; 112 additional only after development gate")
    if (directory/"protocol.md").exists():
        manifest["version_protocol_sha256"] = digest((directory/"protocol.md").read_bytes())
    if len(dev) == 20:
        manifest.update(batch3_protocol_sha256=digest((HERE/"PROTOCOL-batch3.md").read_bytes()),
                        budget="20 development requests; 106 additional only after development gate")
    if renderer.exists():
        manifest["renderer_sha256"] = digest(renderer.read_bytes())
    origins = {}
    if version in ("v14", "v15", "v16"):
        prior = read(HERE / "v12" / "manifest.json")["requests"]
        manifest["v12_identical"] = [k for k in sorted(jobs) if manifest["requests"][k] == prior[k]]
        origins.update(dict.fromkeys(manifest["v12_identical"], "v12"))
    if version in ("v15", "v16"):
        previous = read(HERE / "v14" / "manifest.json")
        manifest["v14_dev_identical"] = [
            k for k in previous["development"] if k not in origins
            and manifest["requests"][k] == previous["requests"][k]]
        origins.update(dict.fromkeys(manifest["v14_dev_identical"], "v14"))
    if version == "v28":
        branch_ids = set(read(directory / "preflight.json")["v27_request_ids"])
        for parent, keys in (("v26", jobs.keys() - branch_ids), ("v27", branch_ids)):
            parent_manifest = read(HERE / parent / "manifest.json")
            assert all(manifest["requests"][k] == parent_manifest["requests"][k] for k in keys)
            # v27 stopped after development. Its other requests have never been run.
            available = keys if parent == "v26" else keys & set(parent_manifest["development"])
            origins.update(dict.fromkeys(available, parent))
        manifest["receipt_origins"] = origins
        manifest["preflight_sha256"] = digest((directory / "preflight.json").read_bytes())
    if mode == "prepare":
        freeze(path, manifest)
        return
    assert read(path) == manifest
    if phase == "full" and mode == "run":
        assert evaluate(directory, "dev")["passed"]
    selected = sorted(dev if phase == "dev" else jobs.keys())

    def one(key):
        task, body = jobs[key]
        receipt = directory / "receipts" / (key + ".json")
        if mode == "run" and not receipt.exists():
            if key in origins:
                source = HERE / origins[key] / "receipts" / receipt.name
                saved = read(source)
                assert saved["request_sha256"] == digest(body) and saved["status"] == "completed"
                receipt.parent.mkdir(exist_ok=True)
                copyfile(source, receipt)
            else:
                send_once(receipt, body)
        if key in origins:
            assert receipt.read_bytes() == (HERE / origins[key] / "receipts" / receipt.name).read_bytes()
        record = read(receipt)
        assert record["request_sha256"] == digest(body) and record["status"] != "started"
        result = summarize(task, outcome(record).get("decisions", []))
        old = scores[key]
        return key, {**{field:old[field] for field in ("project", "entry", "gt", "control")},
                     "before":old["entry_verdict"], "service":record["status"],
                     "usage":record.get("response", {}).get("usage"), **result}

    with ThreadPoolExecutor(max_workers=10) as workers:
        result = dict(workers.map(one, selected))
    dest = directory / (phase + "-scores.json")
    if mode == "run":
        freeze(dest, result)
    else:
        assert read(dest) == result
    for key, value in result.items():
        print(key, value["entry"], value["entry_verdict"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    versions = sorted(path.parent.name for path in HERE.glob("v[0-9]*/prompt.txt")
                      if path.parent.name[1:].isdigit())
    parser.add_argument("version", choices=versions)
    parser.add_argument("phase", choices=("dev","full"))
    parser.add_argument("mode", choices=("prepare","run","verify"))
    args = parser.parse_args()
    run(args.version, args.phase, args.mode)
