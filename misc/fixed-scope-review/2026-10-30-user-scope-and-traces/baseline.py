"""Capture the current dataset before applying the user's clarified review scope."""

from pathlib import Path
import hashlib
import json
import shutil

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[2]
CASES = [
    "connext-h1",
    "dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report",
    "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report",
    "dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report",
    "rabbithole-h1",
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(base):
    return {
        str(p.relative_to(ROOT)): {"sha256": sha(p), "bytes": p.stat().st_size}
        for p in sorted(base.rglob("*")) if p.is_file()
    }


if __name__ == "__main__":
    target = RUN / "baseline.json"
    if target.exists():
        raise SystemExit("Baseline already captured")
    data = {
        "schema_version": 1,
        "date": "2026-10-30",
        "manifest_sha256": sha(ROOT / "datasets/manifest.json"),
        "datasets": inventory(ROOT / "datasets"),
        "frozen_runs": {
            folder: inventory(ROOT / folder) for folder in [
                "misc/fixed-review/2026-10-29",
                "misc/fixed-withdrawal/2026-10-30-three-unconfirmed",
                "misc/fixed-context-supplement/2026-10-30-seven-cases",
            ]
        },
    }
    for rel in ["datasets/manifest.json", "datasets/ac_categories.json"]:
        destination = RUN / "before" / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, destination)
    for cid in CASES:
        rel = Path("datasets/test_cases") / cid
        shutil.copytree(ROOT / rel, RUN / "before" / rel)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    protocol = {
        "scope": "用户明确边界后的当前 fixed 授权复核；补充 GYM/Astrid 交易证据。",
        "parent_manifest_sha256": data["manifest_sha256"],
        "user_assumptions": {
            "connext-h1": "生产客户端默认行为合理；只审计智能合约代码，不要求生产客户端代码或部署状态作为通过条件。",
            "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report": "将 fixed 源码视为重新开始的独立项目，采用正常初始化及授权配置；不核验事故后实际如何上链修复。",
            "rabbithole-h1": "将 fixed 源码视为重新开始的独立项目，采用正常初始化及授权配置；不核验事故后实际如何上链修复。",
        },
        "trace_tasks": CASES[1:2] + CASES[3:4],
        "preservation": ["历史封存 run", "buggy 源码及登记", "人工分类", "evaluation_reference", "已登记 fixed 源码字节"],
        "interpretation": "限定范围内未发现额外权限问题，不表示对所有状态或所有信任角色行为作安全保证。",
    }
    (RUN / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"baseline": str(target), "dataset_files": len(data["datasets"]), "frozen_runs": len(data["frozen_runs"])}, ensure_ascii=False))
