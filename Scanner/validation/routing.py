"""Compare fresh Scanner A1/B3 evidence and routes to frozen receipts offline."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory

from frozen import HOME_DIR, compilers, read

sys.path.insert(0, str(HOME_DIR))
from scanner.review import DEC_MODEL, import_receipt, load, parsed_response, review, route, validate, verdict
from scanner.routing_review import request_bytes, taint_request
from scanner.source import digest


SAMPLES = {
    "A1": {"536bf3a40ad6c102c763":"confirmed", "bf0fb836552166bb39e2":"filtered_decider"},
    "B3": {
        "a8c22476225a71bc8773e0ebb66650ce389c54939c61cb35756636a27ad7f02a":"confirmed",
        "2086ed7ee8244dcbbe9115124cd5a13d6397732bdd2514d00ab2d5289b4a179f":"excluded",
        "b7973650152eb82a909d4b46a0753235aee89b5abd64d50eba1608742b7dfabf":"confirmed",
        "d7d35610e3b2b30f3f05042d7d7f9d7a6f04393138fc411501df8913be18b256":"confirmed",
        "026c91f770c385c94954877c547afb4571c3070e665d97094fd944e782a40aa8":"filtered_decider",
        "d20b1fe6e25df4155b922fa3b418a6189856f733217268c677ea91c876f58662":"filtered_owner",
    },
}


def pinned(folder, metadata, field="sha256"):
    for path, sha in metadata[field].items():
        if digest((folder / path).read_bytes()) != sha:
            raise ValueError(f"Frozen artifact digest differs: {folder / path}")


def jobs(repo, selection, all_cases, b_files, repaired, units, modules):
    wanted = defaultdict(set)
    for row in selection["A1"].values():
        for occ in row["occurrences"]:
            wanted[occ["case_id"]].add(occ["path"])
    for case in all_cases:
        if case["case_id"] not in wanted:
            continue
        files = {}
        sections = {}
        for f in case["source_files"]:
            name = f["path"].split("/buggy/", 1)[-1]
            files[name] = (repo / f["path"]).read_bytes()
            if digest(files[name]) != f["sha256"]:
                raise ValueError(f"Registered source digest differs: {f['path']}")
            sections[name] = scoped_sections(f.get("target_scope"), f["sha256"])
        versions = {units.get(f["sha256"],{}).get("version") or "0.8.25" for f in case["source_files"]
                    if f["path"] in wanted[case["case_id"]]}
        for version in sorted(versions):
            yield ("A1",case["case_id"],modules.get(version),files,
                   {"production":list(files),"dependency_only_sections":sections})
    for h in sorted(b_files):
        u = units[h]
        if h in repaired:
            target, version = repaired[h]
            case = repo / "datasets/test_cases" / target["case_id"]
            archive = case / target["archive"]
            if digest(archive.read_bytes()) != target["archive_sha256"]:
                raise ValueError(f"Standard JSON digest differs: {archive}")
            body = read(archive)
            body = body.get("stdJsonInput", body)
            files = {name:f["content"].encode() for name,f in body["sources"].items()}
            primary = target["source_unit"]
            assert digest(files[primary]) == h == digest((case / target["source"]).read_bytes())
            settings = body["settings"]
            config = {"production":[primary], "dependencies":list(set(files)-{primary}),
                      "contracts":{primary:[target["contract"]]}, "remappings":settings.get("remappings",[]),
                      "compiler_settings":{k:settings[k] for k in ("optimizer","viaIR","evmVersion","libraries") if k in settings}}
            yield ("B3",h,modules.get(version),files,config)
            continue
        source = repo / u["path"]
        raw = source.read_bytes()
        if digest(raw) != h:
            raise ValueError(f"Registered source digest differs: {source}")
        conf = {"production":[source.name], "contracts":{source.name:u["production"]},
                "dependency_only_sections":{source.name:scoped_sections(u.get("target_scope"),h)}}
        yield ("B3",h,modules.get(u["version"]),{source.name:raw},conf)


def scoped_sections(target, sha):
    return [{**s,"sha256":sha} for s in (target or {}).get("dependency_only_sections", [])]


def static(job):
    key, unit, compiler, files, config, *flags = job
    if compiler is None:
        return (key,unit), {"items":[], "issues":["missing pinned compiler"]}
    with TemporaryDirectory(prefix="scanner-routing-") as tmp:
        base = Path(tmp)
        project = base / "src"
        for name, source in files.items():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"External source path in frozen input: {name}")
            file = project / path
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_bytes(source)
        cfg = base / "config.json"
        cfg.write_text(json.dumps(config))
        output = base / "scan"
        mode = [] if "--replay-frozen" in flags else ["--static-only"]
        args = [sys.executable,"-m","scanner","scan",str(project),"--config",str(cfg),*mode,
                "--detectors",key,"--solc-js",str(compiler),"--output",str(output),*flags]
        p = subprocess.run(args, cwd=HOME_DIR, capture_output=True, text=True)
        if not (output/"report.json").is_file():
            return (key,unit), {"items":[], "issues":[p.stderr.strip()]}
        report = read(output/"report.json")
        step = report["detectors"][key]
        return (key,unit), {"items":step["items"], "issues":step["issues"] +
                            [e.splitlines()[0] for d in report["diagnostics"] for e in d["errors"]]}


def lookup(output, contract, name, number, path=None):
    return [r for r in output["items"] if (r["contract"],r["entry"],r["line"]) == (contract,name,number)
            and (path is None or r["path"] == path)]


def first_difference(actual, expected):
    if type(actual) is not type(expected):
        return "type"
    if isinstance(expected, dict) and isinstance(actual, dict):
        if list(actual) != list(expected):
            return "key_order_or_membership"
        for key in expected:
            if reason := first_difference(actual[key],expected[key]):
                return f"{key}.{reason}"
    if isinstance(expected, list) and isinstance(actual, list):
        if len(actual) != len(expected):
            return "length"
        for i, (a, b) in enumerate(zip(actual,expected)):
            if reason := first_difference(a,b):
                return f"{i}.{reason}"
    return None if actual==expected else "value"


def project_fields(item, project):
    evidence = []
    for row in item["evidence"]:
        facts = {k:row[k] for k in ("field","declaration","writer","origin","keys","status","uses")}
        facts["write"] = row["writeLine"]
        facts.update({k:row[k] for k in ("writeForm","writtenField","storageSlot","decodeComponent","decodeLine") if k in row})
        if project:
            facts.pop("writtenField",None)
        evidence.append(facts)
    return evidence


def decid(key, item):
    return dict(model=DEC_MODEL,state=item["decision"],questions=load(f"decider-{'209' if key=='A1' else '206'}.json"))


def verify_decisions(folder, requests, pins, cache):
    selections = {}
    for key, request in requests.items():
        path = f"receipts/{key}.json"
        archive = (folder / path).read_bytes()
        assert digest(archive)==pins[path], path
        receipt = json.loads(archive)
        raw = request_bytes("decider", request)
        assert receipt["key"] == key and receipt["status"] == "answered"
        usage = receipt["response"]["usage"]
        assert all(type(usage[n]) in (int,float) and math.isfinite(usage[n]) and usage[n]>=0
                   for n in ("input_tokens","output_tokens","cost")), key
        import_receipt(cache, raw, receipt)
        selections[key] = route(receipt["response"])
    return selections


def verify_taint(family, exp, folder, packets, outcomes, profiles, cache):
    for key, expected in outcomes.items():
        body = taint_request(family,packets[key],profiles[key])
        raw = request_bytes("taint",body)
        path = exp / expected["receipt"] if family=="A1" else folder / "taint/journals" / f"{key}.json"
        assert digest(raw) == expected["request_sha256"], (key,digest(raw),expected["request_sha256"])
        assert digest(path.read_bytes()) == expected["receipt_sha256"], path
        record = read(path)
        response = parsed_response(record)
        assert response["model"]==body["model"] and response["status"]==expected["status"]=="completed", key
        output = [part["text"] for item in response["output"] for part in item.get("content",[]) if part["type"]=="output_text"]
        assert len(output)==1, key
        answer = json.loads(output[0])
        validate(answer,body["text"]["format"]["schema"])
        assert answer==expected["answer"] and answer["verdict"]==expected["verdict"], key
        verdict(family,packets[key],answer)
        import_receipt(cache,raw,record)


def assess(family, entries, found, decisions, choices, packets, taint_outcomes, proofs, owners, folds, cache, repairs):
    details = {}
    for key, original in entries.items():
        if family == "A1":
            options = []
            locations = []
            for occ in original["occurrences"]:
                path = occ["path"].split("/buggy/",1)[-1]
                output = found[(family,occ["case_id"])]
                rows = lookup(output,original["contract"],original["name"],occ["line"],path)
                ok = len(rows)==1 and rows[0]["evidence"]["parents"]==occ["parents"]
                locations.append({"case_id":occ["case_id"],"source":occ["path"],"line":occ["line"],
                                  "parent_lines":[p["line"] for p in occ["parents"]],"static_exact":ok,
                                  **({"issues":output["issues"]} if not rows else {})})
                options.extend(rows)
        else:
            output = found[(family,original["source"])]
            options = lookup(output,original["instance"],original["entry"],original["entryLine"])
            field_exact = len(options)==1 and project_fields(options[0],original["source"] in repairs)==original["evidence"]
            locations = [{"source_sha256":original["source"],"line":original["entryLine"],"static_exact":field_exact,
                          **({"issues":output["issues"]} if not options else {})}]
        d = {"contract":original.get("contract",original.get("instance")),
             "entry":original.get("name",original.get("entry")),"locations":locations,
             "frozen_route":choices.get(key,"filtered_owner" if key in owners else "folded_initialization" if key in folds else "direct_proved")}
        details[key] = d
        if key in taint_outcomes:
            d["frozen_verdict"] = taint_outcomes[key]["verdict"]
        if not options:
            d["comparison"] = "missing_static"
            continue
        item = options[0]
        if key in decisions:
            expected = request_bytes("decider",decisions[key])
            for option in options:
                if "decision" in option and request_bytes("decider",decid(family,option))==expected:
                    item = option
                    break
            if item.get("decision") and item.get("route") != "taint":
                actual = decid(family,item)
                d["decider_exact"] = request_bytes("decider",actual)==expected
                d["decider_sha256"] = digest(expected)
                if not d["decider_exact"]:
                    d["decider_difference"] = first_difference(actual,decisions[key])
        if key in taint_outcomes and "task" in item:
            body = taint_request(family,item["task"],load(f"{family}.json"))
            d["taint_exact"] = digest(request_bytes("taint",body))==taint_outcomes[key]["request_sha256"]
            d["taint_sha256"] = taint_outcomes[key]["request_sha256"]
            if not d["taint_exact"]:
                if item["task"]!=packets[key]:
                    d["taint_difference"] = first_difference(item["task"],packets[key])
                else:
                    d["taint_difference"] = "wire profile or field order differs"
        if key in proofs and "proofs" in item:
            d["proof_exact"] = item["proofs"]==proofs[key]
        if key in owners and item.get("owner_proof"):
            path, line = owners[key]
            d["owner_exact"] = path.endswith(item["owner_proof"]["path"]) and line==item["owner_proof"]["line"]
        status, trace, answer = review(family,item,cache,live=False,replay_frozen=True)
        d["scanner_status"] = status
        d["scanner_stages"] = [{k:v for k,v in stage.items() if k in {"stage","source","status","choice"}} for stage in trace]
        if status=="review_failed":
            d["review_error"] = answer.get("error")
    return details


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repository",type=Path)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--workers",type=int,default=4)
    ap.add_argument("--samples",action="store_true")
    args = ap.parse_args()
    repo = args.repository.resolve()
    exp = repo / "experiments"
    a, gate, terminal, b, repair, units_folder = [next(exp.glob(pattern)) for pattern in
        ("208-*","209-*","211-*","206-*","192-*","183-*")]
    ma, mb, m211, m192 = [read(p/"manifest.json") for p in (gate,b,terminal,repair)]
    pinned(gate,ma)
    pinned(b,mb)
    pinned(exp,m211,"routing_inputs")
    a_pins = {path:sha for sha,path in (line.split(maxsplit=1) for line in (gate/"evaluation.sha256").read_text().splitlines())}
    b_pins = read(b/"evaluation-lock.json")
    for path, expected in [(terminal/"inputs.json.gz",m211["inputs_sha256"]), (terminal/"prompt.txt",m211["prompt_sha256"])]:
        assert digest(path.read_bytes()) == expected, path
    scopes = read(a/"r247/manifest.json")["cases"]
    entries = {"A1":read(a/"r247/inventory.json"), "B3":{r["key"]:r for r in read(b/"inventory.json")}}
    if args.samples:
        entries = {family:{k:v for k,v in items.items() if k in SAMPLES[family]} for family,items in entries.items()}
    units = {u["sha"]:u for u in read(units_folder/"units.json")}
    modules = compilers(repo)
    exact = next(exp.glob("17-*/environment/solcjs-exact/0.8.1"),None)
    if exact:
        modules["0.8.1"] = exact
    repairs = {t["source_sha256"]:(t,m192["compiler"].split("+")[0]) for t in m192["targets"]}
    plans = list(jobs(repo,entries,scopes,{r["source"] for r in entries["B3"].values()},repairs,units,modules))
    found = defaultdict(lambda: {"items":[],"issues":[]})
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for key, result in pool.map(static,plans):
            target = found[key]
            target["items"].extend(row for row in result["items"] if row not in target["items"])
            target["issues"].extend(issue for issue in result["issues"] if issue not in target["issues"])
    reports = {}
    with TemporaryDirectory(prefix="scanner-routing-cache-") as tmp:
        cache = Path(tmp)
        for family, dpath, tpath in [("A1",gate,terminal),("B3",b,b)]:
            requests = read(dpath/"requests.json.gz")
            packets = read(tpath/"inputs.json.gz")
            if family=="A1":
                outcomes = read(tpath/"outcomes.json")
                profiles = {k:{**load("A1.json"),"instructions":(tpath/"prompt.txt").read_text(),
                               "max_output_tokens":m211["tasks"][k]["max_output_tokens"]} for k in outcomes}
                proofs,folds,owners = {},{},{}
            else:
                proofs, folds = (read(b/f"{stage}.json") for stage in ("proofs","folds"))
                outcomes = read(b/"taint/evaluated.json")
                assert {k:r["request_sha256"] for k,r in outcomes.items()}==read(b/"taint/requests.json")
                profiles = {k:{**load("B3.json"),"instructions":(next(exp.glob("197-*"))/"prompt.txt").read_text()} for k in outcomes}
                owners = {k:(path,line) for k,_,path,line in read(b/"owner-proofs.json")}
                packets = {k:{**p,**({"source_proofs":proofs[k]} if k in proofs else {}),
                              **({"initialization_context":folds[k]} if k in folds else {})} for k,p in packets.items()}
            choices = verify_decisions(dpath,requests,a_pins if family=="A1" else b_pins,cache)
            if family=="B3":
                routes = read(b/"routes.json")
                assert all(routes[k]==choice for k,choice in choices.items())
            verify_taint(family,exp,tpath,packets,outcomes,profiles,cache)
            reports[family] = assess(family,entries[family],found,requests,choices,packets,outcomes,proofs,owners,
                                     {k for k,v in read(b/"cohort.json").items() if v["group"]=="init_step"} if family=="B3" else set(),cache,repairs)
    output = {"compiled_jobs":len(plans),"families":{}}
    for family, report in reports.items():
        status = Counter(r.get("scanner_status",r.get("comparison")) for r in report.values())
        matches = {name:sum(r.get(name) is True for r in report.values()) for name in
                   ("decider_exact","taint_exact","proof_exact","owner_exact")}
        output["families"][family] = {"entries":len(report),"static_exact":sum(all(l["static_exact"] for l in r["locations"]) for r in report.values()),
                                       "matches":matches,"status":dict(status),"details":report}
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n")
    for family, stages in output["families"].items():
        print(family,{k:v for k,v in stages.items() if k!="details"})
        if args.samples:
            for key, required in SAMPLES[family].items():
                result = stages["details"][key]
                assert result.get("scanner_status") == required, key
                assert all(r["static_exact"] for r in result["locations"]), key
                assert result.get("proof_exact",True), key
                verified = {"filtered_decider":("decider_exact",),"filtered_owner":("owner_exact",)}.get(
                    required, ("taint_exact",) if result["frozen_route"]=="direct_proved" else ("decider_exact","taint_exact"))
                assert all(result.get(check) is True for check in verified), key


if __name__=="__main__":
    main()
