#!/usr/bin/env python3
"""Run revision 3 with the development-frozen v2 semantic encoder unchanged."""

from __future__ import annotations

from pathlib import Path

import build_ir_v2 as frozen


EXP_DIR = Path(__file__).resolve().parents[1]
frozen.SELECTION = EXP_DIR / "config/selection-v3.json"
frozen.SOURCE_SNAPSHOT = EXP_DIR / "config/source-snapshot-v3.json"
frozen.IR_ROOT = EXP_DIR / "results/ir-v2-r3"
frozen.INPUT_ROOT = EXP_DIR / "inputs/ir-v2-r3"
frozen.INDEX = EXP_DIR / "results/input-index-v2-r3.json"


if __name__ == "__main__":
    raise SystemExit(frozen.main())
