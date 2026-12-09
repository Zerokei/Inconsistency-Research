"""Rebuild B2 candidates, and verify frozen Taint request and response identity."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from routing import compilers, digest, first_difference, import_receipt, load, parsed_response, read, request_bytes, review, static, taint_request, validate

SAMPLES = {
    "B2": {"f98debc7e3f97548d4ba":"confirmed", "3ec34792c20062d146b1":"excluded",
           "275cafbca03bf8b493d2":"confirmed"},
}

def source_job(repo, family, unit, compiler, path, project, sections):
    raw = (repo/path).read_bytes()
    assert digest(raw)==unit, path
    name = path.split("/buggy/",1)[-1]
    return (family,unit,compiler,{name:raw},
            {"production":[name],"dependency_only_sections":{name:[{**s,"sha256":unit} for s in sections]}},
            "--scope-id",project)


def bundle_jobs(repo, roles, role_scope, modules, units):
    sources = {u["sha"]:u for u in role_scope}
    planned = set()
    for row in roles.values():
        root = sources[row["source"]]
        refs = {h for h,_ in [*row["refs"],*row.get("aliases",[])]} - {root["sha"]}
        for case in root["cases"]:
            if case in planned or not any(case in sources[h]["cases"] for h in refs):
                continue
            planned.add(case)
            files = {}
            sections = {}
            for u in role_scope:
                if case not in u["cases"]:
                    continue
                file = next((p for p in u["paths"] if p.split("/")[2]==case),u["paths"][0])
                name = file.split("/buggy/",1)[-1]
                data = (repo/file).read_bytes()
                assert digest(data)==u["sha"], file
                files[name] = data
                sections[name] = [{**s,"sha256":u["sha"]} for s in u["dependency_only"]]
            version = units.get(root["sha"],{}).get("version") or "0.8.25"
            yield ("B2",case,modules.get(version),files,{"production":list(files),"dependency_only_sections":sections},
                   "--scope-id",root["project"])


def revision_jobs(repo, roles, role_scope, modules, units):
    sources = {u["sha"]:u for u in role_scope}
    for key,row in roles.items():
        main = sources[row["source"]]
        revisions = [sources[h] for h,_ in row.get("aliases",[]) if not set(main["cases"]) & set(sources[h]["cases"])]
        if not revisions:
            continue
        files = {}
        sections = {}
        for u in [main,*revisions]:
            name = u["paths"][0].split("/buggy/",1)[-1]
            if name in files:
                break
            raw = (repo/u["paths"][0]).read_bytes()
            assert digest(raw)==u["sha"], u["paths"][0]
            files[name] = raw
            sections[name] = [{**s,"sha256":u["sha"]} for s in u["dependency_only"]]
        else:
            version = units.get(main["sha"],{}).get("version") or "0.8.25"
            yield ("B2",f"revision:{key}",modules.get(version),files,
                   {"production":list(files),"dependency_only_sections":sections},"--scope-id",main["project"])


def receipt(folder,key,packet,profile,cache,record_sha):
    req = taint_request("B2",packet,profile)
    raw = request_bytes("taint",req)
    file = folder / "receipts" / (key+".json")
    archive = file.read_bytes()
    assert digest(archive)==record_sha, file
    record = json.loads(archive)
    sha = digest(raw)
    assert record["request_sha256"]==sha, (key,sha)
    response = parsed_response(record)
    assert response["model"]==req["model"] and response["status"]==record["status"], key
    if response["status"]=="completed":
        outputs = [c["text"] for item in response["output"] for c in item.get("content",[]) if c["type"]=="output_text"]
        assert len(outputs)==1, key
        answer = json.loads(outputs[0])
        validate(answer,profile["text"]["format"]["schema"])
        assert answer==record.get("answer",answer), key
        label = answer["verdict"]
    else:
        assert response["status"]=="incomplete", key
        label = response["incomplete_details"]["reason"]
    import_receipt(cache,raw,record)
    return sha,label


def local(entry, family, actual, profile, cache, frozen):
    if not actual:
        return
    current = next((r for r in actual if r.get("task") and
        digest(request_bytes("taint",taint_request(family,r["task"],profile)))==entry["request_sha256"]),actual[0])
    entry["source_mode"] = current.get("source_mode","typed")
    got = current.get("task")
    if not got:
        entry["scanner_status"] = current.get("status","missing_task")
        return
    actual_raw = request_bytes("taint",taint_request(family,got,profile))
    entry["task_exact"] = digest(actual_raw)==entry["request_sha256"]
    if not entry["task_exact"]:
        entry["difference"] = first_difference(got,frozen) or "request settings"
        entry["scanner_status"] = "different_request"
        return
    status,stages,answer = review(family,current,cache,live=False,replay_frozen=True)
    entry["scanner_status"] = status
    entry["cache_hit"] = any(s.get("source")=="cache" for s in stages)
    entry["review_wire_exact"] = any(s["request_sha256"]==entry["request_sha256"] for s in stages if s["stage"]=="taint")
    if status=="review_failed":
        entry["review_error"] = answer.get("error")


def run(repo, output, workers, samples):
    exp = repo / "experiments"
    fresh = {n:next(exp.glob(f"{n}-*")) for n in (75,86,183)}
    manifest = read(fresh[86]/"manifest.json")
    input_path = fresh[86]/"inputs.json"
    assert digest(input_path.read_bytes())==manifest["tasks_sha256"]
    shas = {path:h for h,path in (l.split(maxsplit=1) for l in (fresh[86]/"SHA256SUMS").read_text().splitlines())}
    assert digest((fresh[86]/"inventory.json").read_bytes())==shas["inventory.json"]
    source_paths = {sha:manifest["source_hashes"][sha] for sha in manifest["source_hashes"]}
    roles = {k:v for k,v in read(fresh[86]/"inventory.json").items() if v["family"]=="role"}
    if samples:
        roles = {k:v for k,v in roles.items() if k in SAMPLES["B2"]}
    units = {u["sha"]:u for u in read(fresh[183]/"units.json")}
    modules = compilers(repo)
    exact = next(exp.glob("17-*/environment/solcjs-exact/0.8.1"),None)
    if exact:
        modules["0.8.1"] = exact
    jobs = []
    role_sources = {h:r["project"] for r in roles.values() for h,_ in [[r["source"],r["line"]],*r.get("aliases",[])]}
    for h,project in sorted(role_sources.items()):
        u = units.get(h,{})
        version = u.get("version") or "0.8.25"
        sections = (u.get("target_scope") or {}).get("dependency_only_sections",[])
        jobs.append(source_job(repo,"B2",h,modules.get(version),source_paths[h],project,sections))
    role_manifest = read(fresh[75]/"manifest.json")
    role_scope_file = fresh[75]/role_manifest["scope"]
    assert digest(role_scope_file.read_bytes())==role_manifest["scope_sha256"]
    role_scope = read(role_scope_file)["units"]
    extra = list(bundle_jobs(repo,roles,role_scope,modules,units))
    jobs.extend(extra)
    jobs.extend(revision_jobs(repo,roles,role_scope,modules,units))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        found = dict(pool.map(static, ((*job, "--replay-frozen") for job in jobs)))
    role_bundles = {j[1]:found[j[:2]] for j in extra}
    case_sources = {u["sha"]:u["cases"] for u in role_scope}
    packets = read(input_path)
    rows = {}
    profile = load("B2.json")
    assert profile["instructions"]==(fresh[86]/"prompt.txt").read_text()
    with TemporaryDirectory(prefix="scanner-role-") as tmp:
        cache = Path(tmp)
        for k,want in roles.items():
            old = packets[k]
            request_sha,label = receipt(fresh[86],k,old,profile,cache,
                                        record_sha=shas[f"receipts/{k}.json"])
            locations = []
            options = []
            for h,line in [[want["source"],want["line"]],*want.get("aliases",[])]:
                scans = [found[("B2",h)],*[role_bundles[c] for c in case_sources[h] if c in role_bundles]]
                if revision := found.get(("B2",f"revision:{k}")):
                    scans.append(revision)
                matches = [r for scan in scans for r in scan["items"] if r["source_sha256"]==h and r["entry"]==want["name"] and r["line"]==line]
                locations.append({"source_sha256":h,"source":source_paths[h],"line":line,"entry":want["name"],"matched":bool(matches),
                                  **({"issues":scans[0]["issues"]} if not matches else {})})
                if h==want["source"]:
                    options.extend(matches)
            details = {"locations":locations,"request_sha256":request_sha,"frozen_outcome":label}
            rows[k] = details
            local(details,"B2",options,profile,cache,old)
    summary = {"compiled_jobs":len(jobs),"families":{}}
    locations = [location for item in rows.values() for location in item["locations"]]
    data = {"tasks":len(rows),"locations":len(locations),"matched_locations":sum(loc["matched"] for loc in locations),
            "exact_tasks":sum(r.get("task_exact") is True for r in rows.values()),
            "status":dict(Counter(r.get("scanner_status","missing_entry") for r in rows.values()))}
    print("B2",data)
    summary["families"]["B2"] = {**data,"details":rows}
    if samples:
        for key,expected in SAMPLES["B2"].items():
            assert rows[key]["task_exact"] and rows[key]["review_wire_exact"] and rows[key]["cache_hit"], key
            assert rows[key]["scanner_status"]==expected, key
            assert all(loc["matched"] for loc in rows[key]["locations"]), key
    output.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repository",type=Path)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--workers",type=int,default=4)
    cli.add_argument("--samples",action="store_true")
    args=cli.parse_args()
    run(args.repository.resolve(),args.output,args.workers,args.samples)
