import json
import math
import os
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLAN=json.loads((HERE/'manifest.json').read_text())
MODEL=os.environ.get('TRACE_ARM','gpt-4o')
if MODEL=='gpt-6-luna':
    PLAN.update(json.loads((HERE/'luna-plan.json').read_text()))
elif MODEL!='gpt-4o':
    raise ValueError('Unregistered benchmark arm')
ARM=HERE/MODEL


def microcost(i,o,c,write=0):
    if MODEL=='gpt-4o':
        return 2.5*(i-c)+1.25*c+10*o
    scale=2 if i>PLAN['long_context_threshold'] else 1
    return (.10*(i-c-write)+.01*c+.125*write)*scale+.5*o*(1.5 if scale==2 else 1)
