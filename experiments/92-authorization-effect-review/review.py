"""Current external-identity Taint entry point; pilot variants are archived in replay.py."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scoped"))
from current import main
from verify import verify


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["show", "run", "verify"])
    parser.add_argument("entry_id", nargs="?")
    args = parser.parse_args()
    if (args.mode == "show") != bool(args.entry_id):
        parser.error("show requires exactly one entry ID; run and verify use the frozen cohort")
    if args.mode == "verify":
        verify()
    else:
        main(args.mode)
