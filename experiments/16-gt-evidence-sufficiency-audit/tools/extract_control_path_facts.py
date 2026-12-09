#!/usr/bin/env python3
"""Execute the byte-frozen experiment-15 extractor for the baseline run."""

from pathlib import Path
import runpy


TARGET = (
    Path(__file__).resolve().parents[2]
    / "15-authorization-path-representation-v2/tools/extract_control_path_facts.py"
)
runpy.run_path(str(TARGET), run_name="__main__")

