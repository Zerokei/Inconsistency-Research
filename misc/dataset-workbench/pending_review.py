"""Check that pending review cases are physically and logically separate from the benchmark."""
from collections import Counter
from pathlib import Path


def validate(wb, manifest, active):
    registration = manifest.get("pending_review")
    index_path = wb.DATA / "pending_review/manifest.json"
    if registration is None:
        return ["待复核目录缺少清单登记"] if index_path.parent.is_dir() else []
    if registration.get("manifest") != wb.rel(index_path) or not index_path.is_file():
        return ["待复核清单不存在或登记路径不符"]
    try:
        pending = wb.read_json(index_path)
        rows = pending["cases"]
        ids = {r["case_id"] for r in rows}
        roots = Counter(f["scope"] for r in rows for f in r["findings"])
        cases = Counter(scope for r in rows for scope in {f["scope"] for f in r["findings"]})
    except (KeyError, TypeError, ValueError, OSError) as error:
        return [f"待复核清单无效，{error}"]
    actual = {p.name for p in index_path.parent.iterdir() if p.is_dir()}
    errors = []
    if ids != actual or len(ids) != len(rows) or ids.intersection(active):
        errors.append("待复核清单、实际目录与正式登记的案例归属不符")
    if (roots != Counter(window=pending.get("window_roots"), old_window=pending.get("supplement_roots"))
            or cases != Counter(window=pending.get("window_cases"), old_window=pending.get("supplement_cases"))):
        errors.append("待复核根因或案例的分组计数不符")
    for row in rows:
        cid = row["case_id"]
        folder = index_path.parent / cid
        if (Path(cid).name != cid or folder.is_symlink() or not folder.is_dir()
                or wb.rel(folder) != row["directory"]):
            errors.append(f"{cid} 的待复核路径无效")
            continue
        try:
            meta = wb.read_json(folder / "description/case.json")
            ref = wb.read_json(folder / "description" / meta["evaluation_reference"]["details"])
            findings = {cid + "/" + f["id"] for f in ref["findings"]}
            indexed = [f["root_id"] for f in row["findings"]]
            if (meta["case_id"] != cid or len(indexed) != len(set(indexed)) or set(indexed) != findings
                    or any(f["review_status"] != "pending_human_review" for f in row["findings"])):
                errors.append(f"{cid} 的待复核身份或状态不符")
            for source in meta["sources"]:
                path = (folder / "description" / source["path"]).resolve()
                if not path.is_relative_to((folder / "buggy").resolve()) or wb.sha256(path) != source["sha256"]:
                    errors.append(f"{cid} 的待复核源码路径或指纹不符")
        except (KeyError, OSError, ValueError, TypeError) as error:
            errors.append(f"{cid} 待复核材料无效，{error}")
    return errors
