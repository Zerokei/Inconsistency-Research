"""Verify the frozen Meta Pool compilation evidence without network access."""

import gzip
from hashlib import sha256
from json import loads
from subprocess import check_output

from catalog import CAT, HERE, incident_identity, read


ROOT = HERE.parents[1]
REVIEW = HERE / "reviews/meta-pool-provenance-final.json"


def check(actual, expected, evidence):
    if actual != expected:
        raise ValueError(f"{evidence} 不一致")


def checked_json(path, expected_sha256, *, compressed=False):
    raw = path.read_bytes()
    if compressed:
        raw = gzip.decompress(raw)
    check(sha256(raw).hexdigest(), expected_sha256, f"{path.name} 的 SHA-256")
    return loads(raw)


def verify(review_path=REVIEW):
    review = read(review_path)
    dossier_ref = review["dossier"]
    dossier = checked_json(ROOT / dossier_ref["path"], dossier_ref["sha256"])
    admission = review["admission"]
    receipt = checked_json(ROOT / admission["receipt_path"], admission["receipt_sha256"])
    decision = checked_json(ROOT / admission["decision_path"], admission["decision_sha256"])
    snapshot = review["registry_snapshot"]
    registry = checked_json(ROOT / snapshot["path"], snapshot["sha256"], compressed=True)
    check(registry["registry_version"], review["registry_version"], "登记库版本")
    check(receipt["registry_after"], admission["registry_version"], "准入版本")
    check(receipt["decision"], admission["decision_path"], "准入决定路径")
    check(receipt["decision_sha256"], admission["decision_sha256"], "准入决定指纹")
    check(receipt["case_id"], review["case_id"], "准入案例")
    for field in ("case_id", "finding_id", "source_id", "catalog_identity"):
        check(decision[field], review[field], f"准入决定的 {field}")
        check(dossier[field], review[field], f"冻结案卷的 {field}")
    for field in ("assets", "deployment", "historical_version", "report"):
        check(dossier[field], decision[field], f"冻结案卷与准入决定的 {field}")
    incident = next(row for row in read(CAT / "dhl-incidents.json") if row["id"] == review["source_id"])
    check(incident_identity(incident), review["catalog_identity"], "事件目录身份")

    attribution = review["version_attribution"]
    version = dossier["historical_version"]
    for field in ("implementation", "source_url", "history_url", "version_recorded_at_block",
                  "version_reaffirmed_at_block", "replaced_at_block", "incident_interval_utc"):
        check(attribution[field], version[field], f"事发版本归属的 {field}")
    check(attribution["proxy"], dossier["deployment"]["address"], "历史代理")
    check(attribution["report_url"], dossier["report"], "项目复盘引用")

    archive = review["compiler_metadata"]
    record = checked_json(HERE / archive["archive"], archive["sha256"], compressed=True)
    metadata = record["metadata"]
    check(record["chainId"], archive["chain_id"], "编译档案的链身份")
    check(archive["chain_id"], "1", "Ethereum 主网 ID")
    check(record["address"].lower(), archive["implementation"], "编译档案的实现")
    check(archive["implementation"], version["implementation"], "案卷登记的实现")
    for remote, local in (("matchId", "match_id"), ("verifiedAt", "verified_at"),
                          ("match", "match"), ("creationMatch", "creation_match"),
                          ("runtimeMatch", "runtime_match")):
        check(record[remote], archive[local], f"编译档案的 {remote}")
    for field in ("match", "creation_match", "runtime_match"):
        check(archive[field], "exact_match", field)
    deployment_block = int(record["deployment"]["blockNumber"])
    check(deployment_block, archive["deployment_block"], "实现部署区块")
    blocks = [deployment_block, version["version_recorded_at_block"],
              version["version_reaffirmed_at_block"], version["replaced_at_block"]]
    check(blocks, sorted(set(blocks)), "实现部署与代理记录的区块次序")
    check(metadata["compiler"]["version"], archive["compiler_version"], "编译器版本")
    targets = metadata["settings"]["compilationTarget"]
    check(targets, archive["compilation_target"], "编译目标")
    check(list(targets.values()), [record["compilation"]["name"]], "编译目标声明")
    check(len(metadata["sources"]), archive["compiler_input_count"], "编译输入数")

    case = next(item for item in registry["cases"] if item["case_id"] == review["case_id"])
    registered = {entry["path"]: entry["sha256"] for entry in case["source_files"]}
    dossier_hashes = {asset["upstream_path"]: asset["sha256"] for asset in dossier["assets"]
                      if asset["kind"] == "production"}
    inputs = review["checked_inputs"]
    check(sorted(entry["path"] for entry in inputs), sorted(registered), "入库文件清单")
    check(sorted(entry["compiler_input_path"] for entry in inputs), sorted(dossier_hashes), "入库编译输入清单")
    check(targets.keys() <= dossier_hashes.keys(), True, "编译目标已登记")
    for entry in inputs:
        path = entry["path"]
        compiler_path = entry["compiler_input_path"]
        raw = (ROOT / path).read_bytes()
        check(path, f"datasets/test_cases/{review['case_id']}/buggy/{compiler_path}", "入库路径与编译输入路径")
        check(entry["sha256"], registered[path], f"{path} 的登记指纹")
        check(entry["sha256"], dossier_hashes[compiler_path], f"{path} 的案卷指纹")
        check(sha256(raw).hexdigest(), entry["sha256"], f"{path} 的 SHA-256")
        check(entry["compiler_keccak256"], metadata["sources"][compiler_path]["keccak256"], f"{path} 的编译指纹")
        keccak = check_output(["openssl", "dgst", "-keccak-256", "-binary"], input=raw)
        check("0x" + keccak.hex(), entry["compiler_keccak256"], f"{path} 的 Keccak-256")
    return len(inputs)


if __name__ == "__main__":
    try:
        checked = verify()
    except ValueError as error:
        raise SystemExit(f"Meta Pool 档案核验失败：{error}") from error
    print(f"Meta Pool 档案与准入记录一致，已核对 {checked} 份入库编译输入。")
