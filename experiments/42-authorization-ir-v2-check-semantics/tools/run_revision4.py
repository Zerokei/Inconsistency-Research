#!/usr/bin/env python3
"""Run revision 4 with the development-frozen v2 semantic encoder unchanged."""

from __future__ import annotations

import build_ir_v2 as frozen
from revision4 import configure_encoder


if __name__ == "__main__":
    configure_encoder()
    raise SystemExit(frozen.main())
