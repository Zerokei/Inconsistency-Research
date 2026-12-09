"""Join post-builder decisions with the frozen manual judgments, locally only."""
from collections import Counter
from pathlib import Path
import sys
from stage import HERE, api

def evaluate(rows):
    cohort=api.read(HERE/"cohort.json")
    if [(r["task_id"],r["request_sha256"]) for r in rows] != [(r["task_id"],r["request_sha256"]) for r in cohort]:
        raise ValueError("Missing, reordered or stale decisions")
    manual=HERE.parent/"127-receiver-manual-audit"
    refs={r["id"]:r for i in range(1,5) for r in api.read(manual/f"batch-{i}.json")}
    gt={r["task_id"] for r in api.read(HERE.parent/"120-source-authorization-address-relation"/"development-evaluation.json")["findings"]}
    groups,choices,sources,status={},Counter(),Counter(),Counter()
    usage=Counter()
    for row in rows:
        key=row["task_id"]
        group="development_gt" if key in gt else refs[key]["decision"]
        bucket=groups.setdefault(group,{"total":0,"complete":0,"valid_answers":0,"raw_defer":0,"eligible_defer":0})
        bucket["total"]+=1
        bucket["complete"]+=row["packet_complete"]
        status[row["status"]]+=1
        if row["status"]=="answered":
            bucket["valid_answers"]+=1
            choices[row["choice"]]+=1
            sources[row["source"]]+=1
            bucket["raw_defer"]+=row["choice"] in {"compliant","out_of_scope"}
            bucket["eligible_defer"]+=row["route"]=="defer"
            for k in ("input_tokens","output_tokens","cost"):
                usage[k]+=row["usage"][k]
        elif row["route"]!="taint":
            raise ValueError("Unanswered packet removed")
    assert {k:v["total"] for k,v in groups.items()}=={"exclude":40,"conditional":27,"retain":9,"development_gt":11}
    eligible=sum(b["eligible_defer"] for b in groups.values())
    return {"registry_version":235,"primary_before":len(rows),"shadow_taint":len(rows),"applied_taint":len(rows)-eligible,
            "packet_complete":sum(b["complete"] for b in groups.values()),"status":dict(status),
            "valid_answer_sources":dict(sources),"choices":dict(choices),"usage_including_frozen":dict(usage),"by_review":groups}

if __name__=="__main__":
    source=Path(sys.argv[1]) if len(sys.argv)>1 else HERE/"decisions.json"
    sys.stdout.buffer.write(api.encoded(evaluate(api.read(source))))
