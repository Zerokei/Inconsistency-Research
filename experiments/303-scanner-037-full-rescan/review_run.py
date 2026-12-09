"""Resolve Scanner's ordinary review stages on the frozen local benchmark, then export confirmed claims for scoring."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
from pathlib import Path
import sys
from threading import Lock

from common import BASE, EX, HERE, OLD, R302, ROOT, atomic, canonical, digest, file_hash, manifest, read, rel, save, verify_scanner
from scanner import review as engine
from scanner.routing_review import request_bytes
sys.path.insert(0,str(EX/"_shared"))
from src.detection.taint_budget import check_request, prepare_request
sys.path.insert(0,str(OLD))
from transport import submit

CACHE = HERE / "receipts"
PRIOR = [R302/"receipts", EX/"299-recovered-candidate-review/receipts", EX/"294-target-candidate-review/receipts",
         BASE/"receipts", OLD/"receipts", OLD/"retry-receipts"]
MISSING = {"missing_receipt","awaiting_receipt","transport_unknown","provider_error","not_sent","missing_credentials","dispatch_paused"}


def freeze_budget():
    jobs = read(HERE/"projects.json")
    profiles = {}
    caps = Counter()
    for job in sorted(jobs):
        index = read(HERE/"runs"/job/"index.json")
        for profile in index["profiles"]:
            p = ROOT/profile["path"]
            assert file_hash(p)==profile["sha256"]
            profiles[rel(p)]=profile["sha256"]
            for det, stage in read(p)["detectors"].items():
                for item in stage["items"]:
                    if item.get("status")=="static_candidate":
                        caps["taint"]+=1
                        if "decision" in item and (det=="A2" or item.get("route")!="taint"):
                            caps["decider"]+=1
    budget=dict(projects=len(jobs), profiles=profiles, maxima_before_wire_deduplication=dict(caps),
                rule="每个正常候选的 Decider 和 Taint 各至多一份唯一请求，先按发送字节查缓存，分流暂缓或证据不足时终止后续阶段。")
    target=HERE/"review-budget.json"
    if target.exists():
        assert read(target)==budget
    else:
        save(target,budget)
    print("冻结阶段上限",dict(caps),"实际缺失请求另按回执统计。",flush=True)


def execute(args):
    verify_scanner()
    plan=manifest()
    jobs=read(HERE/"projects.json")
    ind={k:HERE/"runs"/k/"index.json" for k in jobs}
    if args.live or args.verify:
        budget=read(HERE/"review-budget.json")
        assert all(p.is_file() for p in ind.values()) and len(jobs)==budget["projects"]
    else:
        budget=None
    available={k:read(p) for k,p in ind.items() if p.is_file() and (not args.job or k in args.job)}
    if args.live:
        from dotenv import load_dotenv
        load_dotenv(ROOT/".env")
    histories = read(OLD/"historical-receipts.json") if not args.verify else {}
    history=read(BASE/"historical-judgments.json")
    past={}
    for p in BASE.glob("reviewed-*.json"):
        past.update(read(p))
    original=engine.ask
    guard=Lock()
    locks={}
    stopped=set()
    seen=defaultdict(set)

    def ask(stage,body,cache,online):
        raw=request_bytes(stage,body)
        wire=digest(raw)
        if stage=="taint":
            if prepare_request(raw)!=raw:
                raise RuntimeError("终审预算或请求原文不符")
            check_request(raw,wire)
        elif stage!="decider" or body.get("model")!=engine.DEC_MODEL:
            raise RuntimeError("未知审查阶段")
        with guard:
            lock=locks.setdefault(wire,Lock())
            seen[stage].add(wire)
            if budget and len(seen[stage])>budget["maxima_before_wire_deduplication"][stage]:
                raise RuntimeError("超出冻结请求预算")
        with lock:
            value,info=original(stage,body,cache,False)
            key=info["cache_key"]
            relative=Path(key)/(wire+".json")
            dest=cache/relative
            journal=HERE/"requests"/wire[:2]/(wire+".json")
            if value is not None:
                record=read(journal)
                if record["sha256"]!=file_hash(dest):
                    raise RuntimeError("回执指纹不符 "+wire)
                return value,info
            if args.verify:
                raise RuntimeError("缺少已归档回执 "+wire)
            for directory in PRIOR:
                source=directory/relative
                if engine.cached(source,body,wire) is not None:
                    data=source.read_bytes()
                    atomic(dest,data)
                    save(journal,dict(stage=stage,wire=wire,origin=rel(source),sha256=digest(data)))
                    return original(stage,body,cache,False)
            for name in histories.get(wire,[]):
                source=ROOT/name
                if not source.is_file():
                    continue
                try:
                    path=engine.import_receipt(cache,raw,read(source))
                except (KeyError,TypeError,ValueError):
                    continue
                save(journal,dict(stage=stage,wire=wire,origin=name,sha256=file_hash(path)))
                return original(stage,body,cache,False)
            if not online:
                return None,info
            if journal.exists():
                latest=read(journal).get("transport",{})
                if latest.get("status") not in {"not_sent","missing_credentials"} and latest.get("http_status")!=429:
                    return None,latest
            if any((base/relative).with_suffix(".pending").exists() for base in PRIOR):
                return None,dict(info,status="awaiting_receipt")
            with guard:
                if stage in stopped:
                    return None,dict(info,status="dispatch_paused")
            value,info=submit(stage,body,cache,True)
            save(journal,dict(stage=stage,wire=wire,origin="live",sha256=file_hash(dest) if value is not None else None,transport=info))
            if info.get("http_status") in {401,402,403,404,429} or info.get("status") in {"not_sent","missing_credentials"}:
                with guard:
                    stopped.add(stage)
            return value,info

    def one(data):
        profile,det,n,item,sha=data
        status,trail,answer=engine.review(det,item,CACHE,args.live)
        # Runtime provenance is in the per-wire journal. Normalize only cache versus fresh transport metadata.
        fields=("stage","request_sha256","cache_key","model","max_output_tokens","reasoning","choice","gate","reason")
        stages=[{k:s[k] for k in fields if k in s} for s in trail]
        row=dict(profile=profile,detector=det,index=n,status=status,stages=stages)
        if answer is not None:
            row["answer"]=answer
        if status!="confirmed":
            return row,None
        sig=digest(canonical([det,item["review_task_id"],sha,item["contract"],item["entry"],item["line"],answer]))
        row["alert"]=sig
        alert=dict(id=sig,detector=det,contract=item["contract"],entry=item["entry"],line=item["line"],
                   path=item["path"],source_sha256=sha,task_id=item["review_task_id"],answer=answer)
        return row,alert

    def project(job,queue):
        records=[]
        alerts={}
        for i,p in enumerate(available[job]["profiles"],1):
            path=ROOT/p["path"]
            if file_hash(path)!=p["sha256"] or (budget and budget["profiles"][p["path"]]!=p["sha256"]):
                raise RuntimeError("静态回执已变化 "+job)
            report=read(path)
            assert report["version"]==plan["scanner"] and report["implementation_sha256"]==plan["implementation"]
            sources={s["path"]:s["sha256"] for s in report["sources"]}
            tasks=((i,det,n,item,sources[item["path"]]) for det,data in report["detectors"].items() for n,item in enumerate(data["items"]))
            for row,alert in queue.map(one,tasks):
                records.append(row)
                if alert is None:
                    continue
                aid=alert["id"]
                if aid not in alerts:
                    known={}
                    for case in jobs[job]["cases"]:
                        decision=past.get(digest(canonical([case,aid])),history.get(case,{}).get(aid))
                        if decision is not None:
                            known[case]=decision
                    alerts[aid]=dict(**alert,historical_matches=known,locations=[])
                alerts[aid]["locations"].append([i,row["index"]])
        rows=dict(job=job,items=records)
        adjudication_input=dict(job=job,cases=jobs[job]["cases"],alerts=list(alerts.values()))
        dest=HERE/("outcomes" if args.live or args.verify else "probe")/(job+".json.gz")
        packet=HERE/"alerts"/(job+".json")
        if args.verify:
            assert rows==read(dest) and adjudication_input==read(packet),job
        else:
            save(dest,rows)
            save(packet,adjudication_input)
        return Counter(r["status"] for r in records)

    engine.ask=ask
    counts=Counter()
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as queue, ThreadPoolExecutor(max_workers=6) as scopes:
            futures={scopes.submit(project,k,queue):k for k in available}
            for i,task in enumerate(as_completed(futures),1):
                counts.update(task.result())
                if i%20==0 or i==len(available):
                    print(f"{i}/{len(available)} projects, {counts['confirmed']} confirmed rows, {sum(counts[s] for s in MISSING)} without receipt",flush=True)
    finally:
        engine.ask=original
    stats=dict(projects=len(available), statuses=dict(counts), unique_requests={s:len(w) for s,w in seen.items()}, paused_stages=sorted(stopped))
    if not args.verify:
        save(HERE/("review-status.json" if args.live else "probe-status.json"),stats)
    print(stats,flush=True)
    return bool((args.live or args.verify) and sum(counts[s] for s in MISSING))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument("--freeze",action="store_true")
    mode.add_argument("--live",action="store_true")
    mode.add_argument("--verify",action="store_true")
    cli.add_argument("--job",action="append",help="仅在只读缓存盘点阶段选择场景")
    cli.add_argument("--workers",type=int,default=12)
    opts=cli.parse_args()
    if opts.freeze:
        freeze_budget()
    else:
        if opts.job and (opts.live or opts.verify):
            cli.error("正式审查和核验使用完整清单")
        if (HERE/"scores.json").exists() and not opts.verify:
            cli.error("本轮计分已冻结，使用 --verify")
        with (HERE/"manifest.json").open("rb") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raise SystemExit(int(execute(opts)))
