"""Replay the fixed archive using the same transport, schema and budget as experiment 82."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "82-external-identity-taint"))
import run as previous

if __name__ == "__main__":
    previous.HERE = HERE
    previous.main()
