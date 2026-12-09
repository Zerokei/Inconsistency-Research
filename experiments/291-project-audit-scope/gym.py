"""Compare the separate and joint historical source scopes using one Scanner version."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from projects import HERE, ROOT, digest, inventory, read, save, scan


def compare(folder):
    project = "GYM Network"
    jobs = sorted(inventory()[project]["project"], key=lambda j: j["id"])
    runs = []
    for label, members in [(j["id"].split(".")[-1], [j]) for j in jobs] + [("joint", jobs)]:
        folder_name = folder / label
        reports = scan(project, "project", members, folder_name)
        runs.append((label, folder_name, reports))
    # Read the evaluation anchor only after every Scanner process has exited.
    manifest = read(HERE / "manifest.json")
    anchor = ROOT / manifest["evaluation_anchor"]
    assert digest(anchor.read_bytes()) == manifest["evaluation_anchor_sha256"]
    target = read(anchor)["roots"]["13"]["target"]
    return [summarize(label, directory, reports, target) for label, directory, reports in runs]


def summarize(label, directory, reports, target):
    origin = read(directory / "deployment-origins.json")
    arms = []
    for report in reports:
        assert report["version"] == read(HERE / "manifest.json")["scanner_version"]
        assert report["implementation_sha256"] == read(HERE / "manifest.json")["implementation_sha256"]
        a2 = report["detectors"]["A2"]
        hits = [dict(path=row["path"], line=row["line"], status=row["status"],
                     resolution=sorted({e["resolution"] for e in row["evidence"]["edges"]}))
                for row in a2["items"] if row["contract"] == target["host"]
                and row["entry"].split("(")[0] in target["entries"]]
        arms.append(dict(compiler=report["compiler"], config_sha256=report["config_sha256"],
                         implementation_sha256=report["implementation_sha256"],
                         detectors=list(report["detectors"]), diagnostics=len(report["diagnostics"]),
                         a2_status=a2["status"], a2_issues=a2["issues"], a2_candidates=len(a2["items"]),
                         matched=hits))
    return dict(scope=label, sources=origin["production"], dependencies=origin["dependencies"],
                scope_sha256=origin["scope_sha256"], profiles=arms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="将新结果写入尚不存在的文件")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        result = compare(Path(directory))
    if args.output:
        save(args.output, result)
    elif result != read(HERE / "gym.json"):
        raise SystemExit("当前结果与冻结的对照不一致")
    for arm in result:
        print(arm["scope"], [len(p["matched"]) for p in arm["profiles"]])
