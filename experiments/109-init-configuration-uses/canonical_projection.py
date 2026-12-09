"""Project frozen root decisions onto the reviewed cross-case GT identities."""
import json
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def project():
    aliases = {}
    groups = read(REPO / "misc/dataset-workbench/canonical-finding-groups.v1.json")
    for group in groups["groups"]:
        primary = group["primary_case"], group["finding_id"]
        assert primary[0] in group["source_cases"]
        facts = []
        for case in group["source_cases"]:
            base = REPO / "datasets/test_cases" / case
            ref = read(base / "description/assets/evaluation-reference.json")
            finding, = [f for f in ref["findings"] if f["id"] == primary[1]]
            facts.append({k:v for k,v in finding.items() if k != "review"})
            assert sha256((base/group["file"]).read_bytes()).hexdigest() == group["sha256"]
            location, = [r for r in finding["locations"] if r["role"] == "root_cause"]
            assert (location["path"],location["contract"],location["function"]) == (
                group["file"],group["contract"],group["entrypoint"])
            assert [location["start_line"],location["end_line"]] == group["root_lines"]
            assert (case, primary[1]) not in aliases
            aliases[case, primary[1]] = primary
        assert all(f == facts[0] for f in facts)

    raw = {(m["case_id"],m["finding_id"]) for m in read(
        REPO / "misc/planning/initialization-core-scope.json")["members"]}
    def canon(pairs):
        return {aliases.get(k,k) for k in pairs}

    gt = canon(raw)
    out = {}
    for number, directory in [(107,HERE.parent/"107-init-evidence-full-retest"),(109,HERE)]:
        hits, fps = set(), set()
        for r in read(directory/"matrix.json"):
            if r.get("first_auth_131"):
                hits.add(("unlock-m8","M-08"))
            else:
                hits.update(map(tuple,r["findings"]))
                fps.update(map(tuple,r["unmatched"]))
        old = read(directory/"scores.json")
        baseline = old["107"]["first_auth"] if number == 107 else old
        assert hits <= raw and (len(hits),len(fps)) == (baseline["tp"],baseline["fp"])
        tp, fp = len(canon(hits)), len(fps)
        missing = gt - canon(hits)
        out[number] = dict(total=len(gt),tp=tp,fp=fp,fn=len(missing),
                           precision=tp/(tp+fp),recall=tp/len(gt),missing=sorted(missing))
    return out


if __name__ == "__main__":
    print(json.dumps(project(), ensure_ascii=False, indent=2))
