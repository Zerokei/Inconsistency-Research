"""Freeze official audit file inventories to verify report-wide language exclusions."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from catalog import CAT, read, write

# Report Scope sections explicitly describe a non-Solidity codebase. The
# independent scope.txt inventory must agree before any findings are excluded.
AUDITS = {
    "2025-01-pump-science": "2025-01-pump-science",
    "2024-11-mantra-chain": "2024-11-mantra",
    "2024-11-mantra-dex": "2024-11-mantra-dex",
    "2025-01-initia-move": "2025-01-initia-move",
    "2025-01-initia-rollup-modules": "2025-01-initia-modules",
    "2025-02-initia-cosmos": "2025-02-initia-cosmos",
    "2025-04-cabal-liquid-staking-token": "2025-04-cabal",
    "2025-03-starknet-perpetual": "2025-03-starknet",
    "2025-02-blend-v2-audit-certora-formal-verification": "2025-02-blend",
    "2025-10-reflector-v3": "2025-10-reflector",
    "2025-09-succinct": "2025-09-succinct",
    "2025-09-monad": "2025-09-monad",
    "2025-11-swafe": "2025-11-swafe",
    "2026-04-k2": "2026-04-k2",
}
LANGUAGES = {".rs":"Rust", ".go":"Go", ".cairo":"Cairo", ".move":"Move",
             ".cpp":"C++", ".hpp":"C++", ".cc":"C++", ".h":"C/C++", ".c":"C", ".s":"汇编"}
DIR = CAT / "scope"


def fetch(pair):
    slug, repo = pair
    url = f"https://raw.githubusercontent.com/code-423n4/{repo}/main/scope.txt"
    path = DIR / (slug + ".txt")
    if path.is_file():
        return
    try:
        with urlopen(url, timeout=20) as response:
            blob = response.read()
        if blob and b"<html" not in blob[:200].lower():
            path.write_bytes(blob)
    except (URLError, TimeoutError, ConnectionError) as exc:
        print(slug, exc)


def inventory():
    results = {}
    for slug, repo in AUDITS.items():
        path = DIR / (slug + ".txt")
        if not path.is_file():
            continue
        lines = [line.strip() for line in path.read_text().splitlines() if line.strip()]
        exts = Counter(Path(line).suffix.lower() for line in lines)
        confirmed = all(ext in LANGUAGES for ext in exts) and bool(exts)
        results[slug] = dict(
            source=f"https://github.com/code-423n4/{repo}/blob/main/scope.txt",
            scope_section=f"https://code4rena.com/reports/{slug}#scope",
            snapshot="catalog/scope/" + path.name, sha256=sha256(path.read_bytes()).hexdigest(),
            file_count=len(lines), extensions=dict(sorted(exts.items())),
            languages=sorted({LANGUAGES[ext] for ext in exts if ext in LANGUAGES}),
            exclusively_non_solidity=confirmed)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        DIR.mkdir(exist_ok=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(fetch, AUDITS.items()))
    result = inventory()
    if args.write:
        write(CAT / "language-scope.json", result)
    else:
        assert read(CAT / "language-scope.json") == result
    print(len(result), "scope inventories;", sum(row["exclusively_non_solidity"] for row in result.values()), "matched")
