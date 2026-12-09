"""Read the frozen answer set and manually audited mechanism matches, then score."""
from collections import Counter
from pathlib import Path
import json
import sys

from paired import prepare, read, freeze

HERE=Path(__file__).resolve().parent


def score():
    _,schedule,_=prepare()
    truth=read(HERE/"oracle.json")
    answers=read(HERE/"answers.json")
    audit=read(HERE/"alarm-audit.json")
    totals={}
    pairs={}
    expected_audit=set()
    for arm in ("v26","v28","repeat26"):
        count=Counter()
        covered=set()
        labels={}
        correct={}
        for key,arms in schedule.items():
            if arm not in arms:
                continue
            result=answers[key][arm]
            label=result["entry_verdict"]
            mechanism=truth["cases"][key][0]
            alarm=label=="confirmed"
            if alarm:
                expected_audit.add(arms[arm])
            match=alarm and mechanism and audit[arms[arm]]["matches_mechanism"]
            count["eligible_positives"]+=bool(mechanism)
            count["eligible_negatives"]+=not mechanism
            count[label]+=1
            count["positive_unresolved"]+=bool(mechanism and label=="unresolved")
            count["negative_unresolved"]+=bool(not mechanism and label=="unresolved")
            count["tp"]+=bool(match)
            count["fp"]+=bool(alarm and not match)
            count["tn"]+=bool(not mechanism and label=="refuted")
            count["positive_refuted"]+=bool(mechanism and label=="refuted")
            if match:
                covered.add(mechanism)
            labels[key]=label
            correct[key]=bool(match or not mechanism and label=="refuted")
        totals[arm]=dict(**count,covered_mechanisms=sorted(covered),
                         eligible_mechanisms=len({truth["cases"][k][0] for k in labels if truth["cases"][k][0]}))
        pairs[arm]=[{"entries":[a,b],"target":kind,"labels":[labels[a],labels[b]],
                     "correct_both":correct[a] and correct[b]} for a,b,kind in truth["pairs"]
                    if a in labels and b in labels]
    assert expected_audit==set(audit)
    return {"entry_counts":totals,"semantic_pairs":pairs}


if __name__=="__main__":
    result=score()
    if "--freeze" in sys.argv:
        freeze(HERE/"scores.json",result)
    else:
        assert result==read(HERE/"scores.json")
    print(json.dumps(result["entry_counts"],ensure_ascii=False,indent=2))
