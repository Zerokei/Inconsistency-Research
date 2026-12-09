"""Cache parsed units within one run of the frozen local detection rules."""
from functools import lru_cache
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
review = runpy.run_path(str(root/'258-holder-forwarding-proof/review.py'))
base = review['base']
with patch.object(base,'Unit',lru_cache(None)(base.Unit)):
    print(json.dumps(review['analyze'](json.load(sys.stdin))))
