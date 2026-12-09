"""Settings for the compatibility arm. Experiment 268 stays frozen."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARM = HERE
PLAN = json.loads((HERE / 'manifest.json').read_text())
MODEL = PLAN['model']
PARENT = ROOT / PLAN['parent']
sys.path.insert(1, str(PARENT))


def microcost(inputs, outputs, cached, writes=0):
    rates = PLAN['unit_prices_usd_per_million']
    long = inputs > PLAN['long_context_threshold']
    input_fee = ((inputs - cached - writes) * rates['input']
                 + cached * rates['cached_input'] + writes * rates['cache_write_30m'])
    return input_fee * (2 if long else 1) + outputs * rates['output'] * (1.5 if long else 1)
