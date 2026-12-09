"""Read-only integrity check for the definition review and its frozen evidence."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "experiments/_shared"))
from src.registry_inputs import registry_input


def check_hash(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"文件哈希不符 {path}")


def verify():
    manifest = json.loads((HERE / "manifest.json").read_text())
    snapshot = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert sha256(snapshot).hexdigest() == manifest["registry_uncompressed_sha256"]
    registry = json.loads(snapshot)
    assert registry["registry_version"] == manifest["registry_version"]
    entries = []
    excluded = []
    source_count = 0
    def case_input(path):
        return registry_input(ROOT, manifest["registry_version"], ROOT / path)

    for case in registry["cases"]:
        metadata = case_input(case["case_json"])
        check_hash(metadata, case["case_json_sha256"])
        check_hash(case_input(case["description_html"]), case["description_sha256"])
        for item in case["source_files"] + case["assets"]:
            check_hash(case_input(item["path"]), item["sha256"])
        source_count += len(case["source_files"])
        if case["status"] == "classified":
            for finding in json.loads(metadata.read_text())["evaluation_reference"]["judge"]:
                entries.append((case["case_id"], finding["id"]))
        elif case["status"] == "excluded":
            excluded.append(case["case_id"])
    assert source_count == manifest["source_files_verified"]

    for name, expected in manifest["table_sha256"].items():
        check_hash(HERE / name, expected)
    included_text = (HERE / "included.md").read_text()
    excluded_text = (HERE / "excluded.md").read_text()
    recorded = re.findall(r"\[([^\[\]\n]+) / ([^\[\]\n]+)\]\(\.\./\.\./datasets/test_cases/", included_text)
    assert Counter(recorded) == Counter(entries)
    assert len(entries) == manifest["included_finding_count"]
    ids = re.findall(r"\]\(\.\./\.\./datasets/excluded_cases/([^/]+)/description/index.html\)", excluded_text)
    assert Counter(ids) == Counter(excluded)
    labels = {"过授": "grant", "误拒": "deny", "双向": "both", "条件成立": "conditional",
              "定义外": "outside", "符合既有政策": "policy", "威胁模型外": "threat",
              "所称偏差未成立或未证实": "unconfirmed", "材料不足": "unknown"}
    for body, name, field in [(included_text, "included", 3), (excluded_text, "excluded", 2)]:
        rows = [line.split(" | ") for line in body.splitlines() if line.startswith("| ")][1:]
        counts = Counter(labels[row[field - 1]] for row in rows)
        assert counts == manifest[name + "_dispositions"]
    assert sum(manifest["included_dispositions"].values()) == manifest["included_root_count"]
    assert sum(manifest["excluded_dispositions"].values()) == manifest["case_counts"]["excluded"]
    for text in [included_text, excluded_text, (HERE / "REPORT.md").read_text()]:
        for href in re.findall(r"\]\(([^)]+)\)", text):
            if href.startswith("https://"):
                continue
            path, _, anchor = unquote(href).partition("#")
            target = registry_input(ROOT, manifest["registry_version"], HERE / path)
            assert target.is_file(), href
            if re.fullmatch(r"L\d+", anchor):
                assert 0 < int(anchor[1:]) <= len(target.read_bytes().splitlines()), href
    print(f"已核对 {len(entries)} 条登记、{manifest['included_root_count']} 个根因、"
          f"{len(excluded)} 个排除案例及 {source_count} 个登记源码文件。")


if __name__ == "__main__":
    verify()
