"""Recheck the frozen handoff, model receipts and original entry/GT scoring protocol."""
import argparse

from detector import BASE, archived, entry_results, local_module, prepare

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true", help="write results.json if missing")
    args = cli.parse_args()
    prepare()
    for row in entry_results():
        expected = "completed" if row["task"] else "no_candidate"
        archived.bind(row["state"] == expected, f"Unexpected receipt state for {row['signature']}")
    local_module(BASE / "score.py").main(False, args.freeze)
