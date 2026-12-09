"""Install the approved, pinned compiler artifacts without modifying solc-select."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import sys
import urllib.request

from Crypto.Hash import keccak
from solc_select.solc_select import ARTIFACTS_DIR


def hashes(data: bytes) -> dict[str, str]:
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "keccak256": keccak.new(digest_bits=256, data=data).hexdigest(),
    }


def download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=45) as response:
        return response.read()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    plan_bytes = args.plan.read_bytes()
    plan = json.loads(plan_bytes)
    assert plan["platform"] == "linux/amd64"
    report = {
        "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
        "model_calls": 0,
        "indexes": [],
        "artifacts": [],
        "errors": [],
    }

    try:
        indexes = {}
        for entry in plan["indexes"]:
            assert entry["repository"] in {"argotorg/solc-bin", "crytic/solc"}
            assert re.fullmatch(r"[0-9a-f]{40}", entry["commit"])
            url = (
                f"https://raw.githubusercontent.com/{entry['repository']}/"
                f"{entry['commit']}/{entry['path']}"
            )
            data = download(url)
            indexes[entry["repository"]] = json.loads(data)
            report["indexes"].append({"url": url, "sha256": hashlib.sha256(data).hexdigest()})

        for entry in plan["artifacts"]:
            assert re.fullmatch(r"\d+\.\d+\.\d+", entry["version"])
            assert all(re.fullmatch(r"[0-9a-f]{64}", entry[k]) for k in ("sha256", "keccak256"))
            repository = entry["repository"]
            index = indexes[repository]
            index_entry = next(i for i in plan["indexes"] if i["repository"] == repository)
            assert entry["commit"] == index_entry["commit"]
            artifact_name = index["releases"][entry["version"]]
            assert entry["path"] == str(Path(index_entry["path"]).parent / artifact_name)
            assert entry["url"] == (
                f"https://raw.githubusercontent.com/{repository}/{entry['commit']}/{entry['path']}"
            )
            checksum_index = indexes[entry.get("checksum_repository", repository)]
            checksum_name = checksum_index["releases"][entry["version"]]
            build = next(b for b in checksum_index["builds"] if (b.get("path") or b.get("name")) == checksum_name)
            assert all(build[key].removeprefix("0x") == entry[key] for key in ("sha256", "keccak256"))

        def install(entry: dict) -> dict:
            version = entry["version"]
            target = ARTIFACTS_DIR / f"solc-{version}" / f"solc-{version}"
            if target.exists():
                data = target.read_bytes()
                cached = True
            else:
                print(f"Downloading solc {version}", file=sys.stderr, flush=True)
                data = download(entry["url"])
                cached = False
            actual = hashes(data)
            if any(actual[key] != entry[key] for key in actual):
                raise ValueError(f"Compiler hash mismatch: {version}; actual={actual}")
            if not data.startswith(b"\x7fELF"):
                raise ValueError(f"Not an ELF binary: {version}")
            if not cached:
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_suffix(".download")
                temporary.write_bytes(data)
                temporary.replace(target)
            target.chmod(0o755)
            print(f"Verified solc {version}", file=sys.stderr, flush=True)
            return {"version": version, "url": entry["url"], "bytes": len(data), **actual, "cached": cached}

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(install, e): e["version"] for e in plan["artifacts"]}
            for future in as_completed(futures):
                if future.cancelled():
                    continue
                try:
                    report["artifacts"].append(future.result())
                except Exception as error:
                    report["errors"].append({"version": futures[future], "error": f"{type(error).__name__}: {error}"})
                    for pending in futures:
                        pending.cancel()
    except Exception as error:
        report["errors"].append({"error": f"{type(error).__name__}: {error}"})

    report["artifacts"].sort(key=lambda e: tuple(map(int, e["version"].split("."))))
    report["passed"] = not report["errors"] and len(report["artifacts"]) == len(plan["artifacts"])
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
