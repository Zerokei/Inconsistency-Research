"""Restore exact official compiler releases; do not run project build scripts."""
from concurrent.futures import ThreadPoolExecutor
import json
import re
import subprocess
from urllib.parse import quote

from pack import HERE, ROOT, atomically, digest

CACHE = ROOT / "misc/.cache/scanner-source-intake/solc"
def fetch(item):
    version, release = item
    name = release["path"]
    if not re.fullmatch(r"soljson-v[0-9.]+(?:-pre\.\d+)?\+commit\.[a-f0-9]+\.js", name):
        raise ValueError(name)
    path = CACHE / name
    sha = release["sha256"].removeprefix("0x")
    if not path.is_file() or digest(path.read_bytes()) != sha:
        for origin in ("https://binaries.soliditylang.org/wasm/",
                       "https://raw.githubusercontent.com/argotorg/solc-bin/gh-pages/wasm/"):
            result = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                                     "--max-time", "90", "--retry", "1", origin+quote(name,safe="+")],
                                    stdout=subprocess.PIPE)
            if result.returncode == 0 and digest(result.stdout) == sha:
                raw = result.stdout
                break
        else:
            raise ValueError(f"Could not get Solidity release with recorded checksum: {name}")
        atomically(path, raw)
    return version

if __name__ == "__main__":
    releases = json.loads((HERE / "compilers.json").read_bytes())["releases"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for verified in pool.map(fetch, releases.items()):
            print(verified)
