"""Recompute the entry matrix from exact receipts and independent reason review."""
import sys
from run import HERE, TRUTH, digest, freeze, read, summarize

def compute():
    jobs = read(HERE/"manifest.json")["jobs"]
    answers = read(HERE/"blind-answers.json")
    review = read(HERE/"reason-review.json")
    tasks = read(HERE/"tasks.json")
    assert set(jobs)==set(answers) and set(review["incorrect_mechanism"])<=set(jobs)
    matrix, totals, usage = {}, {}, [0,0]
    for job, m in jobs.items():
        a = answers[job]
        rec = read(HERE/"receipts"/(job+".json"))
        assert rec["request_sha256"]==m["sha256"] and rec["status"]==a["service"]=="completed"
        response = rec["response"]
        import json
        out, = [p["text"] for msg in response["output"] for p in msg.get("content",[]) if p["type"]=="output_text"]
        fresh = summarize(tasks[m["case"]],json.loads(out)["decisions"])
        assert all(a[k]==v for k,v in fresh.items()) and fresh["complete"]
        for i,k in enumerate(("input_tokens","output_tokens")):
            usage[i]+=response["usage"][k]
        verdict = a["entry_verdict"]
        case = m["case"]
        target = TRUTH[case][0]
        correct = verdict==target and job not in review["incorrect_mechanism"]
        key = m["arm"]+str(m["repeat"])
        matrix.setdefault(case,{})[key]=dict(job=job,verdict=verdict,mechanism_correct=correct,
                   note=review["incorrect_mechanism"].get(job) or review["details"].get(job))
        counts=totals.setdefault(case[0]+key,dict(positives=0,confirmed=0,tp=0,fp=0,fn=0,refuted_correct=0,unresolved=0))
        counts["positives"]+=target=="confirmed"
        counts["confirmed"]+=verdict=="confirmed"
        counts["tp"]+=verdict=="confirmed" and correct
        counts["fp"]+=verdict=="confirmed" and not correct
        counts["fn"]+=target=="confirmed" and not correct
        counts["refuted_correct"]+=verdict=="refuted" and correct
        counts["unresolved"]+=verdict=="unresolved"
    return dict(matrix=matrix,totals=totals,input_tokens=usage[0],output_tokens=usage[1])
if __name__=="__main__":
    result = compute()
    if sys.argv[1]=="freeze":
        freeze(HERE/"scores.json",result)
    else:
        assert read(HERE/"scores.json")==result
    for name,row in sorted(result["totals"].items()):
        print(name,row)
