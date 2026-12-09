"""Print the paired matrix and cross-check audited positive verdicts, offline."""
import json
from collections import Counter
from pathlib import Path

here = Path(__file__).resolve().parent
def load(p):
    return json.loads(p.read_bytes())
reference=load(here/"reference.json")
reviews=load(here/"review.json")
tasks=load(here/"inputs.json")
assert (here/"inputs.json").read_bytes()==(here/"v2/inputs.json").read_bytes()
counts=[Counter(),Counter()]
print("| 家族 | 机制或合法对照 | 首轮 | 明确裁决后 | 证据复核 |")
print("|---|---|---|---|---|")
for key,row in reference.items():
    identity=row["identity"]
    positive=isinstance(identity,int)
    verdicts=[]
    for i,arm in enumerate((here,here/"v2")):
        receipt=load(arm/"receipts"/(key+".json"))
        assert receipt["status"]=="completed"
        payload=receipt["response"]
        response=json.loads(next(c["text"] for item in payload["output"] for c in item.get("content",[]) if c["type"]=="output_text"))
        verdict=response["verdict"]
        verdicts.append(f"[{verdict}]({'' if i==0 else 'v2/'}receipts/{key}.json)")
        if positive:
            match=reviews[str(identity)][i]
            assert (match in {"strict","conditional","partial","unsupported"})==(verdict=="confirmed")
        else:
            match={"confirmed":"false_alarm","unresolved":"abstain","refuted":"refuted"}[verdict]
        counts[i]["GT" if positive else "control",match]+=1
    note=reviews[str(identity)][2] if positive else "本入口的家族级合法对照。"
    print(f"| {row['family']} | {identity} | {' | '.join(verdicts)} | {note} |")
print()
for arm,total in zip(("首轮","配对轮"),counts):
    print(arm,dict(sorted(total.items())))
