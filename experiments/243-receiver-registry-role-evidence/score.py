"""Check the two GT adjudications against the normally routed, bound receipts."""
import json
from pathlib import Path
import subprocess
import sys
from evaluate import HERE,prepare,sha,read

def score():
    cfg,_=prepare()
    decisions=read(HERE/"adjudications.json")
    measured=json.loads(subprocess.check_output([sys.executable,HERE/"evaluate.py","verify"]))
    assert set(decisions)==set(measured)==set(cfg["targets"])
    totals=dict(targets=len(measured),static_candidates=0,normal_taint=0,confirmed_gt=0)
    for gt,outcome in measured.items():
        target=cfg["targets"][gt]
        note=decisions[gt]
        file=HERE/"decider"/(target["task"]+".json")
        assert sha(file.read_bytes())==note["decider_receipt_sha256"]
        assert outcome["choice"]==note["decider_choice"] and outcome["decider"]=="answered"
        totals["static_candidates"]+=outcome["stage"]=="review"
        if outcome["route"]=="taint":
            assert outcome["status"]=="completed" and note["taint_receipt_sha256"]==outcome["receipt_sha256"]
            effects=outcome["answer"]["effects"]
            assert [e["verdict"] for e in effects]==note["effect_verdicts"]
            target_effect=note["confirmed_target_effect_index"]
            if target_effect is not None:
                assert effects[target_effect]["verdict"]=="confirmed"
                totals["confirmed_gt"]+=1
            totals["normal_taint"]+=1
        else:
            assert outcome["route"]=="defer" and "answer" not in outcome
            assert note["confirmed_target_effect_index"] is None
            assert not (HERE/"receipts"/(target["taint_sha256"]+"-taint.json")).exists()
    return totals
if __name__=="__main__":
    print(json.dumps(score()))
