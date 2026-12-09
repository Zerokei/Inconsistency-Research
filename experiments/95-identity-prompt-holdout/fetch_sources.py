"""Fetch only the named historical review fixtures from their upstream repositories."""
import hashlib
import json
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
SOURCES = {
    "aave": ("aave/protocol-v2", "master", ["contracts/protocol/lendingpool/LendingPool.sol"]),
    "hybra": ("code-423n4/2025-10-hybra-finance", "main", ["ve33/contracts/GaugeManager.sol"]),
    "ethernaut": ("OpenZeppelin/ethernaut", "master", [f"contracts/src/levels/{n}.sol" for n in ("Shop","Elevator","Dex","DexTwo")]),
    "dvd": ("theredguild/damn-vulnerable-defi","v4.0.0",["src/unstoppable/UnstoppableVault.sol","src/side-entrance/SideEntranceLenderPool.sol","src/naive-receiver/NaiveReceiverPool.sol"]),
    "balancer": ("balancer/balancer-v2-monorepo","master",["pkg/vault/contracts/FlashLoans.sol","pkg/vault/contracts/Fees.sol"]),
}


def get(url):
    req = Request(url, headers={"User-Agent": "paired-historical-source-evaluation"})
    with urlopen(req, timeout=25) as resp:
        return resp.read()


def resolve(repo, ref):
    names = [f"refs/heads/{ref}", f"refs/tags/{ref}^{{}}", f"refs/tags/{ref}"]
    out = subprocess.check_output(["git", "-c", "credential.helper=", "ls-remote", f"https://github.com/{repo}.git", *names], text=True, timeout=35)
    refs = {key: sha for sha, key in (line.split() for line in out.splitlines())}
    return next(refs[key] for key in names if key in refs)


if __name__ == "__main__":
    output = HERE / "sources.json"
    pinned = json.loads(output.read_bytes()) if output.exists() else {}
    manifest = {}
    for project, (repo, ref, paths) in SOURCES.items():
        sha = pinned.get(project, {}).get("commit") or resolve(repo, ref)
        files = {}
        for path in paths:
            name = HERE / "sources" / project / Path(path).name
            url = f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"
            data = name.read_bytes() if name.exists() else get(url)
            digest = hashlib.sha256(data).hexdigest()
            if project in pinned:
                assert pinned[project]["files"][path]["sha256"] == digest
            name.parent.mkdir(parents=True, exist_ok=True)
            if not name.exists():
                name.write_bytes(data)
            files[path] = {"sha256": digest, "url": url}
        manifest[project] = {"repository":repo,"commit":sha,"files":files}
        print(project,sha,len(files),flush=True)
    if pinned:
        assert pinned == manifest
    else:
        with output.open("x") as f:
            json.dump(manifest, f, indent=2)
            f.write("\n")
