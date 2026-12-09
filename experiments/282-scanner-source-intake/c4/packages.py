"""Resolve and fetch Solidity npm archives using committed version evidence."""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
from dataclasses import asdict, dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile

NAME = r"(?:@[A-Za-z0-9_.-]+/)?[A-Za-z0-9_.-]+"
VERSION = r"\d+\.\d+\.\d+(?:-[\w.-]+)?"
UNPKG = re.compile(rf"https://unpkg\.com/({NAME})@({VERSION})/(.+)")
INTEGRITY = re.compile(r"(sha(?:1|256|384|512))-([A-Za-z0-9+/=]+)")


@dataclass(frozen=True)
class Package:
    name: str
    version: str
    integrity: str | None = None

    @property
    def key(self):
        return self.name + "@" + self.version

    @property
    def url(self):
        return f"https://registry.npmjs.org/{self.name}/-/{self.name.rsplit('/', 1)[-1]}-{self.version}.tgz"

    def path(self, cache):
        return cache / (self.key + ".tgz")

    def verify(self, data):
        if self.integrity is None:
            return True
        for value in self.integrity.split():
            part = INTEGRITY.fullmatch(value)
            if part and hashlib.new(part[1], data).digest() == base64.b64decode(part[2], validate=True):
                return True
        return False

    def source(self, cache, path):
        return unpack(self, self.path(cache)).get(path)


@lru_cache(maxsize=128)
def unpack(package, path):
    if not path.is_file():
        return {}
    content = path.read_bytes()
    if not package.verify(content):
        return {}
    with tarfile.open(path, "r:gz") as archive:
        metadata = archive.extractfile(archive.getmember("package/package.json"))
        manifest = json.load(metadata)
        if manifest.get("name") != package.name or manifest.get("version") != package.version:
            return {}
        result = {}
        for member in archive:
            if member.isreg() and member.name.startswith("package/") and member.name.endswith(".sol"):
                result[member.name.removeprefix("package/")] = archive.extractfile(member).read()
        return result


def package_record(tree, path, name, spec=None):
    if not tree.regular(path):
        return None
    text = tree.read(path).decode()
    suffix = path.rsplit("/", 1)[-1]
    options = []
    if suffix == "package-lock.json":
        lock = json.loads(text)
        item = lock.get("packages", {}).get("node_modules/" + name)
        if item is None:
            item = lock.get("dependencies", {}).get(name)
        if isinstance(item, dict):
            if item.get("name") and re.fullmatch(NAME, item["name"]):
                name = item["name"]
            options.append((item.get("version", ""), item.get("integrity")))
    elif suffix == "yarn.lock":
        for entry in re.split(r"\n(?=\S)", text):
            header, _, body = entry.partition("\n")
            patterns = {f"{name}@{spec}", f"{name}@npm:{spec}"}
            if not body or not any(
                item.strip().strip('"').startswith(name + "@") and
                (spec is None or item.strip().strip('"') in patterns)
                for item in header.removesuffix(":").split(",")
            ):
                continue
            match = re.search(r'^\s+version:?\s+"?([^"\s]+)', body, re.M)
            integrity = re.search(r'^\s+integrity:?\s+"?([^"\s]+)', body, re.M)
            if match:
                options.append((match[1], integrity[1] if integrity else None))
    elif suffix == "pnpm-lock.yaml":
        for match in re.finditer(rf"^  ['\"]?/?{re.escape(name)}[@/]({VERSION})['\"]?:\s*\n((?:    .+\n)*)", text, re.M):
            integrity = re.search(r"integrity:\s*([^,\s}]+)", match[2])
            options.append((match[1], integrity[1] if integrity else None))
        if len({version for version, _ in options}) > 1 and spec:
            resolved = {
                match[1] for match in re.finditer(
                    rf"^\s{{4,}}['\"]?{re.escape(name)}['\"]?:\s*\n"
                    rf"\s+specifier: ['\"]?{re.escape(spec)}['\"]?\s*\n"
                    rf"\s+version: ['\"]?({VERSION})", text, re.M
                )
            }
            options = [item for item in options if item[0] in resolved]
    elif suffix == "bun.lock":
        for match in re.finditer(rf'"{re.escape(name)}":\s*\["{re.escape(name)}@({VERSION})",\s*""[^\n]+', text):
            integrity = re.search(r'"(sha(?:1|256|384|512)-[A-Za-z0-9+/=]+)"', match[0])
            options.append((match[1], integrity[1] if integrity else None))
    alias = re.fullmatch(rf"npm:({NAME})@.+", spec or "")
    if alias:
        name = alias[1]
    stable = {Package(name, version, integrity) for version, integrity in options if re.fullmatch(VERSION, version)}
    versions = {package.version for package in stable}
    if len(versions) == 1:
        return sorted(stable, key=lambda package: package.integrity or "")[-1]
    return None


def fetch(cache, package):
    if not re.fullmatch(NAME, package.name) or not re.fullmatch(VERSION, package.version):
        raise ValueError(package)
    target = package.path(cache)
    target.parent.mkdir(parents=True, exist_ok=True)
    existing = target.read_bytes() if target.is_file() else None
    if existing is not None and package.verify(existing):
        data, acquisition = existing, "cached"
    else:
        data, acquisition = None, "npm"
        if package.integrity and (match := INTEGRITY.fullmatch(package.integrity)):
            digest = base64.b64decode(match[2], validate=True).hex()
            npm_cache = Path.home() / ".npm/_cacache/content-v2" / match[1] / digest[:2] / digest[2:4] / digest[4:]
            if npm_cache.is_file():
                data = npm_cache.read_bytes()
                acquisition = "npm-content-cache"
        if data is None:
            process = subprocess.run(
                ["curl", "--fail", "--silent", "--show-error", "--retry", "2",
                 "--connect-timeout", "8", "--max-time", "35", "--proto", "=https", package.url],
                capture_output=True, check=False,
            )
            if process.returncode:
                return {"status": "missing", "detail": process.stderr.decode().strip()}
            data = process.stdout
        if not package.verify(data):
            return {"status": "integrity_mismatch"}
        target.write_bytes(data)
    return {"status": acquisition, "sha256": hashlib.sha256(data).hexdigest(),
            "integrity": package.integrity, "url": package.url}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("requests", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    packages = [Package(**item) for item in json.loads(args.requests.read_text())]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {pool.submit(fetch, args.cache, package): package.key for package in packages}
        result = {}
        for task in concurrent.futures.as_completed(tasks):
            result[tasks[task]] = task.result()
            print(tasks[task], result[tasks[task]]["status"], flush=True)
    args.result.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
