"""Add the requested target-Vault check and refresh concise local provenance."""
from pathlib import Path
import difflib
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CID = "yaxis-m13"
CASE = ROOT / "datasets/test_cases" / CID


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def inventory(folder):
    return {str(path.relative_to(ROOT)): {"sha256": sha(path), "bytes": path.stat().st_size} for path in sorted(folder.rglob("*")) if path.is_file()}


assert not (RUN / "applied.json").exists()
source = CASE / "fixed/Controller.sol"
previous = source.read_bytes()
previous_sha = sha(source)
assert previous_sha == "f9011130365968b8512add91ee674c69264d93cb7b57c6374b2618f1ac3292ad"
anchor = b'    {\n        require(manager.allowedConverters(_converter), "!allowedConverters");\n        _vaultDetails[_vault].converter = _converter;'
replacement = b'    {\n        require(manager.allowedVaults(_vault), "!_vault");\n        require(manager.allowedConverters(_converter), "!allowedConverters");\n        _vaultDetails[_vault].converter = _converter;'
assert previous.count(anchor) == 1
patched = previous.replace(anchor, replacement, 1)
patched_sha = hashlib.sha256(patched).hexdigest()
manifest = json.loads((ROOT / "datasets/manifest.json").read_text())
frozen = ["misc/fixed-review/2026-10-29", "misc/fixed-withdrawal/2026-10-30-three-unconfirmed", "misc/fixed-context-supplement/2026-10-30-seven-cases", "misc/fixed-scope-review/2026-10-30-user-scope-and-traces", "misc/fixed-local-patch/2026-10-30-yaxis-setcap", "misc/fixed-caller-supplement/2026-10-30-pooltogether-remediation", "misc/fixed-tn-review/2026-10-30-rereview-and-cleanup", "misc/fixed-policy-recheck/2026-10-30-yaxis"]
dump(RUN / "baseline.json", {"manifest_registry_version": manifest["registry_version"], "manifest_sha256": sha(ROOT / "datasets/manifest.json"), "datasets": inventory(ROOT / "datasets"), "frozen_runs": {folder: inventory(ROOT / folder) for folder in frozen}})
shutil.copytree(CASE, RUN / "before" / CASE.relative_to(ROOT))
for name in ["manifest.json", "ac_categories.json"]:
    target = RUN / "before/datasets" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "datasets" / name, target)

metadata_path = CASE / "description/assets/fixed-version.json"
fixed = json.loads(metadata_path.read_text())
upstream_path = "contracts/v3/controllers/Controller.sol"
upstream = previous
start, end = upstream.index(b"    function setCap("), upstream.index(b"    function setConverter(")
guard = b'        require(manager.allowedVaults(_vault), "!_vault");\n'
assert upstream[start:end].count(guard) == 1
upstream = upstream[:start] + upstream[start:end].replace(guard, b"", 1) + upstream[end:]
assert hashlib.sha256(upstream).hexdigest() == fixed["local_derivation"]["parent_source_sha256"]
patch = "".join(difflib.unified_diff(upstream.decode().splitlines(keepends=True), patched.decode().splitlines(keepends=True), fromfile="a/" + upstream_path, tofile="b/" + upstream_path))
(RUN / "combined-vault-allowlist.patch").write_text(patch)
(RUN / "setconverter.patch").write_text("".join(difflib.unified_diff(previous.decode().splitlines(keepends=True), patched.decode().splitlines(keepends=True), fromfile="a/" + upstream_path, tofile="b/" + upstream_path)))
fixed["summary"] = "上游 addStrategy/removeStrategy 修复保留；本地派生版在 setCap 与 setConverter 写入配置前均检查目标 Vault 的治理许可，拒绝 strategist 为未许可目标修改这些配置。策略与 Vault 的归属、相关记账影响仍是独立待核实项；完整权限控制 TN 资格暂不确认。"
for item in fixed["files"]:
    if item["path"] == "../fixed/Controller.sol":
        assert item["sha256"] == previous_sha
        item["sha256"] = patched_sha
        item["line_count"] = len(patched.decode().splitlines())
for version in fixed["versions"]:
    if version.get("provenance") == "locally_patched":
        version["version_id"] = "yaxis-m13-local-vault-allowlist-20261030"
        version["source_sha256"] = patched_sha
        version["verification"] = "上游基线上增加 setCap 与 setConverter 的目标 Vault 许可检查；本地派生源码。"
fixed["local_derivation"]["source_sha256"] = patched_sha
fixed["local_derivation"]["patch_sha256"] = sha(RUN / "combined-vault-allowlist.patch")
fixed["local_derivation"]["change"] = '在 setCap 与 setConverter 的状态写入前增加 require(manager.allowedVaults(_vault), "!_vault");'
fixed["authorization_review"]["tn_eligibility"] = "inconclusive"
fixed["authorization_review"]["reason"] = "setCap/setConverter 的目标 Vault 许可检查均已补齐；策略与 Vault 配对及其记账影响不由这两个目标检查保证，完整权限 TN 资格仍待核实。"
fixed["verification"] = {
    "method": "核对登记源码和本地差分，检查角色限制、目标检查位置及来源哈希。",
    "results": ["原 M-13 的 addStrategy/removeStrategy 目标许可修复保留。", "setCap 与 setConverter 均在状态写入前检查 manager.allowedVaults(_vault)；setConverter 的 onlyStrategist 和 allowedConverters 检查保留。", "相对上一版本仅新增 setConverter 的一行 require；相对上游源码共增加两个目标 Vault 检查。"],
    "limitations": ["本地派生补丁不声称为上游原始代码或链上部署。", "本次未执行 Solidity 编译或 EVM 测试；策略与 Vault 配对及整体 TN 资格仍待独立核实。"],
}
context_path = CASE / "description/assets/fixed/source-context.json"
context = json.loads(context_path.read_text())
hash_updates = 0


def update_context(value):
    global hash_updates
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "sha256" and child == previous_sha:
                value[key] = patched_sha
                hash_updates += 1
            else:
                update_context(child)
    elif isinstance(value, list):
        for child in value:
            update_context(child)


update_context(context)
assert hash_updates == 2
source.write_bytes(patched)
dump(metadata_path, fixed)
dump(context_path, context)
dump(RUN / "applied.json", {"case_id": CID, "previous_source_sha256": previous_sha, "source_sha256": patched_sha, "upstream_source_sha256": hashlib.sha256(upstream).hexdigest(), "local_patch": True, "source_delta": "one require in setConverter before allowedConverters and state write", "neutral_context_hash_updates": hash_updates, "tn_eligibility": "inconclusive"})
print(json.dumps(json.loads((RUN / "applied.json").read_text()), ensure_ascii=False))
