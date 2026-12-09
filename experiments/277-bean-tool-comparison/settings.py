"""Redirect frozen TRACE stages to the single-case outputs and budget."""
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARENT = ROOT / 'experiments/268-trace-repo-corpus'
PLAN = json.loads((HERE/'manifest.json').read_bytes())
ARM = HERE/os.environ['TRACE_ARM']
MODEL = {'gpt-4o':'gpt-4o','gpt-6-luna':'gpt-6-luna','luna-json':'gpt-6-luna'}[ARM.name]
PLAN.update(model=MODEL, max_new_usd=PLAN['budget']['trace_usd_each_arm'])


def microcost(i, o, c, write=0):
    if MODEL == 'gpt-4o':
        return 2.5*(i-c)+1.25*c+10*o
    scale = 2 if i > PLAN['long_context_threshold'] else 1
    return (.10*(i-c-write)+.01*c+.125*write)*scale+.5*o*(1.5 if scale==2 else 1)
