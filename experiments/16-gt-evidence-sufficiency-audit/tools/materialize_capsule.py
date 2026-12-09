#!/usr/bin/env python3
"""Execute the byte-frozen experiment-15 materializer for the baseline run."""

from pathlib import Path
import runpy


TARGET = (
    Path(__file__).resolve().parents[2]
    / "15-authorization-path-representation-v2/tools/materialize_capsule.py"
)
runpy.run_path(str(TARGET), run_name="__main__")

