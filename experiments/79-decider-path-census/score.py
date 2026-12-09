"""Read-only aggregate routing audit over the fixed Decider observations."""
import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "77-external-contract-identity"
SMOKE = HERE.parent / "78-decider-path-smoke"
VERSION = "perplexity/pplx-decider-v1.3-20261112"


def load(path):
    return json.loads(path.read_bytes())


def ground_truth(items):
    # All required witnesses of one alternative must survive. Anchors from 77's two check-review files.
    local = {
        "017": ("receiveUpPool", 2491, [(2503,2507), (2504,2507)]),
        "056": ("swapExactJarForJar", 1122, [(1151,1162), (1139,1195)]),
        "057": ("anySwapOutUnderlyingWithPermit", 264, [(275,277)]),
        "066": ("withdraw", 3659, [(3660,3691), (3667,3691)]),
        "069": ("deposit", 1611, [(1627,1628), (1628,1634)]),
        "072": ("migrateStake", 1133, [(1134,1135)]),
    }
    oracle = {}
    for gt,(name,line,pairs) in local.items():
        hits = [i for i in items if i["name"] == name and i["line"] == line]
        assert len({i["id"] for i in hits}) == 1
        parts = [[i["request"] for i in hits if i["lines"] == list(pair)] for pair in pairs]
        assert all(len(keys)==1 for keys in parts)
        oracle[gt] = [parts]
    for gt, names, digest, ordered in [
        ("025",["swapExactTokensForTokens"],"652bb51f4bc9f27537e0a264929752fd58abf0fb78368a7655dfc6fd9bbc3e82",[2269,2274,1970,1906,1899,1906,1971,2274,2280,2249,2251]),
        ("043",["transfer","transferFrom"],"29bb5c691c87dd48209c0d2ff31592b4a67b0157b3f56f01a4428fcf8e6584cf",[444,1348,793,794]),
    ]:
        oracle[gt]=[]
        for name in names:
            keys=[]
            for i in items:
                if i["name"]!=name or i["source"]!=digest:
                    continue
                for p in i["proofs"]:
                    if p["kind"]!="expanded":
                        continue
                    trace=p["trace"]
                    if gt=="025" and trace[-1][-1]!=3:
                        continue
                    if gt=="043" and trace[-1][0]!="success-write":
                        continue
                    walk=iter(s[1] for s in trace)
                    if all(any(line==v for line in walk) for v in ordered):
                        keys.append(i["request"])
            assert keys
            oracle[gt].append([keys])
    return oracle


def evaluate(partial=False):
    manifest=load(HERE/"manifest.json")
    items=manifest["items"]
    raw=(HERE/"requests.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest()==manifest["requests_sha256"]
    packets=json.loads(raw)
    paths={i["request"] for i in items}
    by_entry=defaultdict(set)
    for i in items:
        by_entry[i["id"]].add(i["request"])
    assert paths==set(packets) and len(by_entry)==126
    calls, usage= {}, Counter()
    for k in sorted(paths):
        encoded = (json.dumps(packets[k], ensure_ascii=False, indent=2) + "\n").encode()
        assert hashlib.sha256(encoded).hexdigest() == k
        file=HERE/"responses"/(k+".json")
        if not file.exists():
            calls[k]="pending"
            continue
        receipt=load(file)
        assert receipt["request_sha256"]==k
        data=receipt.get("response",{})
        a=data.get("answers",{}).get("route",{})
        probs=a.get("probabilities",{})
        if receipt.get("status")==200 and data.get("model")==VERSION and set(probs)=={"concern","insufficient","explained"} and all(0 <= p <= 1 for p in probs.values()) and math.isclose(sum(probs.values()),1,abs_tol=0.001) and a.get("choice")==max(probs,key=probs.get):
            calls[k]=a["choice"]
        else:
            calls[k]="unknown"
        usage.update({key:data.get("usage",{}).get(key,0) for key in ("input_tokens","output_tokens","cost")})
    if not partial and "pending" in calls.values():
        raise SystemExit("Incomplete responses; use --partial for an interim status")
    old=[x for x in load(PREV/"results.json")["entries"] if x["links"]]
    labels=[l.split("|")[4].strip() for l in (PREV/"candidate-cause-review.md").read_text().splitlines() if re.match(r"^\| \d+ \|",l)]
    assert len(old)==len(labels)==96
    noise={e["id"]:k for e,k in zip(old,labels) if not k.startswith(("已有 GT","待核"))}
    first=load(SMOKE/"manifest.json")["items"]
    smoke_ids={x["entry_id"] for x in first}
    gt=ground_truth(items)
    assert len(noise)==57 and len(set(noise)-smoke_ids)==52
    old_packets=load(SMOKE/"requests.json")
    paired=[]
    for x in first:
        obs=old_packets[x["item"]]["state"]["observation"]
        matches=[i for i in items if i["id"]==x["entry_id"] and i["lines"]==obs]
        assert len(matches)==1
        old_choice=load(SMOKE/"responses"/(x["item"]+".json"))["response"]["answers"]["route"]["choice"]
        paired.append([x["project"],x["entry"],old_choice,calls[matches[0]["request"]]])
    result={"counts":dict(Counter(calls.values())),"usage":dict(usage),"smoke_pairs":paired,"noise_by_category":dict(sorted(Counter(noise.values()).items())),"policies":{}}
    if "pending" in calls.values():
        return result
    for policy,forward in [("strict",{"concern"}),("conservative",{"concern","insufficient"})]:
        passed={k for k,v in calls.items() if v in forward}
        fallback={k for k,v in calls.items() if v=="unknown"}
        queue={e for e,ks in by_entry.items() if ks & (passed|fallback)}
        retained={g:any(all(set(observations)&passed for observations in group) for group in alternatives) for g,alternatives in gt.items()}
        possible={g:any(all(set(observations)&(passed|fallback) for observations in group) for group in alternatives) for g,alternatives in gt.items()}
        excluded=set(by_entry)-queue
        mixed=sum(bool(keys & (passed|fallback)) and bool(keys - (passed|fallback)) for keys in by_entry.values())
        result["policies"][policy]={"sent":len(queue),"sent_outside_smoke":len(queue-smoke_ids),"noise_removed":len(set(noise)&excluded),
            "entries_with_both_forwarded_and_filtered_paths":mixed,
            "noise_removed_outside_smoke":len((set(noise)-smoke_ids)&excluded),"other_removed":len(excluded-set(noise)),
            "gt":retained,"gt_unresolved":[g for g in gt if not retained[g] and possible[g]],"noise_removed_by_category":dict(sorted(Counter(noise[k] for k in excluded&set(noise)).items()))}
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--partial",action="store_true")
    print(json.dumps(evaluate(parser.parse_args().partial),ensure_ascii=False,indent=2))
