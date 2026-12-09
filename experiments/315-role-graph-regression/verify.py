"""Validate real negative evidence, rebuild the legal controls and check frozen results read-only."""
import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from bench import run
from inputs import BASE, HERE, ROOT, entries, read, require_digest, sha, source_bytes
from supplements import prepare as prepare_supplements

LABEL = {"risk":"误报","no_risk":"真阴性","no_obligation":"未生成扣减义务","unknown":"求解未定","infeasible":"路径不可行"}
SOURCE = lru_cache(maxsize=128)(source_bytes)


def render_and_check():
    controls = read(HERE/"legal-sources.json")
    indexed = {(r["job"],r["profile"],r["host_file"],r["host"],r["signature"]):r for r in controls}
    assert len(indexed) == len(controls)
    before,after = [read(HERE/f"{version}-quick.json") for version in ("313","314")]
    lines = ["# 逐笔合法扣减的证据和两版答复","",
             "每行对应登记场景、执行入口及一次具体权益扣减。源文件链接指向登记版本的压缩原文。相同实现经过不同入口时分别核实该入口实际传入的持有人。完整的 SHA-256、调用点、权限检查与源码行范围见[复核清单](legal-sources.json)。","",
             "| 项目与入口 | 实际扣减 | 源码确认合法的依据 | 313 | 314 |",
             "|---|---|---|---|---|"]
    rendered = {}
    with zipfile.ZipFile(HERE/"ir.zip") as archive:
        for (job,n,_,_),entry,_,profile in entries():
            r = indexed.get((job,n,entry["host_file"],entry["host"],entry["signature"]))
            if r is None:
                continue
            assert r["ir"] == entry["ir"] and entry["codegen"]
            raw = archive.read(entry["ir"])
            assert sha(raw) == entry["ir"]
            effect, = (w for w in json.loads(raw)["effects"] if w["i"] == r["effect_index"])
            assert effect["at"] == r["at"] and effect["slot"]["name"] == r["ledger"] and effect["op"] == "subtract"
            files = {s["path"]:s["sha256"] for s in profile["sources"]}
            assert r["entry_file"] == entry["file"] and r["entry_sha256"] == files[entry["file"]]
            f,line,last,start,end = r["at"]
            digest = files[f]
            assert r["effect_sha256"] == digest
            buf = SOURCE(digest)
            assert buf[:start].count(b"\n")+1 == line and buf[:end-1].count(b"\n")+1 == last
            text = " ".join(buf[start:end].decode().split())
            for ref in r["evidence"]:
                assert files[ref["file"]] == ref["source_sha256"]
                count = len(SOURCE(ref["source_sha256"]).splitlines())
                assert all(0 < a <= b <= count for a,b in ref["lines"])
            key = "/".join((job,r["host"],r["signature"]))
            statuses = [LABEL[a["production"][key]["status"]] for a in (before,after)]
            source = f"../303-scanner-037-full-rescan/sources/{digest[:2]}/{digest}.gz"
            text = text.replace("|","／")
            rendered[key] = (f"| `{r['host']}.{r['signature'].split('(')[0]}` | `{text}` "
                             f"[{Path(f).name} 第 {line} 行]({source}) | {r['reason']} | {' | '.join(statuses)} |")
    assert len(rendered) == len(controls)
    lines.extend(rendered["/".join((r["job"],r["host"],r["signature"]))] for r in controls)
    lines += ["","## 同一份合法合约中的触发对照","",
              "下列八个入口共享一份手写合约，编译器为 0.8.17。额度由持有人按资产、持有人和受托方设置。账户键规则在八处均实际生效。","",
              "| 方法 | 313 | 314 |", "|---|---|---|"]
    for name,current in after["fixture"].items():
        assert current["pair"]
        old = before["fixture"][name]
        lines.append(f"| [{name}](SafeLedger.sol#L{current['line']}) | {LABEL[old['status']]} | {LABEL[current['status']]} |")
    return "\n".join(lines)+"\n"


def verify_run(name,mode,rule,compare_to):
    frozen = read(HERE/name)
    computed = run(mode,rule,parity=True,compare_to=compare_to)
    for k in frozen:
        if k == "metrics":
            names = set(frozen[k])-{"project_seconds","total_seconds"}
            assert all(frozen[k][n] == computed[k][n] for n in names)
        else:
            assert frozen[k] == computed[k], (name,k)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full",action="store_true",help="also re-solve every registered entry")
    p.add_argument("--write-table",action="store_true",help="rebuild the human-readable evidence table")
    args = p.parse_args()
    m = read(HERE/"manifest.json")
    assert sha(gzip.decompress((ROOT/m["registry_snapshot"]).read_bytes())) == m["registry_sha256"]
    table = render_and_check()
    if args.write_table:
        (HERE/"NEGATIVES.md").write_text(table)
    else:
        assert table == (HERE/"NEGATIVES.md").read_text()
        for name,digest in read(HERE/"checkpoint.json")["sha256"].items():
            require_digest(HERE/name,digest)
    with TemporaryDirectory() as temp:
        prepare_supplements(Path(temp))
        for n in ("fixture-ir.json.gz","legacy-inputs.json.gz"):
            assert read(Path(temp)/n) == read(HERE/n), n
    verify_run("313-quick.json","quick","313","313")
    verify_run("314-quick.json","quick","314","313")
    if args.full:
        verify_run("314-all.json","all","314","313")
    print("Verified production source evidence, compiled legal fixtures, historical controls and regression receipts.")
