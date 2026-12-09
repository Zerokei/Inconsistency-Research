"""Dispatch only preregistered neutral semantic packets, keeping the pinned model response."""
import json
import os
from pathlib import Path
import sys
from dotenv import dotenv_values

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'Scanner'))
from scanner.authorization.decider import CreditDecider, DELIVERY
from scanner.review import DEC_MODEL
from scanner.routing_review import request_bytes
from scanner.source import digest

def main():
    requests=json.loads((HERE/'requests.json').read_bytes())
    assert len(requests)<=json.loads((HERE/'manifest.json').read_bytes())['budget']['max_new_requests']
    key='OPENROUTER_DECISION_MODEL_API_KEY'
    if key not in os.environ:
        os.environ[key]=dotenv_values(ROOT/'.env').get(key) or ''
    decider=CreditDecider(HERE/'cache',True,False)
    for context in requests:
        assert set(context)=={'registration','consideration','delivery'} and all(len(v)<=400 for v in context.values())
        body=dict(model=DEC_MODEL,state=context,questions=DELIVERY)
        wire=digest(request_bytes('decider',body))
        result=decider.beneficiary(context)
        print(wire,result['status'],result['choice'],flush=True)
        if result['choice'] is None:
            raise SystemExit(2)

if __name__=='__main__':
    main()
