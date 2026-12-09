"""Fetch exact registered revisions into a disposable bare Git cache."""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
PENDING = HERE.parent.parent / "281-scanner-source-readiness" / "pending-evidence.json.gz"
PIN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}")
ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_GLOBAL": "/dev/null",
       "GIT_CONFIG_SYSTEM": "/dev/null"}


def git(directory, *args):
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.allow=never",
         "-c", "protocol.https.allow=always", "--git-dir", str(directory), *args],
        env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=55, check=False,
    )


def fetch(cache, pin):
    if not PIN.fullmatch(pin):
        raise ValueError(pin)
    repository, commit = pin.split("@")
    directory = cache / pin
    directory.mkdir(parents=True, exist_ok=True)
    try:
        git(directory, "init", "--bare")
        exists = git(directory, "cat-file", "-t", commit)
        if exists.stdout.strip() == b"commit":
            return {"status": "cached"}
        result = git(
            directory, "-c", "http.version=HTTP/1.1", "fetch", "--depth=1", "--no-tags",
            "--no-recurse-submodules", f"https://github.com/{repository}.git", commit,
        )
        actual = git(directory, "rev-parse", "FETCH_HEAD")
        if result.returncode == 0 and actual.stdout.strip().decode() == commit:
            return {"status": "fetched"}
        return {"status": "missing", "detail": result.stderr.decode(errors="replace").strip()}
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--pins", type=Path)
    args = parser.parse_args()
    if args.pins:
        pins = json.loads(args.pins.read_text())
    else:
        with gzip.open(PENDING, "rt") as stream:
            cases = json.load(stream)["rows"]
        pins = {pin for row in cases.values() if row["source_id"].startswith("c4/") for pin in row["build_project"]}
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        tasks = {pool.submit(fetch, args.cache, pin): pin for pin in sorted(pins)}
        for task in concurrent.futures.as_completed(tasks):
            pin = tasks[task]
            results[pin] = task.result()
            print(pin, results[pin]["status"], flush=True)
    args.result.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
