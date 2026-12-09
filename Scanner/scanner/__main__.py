import argparse
from collections import Counter
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from .authorization import pipeline as authorization
import sys

from .source import auxiliary_source, canonical, components, digest, import_graph, load_audit_scope, read_project
from .review import TAINT_MAX_OUTPUT_TOKENS, atomic, import_receipt, load, model_settings, review
from .evidence import SourceIndex, citations
from .reporting import FINAL, completion, entry_locations, frontend_status, measures, render_report, task_id
from .fixture import apply as bind_fixture
from .instance_state import legacy_lookup_state, load_state, unique_object
from .downstream import attach_downstream
from .handoff import attach
from .forward import group_candidates, paths

HERE=Path(__file__).resolve().parent
CATALOG={r["id"]:r for r in json.loads((HERE/"catalog.json").read_text())}
OPTIONAL_DETECTORS={"T4":{"id":"T4","title":"协议控制面与配置写入"}}
RELATION_FRONTEND={"A1","A2","A3","D1"}


def file_coverage(key, sources, frontend):
    modes = {row["path"]:row for row in frontend or []}
    coverage = []
    for source in sources:
        data = modes.get(source["path"], {})
        mode = data.get("mode", "unavailable")
        if mode == "legacy_ast":
            mode = "unavailable"
        if mode == "syntax" and key not in {"A2","A3","B2","C2","D1"}:
            mode = "unavailable"
        coverage.append({"path":source["path"],"role":source["role"],"available_mode":data.get("mode","unavailable"),
                         "mode":mode,"version":data.get("version")})
    return coverage


def select_detectors(value):
    ids=list(CATALOG) if value is None else list(dict.fromkeys(k.strip().upper() for k in value.split(",")))
    valid=CATALOG.keys()|OPTIONAL_DETECTORS.keys()
    if set(ids)-valid: raise ValueError("未知 Detector "+",".join(sorted(set(ids)-valid)))
    return ids


@contextmanager
def run_folder(path):
    path.mkdir(parents=True, exist_ok=True)
    marker = path / ".scanner-running"
    try:
        marker.touch(exist_ok=False)
    except FileExistsError as exc:
        raise ValueError("该输出目录已有运行，请选择新的输出目录") from exc
    try:
        if any(item != marker for item in path.iterdir()):
            raise ValueError("输出目录已有内容，请使用新的运行目录")
        yield path
    finally:
        marker.unlink(missing_ok=True)


def scan(args):
    ids=select_detectors(args.detectors)
    audit_scope = load_audit_scope(args.audit_scope) if args.audit_scope else None
    root,files,settings,config_hash=read_project(args.project,args.config,audit_scope)
    if audit_scope:
        selection = {"kind": "audit_scope", **audit_scope}
    elif any(f["contracts"] is not None for f in files):
        selection = {"kind": "contract_selection"}
    else:
        selection = {"kind": "source_paths" if args.config or Path(args.project).is_file() else "discovery"}
    fixture_bytes = [Path(p).read_bytes() for p in args.audit_fixture]
    fixtures = [json.loads(raw, object_pairs_hook=unique_object) for raw in fixture_bytes]
    state = None
    if getattr(args, "instance_state", None):
        if args.replay_frozen:
            raise ValueError("冻结回放应使用冻结的输入；新实例场景请单独运行")
        state = prepare_state(args, root, files, settings)
    with run_folder(Path(args.output).resolve()) as output:
        return run_scan(args, ids, root, files, settings, config_hash, fixtures, output, selection, state,
                        fixture_hashes=[digest(raw) for raw in fixture_bytes])


def prepare_state(args, root, files, settings):
    compiler = str(Path(args.solc_js).resolve(strict=True)) if args.solc_js else None
    fallback = [str(Path(p).resolve(strict=True)) for p in args.pair_solc_js]
    return load_state(args.instance_state, root, files, settings, compiler, fallback)


def read_state(args):
    scope = load_audit_scope(args.audit_scope) if args.audit_scope else None
    root, files, settings, _ = read_project(args.project, args.config, scope)
    state = prepare_state(args, root, files, settings)
    result = state.describe()
    if args.queries:
        queries = json.loads(Path(args.queries).read_bytes())
        if not isinstance(queries, list):
            raise ValueError("实例查询文件需要 JSON 列表")
        result["reads"] = [state.read(**query) for query in queries]
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_scan(args, ids, root, files, settings, config_hash, fixtures, output, selection, state=None, *, fixture_hashes=()):
    cache = Path(args.cache) if args.cache else output / "receipts" if args.live else None
    forwarded={}
    if "C1" in ids and args.replay_frozen:
        try: forwarded["paths"]=paths(files,args.scope_id)
        except (ValueError,KeyError,TypeError,IndexError,RuntimeError) as exc: forwarded["error"]=str(exc)
    graph = import_graph(files,settings)
    payload=dict(sources=files, settings=settings, components=components(files,settings,graph),
                 imports={path:sorted(edges) for path,edges in graph.items()},
                 compiler=str(Path(args.solc_js).resolve(strict=True)) if args.solc_js else None,
                 detectors=ids,forward=forwarded,python=sys.executable,pair_scope_id=args.scope_id,replay_frozen=args.replay_frozen,
                 pair_compilers=[str(Path(p).resolve(strict=True)) for p in args.pair_solc_js])
    if state:
        payload["instance_contexts"] = state.entry_contexts()
    if "B3" in ids and selection["kind"] == "audit_scope" and state is None:
        payload["b3_audit_config_sha256"] = config_hash
    if not args.replay_frozen and {"A1","C1"}.intersection(ids):
        payload["evidence_sources"] = [f["path"] for f in files if not auxiliary_source(Path(f["path"]))]
        if state:
            payload["downstream_states"] = [state.downstream_bindings()]
        if "C1" in ids and fixtures:
            payload["lookup_states"] = [legacy_lookup_state(f, sha, files, settings, payload["compiler"],
                                         payload["pair_compilers"]).downstream_bindings()
                                        for f, sha in zip(fixtures, fixture_hashes, strict=True)]
    graph_ids = [] if args.replay_frozen else [k for k in ids if k in authorization.FAMILIES]
    semantic_first = getattr(args, "semantic_first", False) or bool(graph_ids and not args.static_only)
    if semantic_first and not graph_ids:
        raise ValueError("--semantic-first 需要启用至少一个授权图 Detector")
    with TemporaryDirectory(prefix="scanner-roles-") as graph_dir:
        payload.update(graph_families=graph_ids,graph_dir=graph_dir)
        process=subprocess.run(["node","--max-old-space-size=4096",str(HERE/"engine.cjs")],
                               input=json.dumps(payload),capture_output=True,text=True)
        if process.returncode:
            errors=process.stderr.strip().splitlines()
            reason=next((s for s in errors if "Error:" in s), errors[-1] if errors else f"exit {process.returncode}")
            result={"compiler":None,"diagnostics":[{"files":[f["path"] for f in files],"errors":[reason]}],
                    "compiled":[],"results":{d:{"rows":[],"issues":[reason]} for d in ids}}
        else: result=json.loads(process.stdout)
        if graph_ids:
            graphs, graph_stages = authorization.evaluate(Path(graph_dir),result.get("graph_groups",[]),files,
                graph_ids,cache,args.live,args.static_only,state.downstream_bindings() if state else None,
                **({"semantic_first": True} if semantic_first else {}))
            atomic(output/"authorization-graphs.json",canonical(graphs))
    report=dict(schema="scanner-run/v2",version="1.0.0.dev28" if graph_ids else "0.3.10",config_sha256=config_hash,compiler=result["compiler"],
                implementation_sha256=digest(canonical({p.relative_to(HERE).as_posix():digest(p.read_bytes())
                    for p in HERE.rglob("*") if p.is_file() and p.suffix in {".py",".cjs",".json",".txt"}})),
                source_root=str(root),scope_id=args.scope_id,fixture_sha256=[digest(canonical(f)) for f in fixtures],sources=[{k:f[k] for k in ("path","role","sha256")} for f in files],
                compiled=result["compiled"],relation_frontend=result.get("pair_frontend"),
                primary_frontend=result.get("primary_frontend",[]),diagnostics=result["diagnostics"],detectors={})
    report["run_config"] = dict(detectors=ids,mode="static_only" if args.static_only else "live" if args.live else "offline",
                                taint_budget_policy="frozen" if args.replay_frozen else "unified",
                                taint_max_output_tokens=None if args.replay_frozen else TAINT_MAX_OUTPUT_TOKENS,
                                models=model_settings([k for k in ids if k not in graph_ids],args.replay_frozen),
                                solver_limits={k:v for k,v in load("solver-limits.json").items() if k in ids},
                                settings=settings, scope_id=args.scope_id, source_selection=selection, input_config_sha256=config_hash,
                                compiler=result["compiler"], relation_frontend=report["relation_frontend"],
                                fixture_sha256=report["fixture_sha256"])
    if graph_ids:
        report["run_config"]["authorization_graph"] = {"families":graph_ids,"graphs":"authorization-graphs.json",
            "schema":authorization.SCHEMA,"source_facts":"entry-operations/v1","semantic_decider":"credit/write-317","static_only":args.static_only}
        from .review import DEC_MODEL, DEC_VERSION
        from .authorization.decider import DIFFERENCE
        if semantic_first:
            from .authorization.semantic_front import QUESTIONS
            report["run_config"]["authorization_graph"].update(semantic_decider="source-proposals/v3",
                proposal_questions_sha256=digest(canonical(QUESTIONS)))
        report["run_config"]["models"]["decider"] = dict(model=DEC_MODEL,response_model=DEC_VERSION)
        report["run_config"]["authorization_graph"]["snapshot_difference_sha256"] = digest(canonical(DIFFERENCE))
    if "A2" in ids:
        report["run_config"]["a2_evidence_policy"] = "frozen_post_decider" if args.replay_frozen else "before_decider"
    if not args.replay_frozen and {"A1","C1"}.intersection(ids):
        report["run_config"]["downstream_evidence_policy"] = "callsite_before_review/v1"
        if fixture_hashes:
            report["run_config"]["fixture_source_sha256"] = list(fixture_hashes)
    if state:
        report["instance_state"] = state.describe()
        report["run_config"]["instance_state_sha256"] = state.sha256
    report["run_config_sha256"] = digest(canonical(report["run_config"]))
    source_map={s["path"]:s for s in files}
    index=SourceIndex(files)
    for key in ids:
        stage=result["results"][key]
        if key in graph_ids:
            gs=graph_stages[key]
            gs["issues"].extend(stage["issues"])
            report["detectors"][key]=authorization.report_stage(key,gs,file_coverage(key,files,report["primary_frontend"]),
                index,(CATALOG.get(key) or OPTIONAL_DETECTORS[key])["title"],args.static_only,result["diagnostics"])
            continue
        items=[]
        rows=group_candidates(stage["rows"]) if key=="C1" else stage["rows"]
        for raw in rows:
            try:
                if not attach(key,raw,source_map,result.get("functions",{}),result["compiler"]): continue
                if not args.replay_frozen:
                    attach_downstream(raw, source_map)
                if raw.get("instance_state"):
                    for name in ("decision", "task"):
                        if isinstance(raw.get(name), dict):
                            raw[name]["instance_state"] = raw["instance_state"]
                if args.replay_frozen and key=="C1" and fixtures and raw.get("task"):
                    raw["instance_context"]=[]
                    for fixture in fixtures:
                        built,outcome=bind_fixture(raw["task"],files,fixture,payload["compiler"])
                        raw["instance_context"].append(outcome)
                        if outcome["status"]=="resolved":
                            raw["task"]=built
                            break
            except (ValueError,TypeError,KeyError,IndexError) as exc:
                raw.pop("ir",None)
                raw["disposition"]="incomplete_task_context"
                raw["context_error"]=str(exc)
                stage["issues"].append(f"{raw['contract']}.{raw['entry']} 证据包构建失败。{exc}")
            status,trail,answer=review(key,raw,cache,args.live,replay_frozen=args.replay_frozen,static_only=args.static_only)
            item=dict(raw,status=status,stages=trail,answer=answer)
            item["entry_locations"]=entry_locations(key,item,index)
            item["review_task_id"]=task_id(key,item)
            item["review_completion"]=completion(key,item)
            item["citations"]=citations(key,item,index)
            if key=="C1":
                item["unresolved_paths"]=[p["id"] for p in item["evidence"]["paths"] if p["proof"]["status"]=="unknown"]
            items.append(item)
        counts=Counter(r["status"] for r in items)
        unresolved=sum(v for k,v in counts.items() if k not in FINAL)
        frontend=report["relation_frontend"] if key in RELATION_FRONTEND else report["primary_frontend"]
        coverage=file_coverage(key, files, frontend)
        source_status=frontend_status(coverage)
        analysis_partial=(source_status!="typed" or bool(stage["issues"])
                          or any(item.get("unresolved_paths") or not item["entry_locations"] for item in items)
                          or any(s.startswith(("incomplete","unresolved_")) for s in counts)
                          or bool(result["diagnostics"] and (key not in RELATION_FRONTEND or not frontend)))
        counts_by_unit=measures(items)
        review_status=("not_requested" if args.static_only else "incomplete" if
                       (unresolved or counts_by_unit["unfinished_review_tasks"]) else
                       "complete" if any(item["answer"] for item in items) else "not_required")
        citation_gaps=sum(c["resolution"]!="resolved" for item in items for c in item["citations"])
        detector_status=("incomplete" if analysis_partial or review_status=="incomplete" or citation_gaps else
               "static_only" if args.static_only else "complete")
        report["detectors"][key]=dict(title=CATALOG[key]["title"],version=CATALOG[key]["version"],status=detector_status,candidates=len(items),
              adjudicated=counts["confirmed"]+counts["excluded"],findings=counts["confirmed"],statuses=counts,
              counts=counts_by_unit,frontend_status=source_status,analysis_status="incomplete" if analysis_partial else "complete",
              review_status=review_status,citation_gaps=citation_gaps,
              pipeline=CATALOG[key]["stages"],source_coverage=coverage,issues=stage["issues"],items=items)
        for field in ("branches", "checks"):
            if field in stage:
                report["detectors"][key][field]=stage[field]
    total=measures(item for r in report["detectors"].values() for item in r["items"])
    report["counts"]=total
    atomic(output/"report.json", json.dumps(report,indent=2,ensure_ascii=False).encode()+b"\n")
    atomic(output/"report.md", render_report(report, output).encode())
    print(output/"report.md")
    return 2 if any(r["status"]=="incomplete" for r in report["detectors"].values()) else 0


def main():
    p=argparse.ArgumentParser(prog="scanner",description="本地 Solidity 授权约束审计")
    commands=p.add_subparsers(dest="command",required=True)
    commands.add_parser("list",help="列举定稿 Detector 与阶段")
    s=commands.add_parser("scan",help="审计一个本地项目或 Solidity 文件")
    s.add_argument("project"); s.add_argument("--detectors"); s.add_argument("--output",required=True)
    modes=s.add_mutually_exclusive_group()
    modes.add_argument("--static-only",action="store_true"); modes.add_argument("--live",action="store_true",help="将本次证据包发送至定稿模型")
    modes.add_argument("--replay-frozen",action="store_true",help="按 Detector 选版的原始预算离线复核回执")
    s.add_argument("--scope-id","--pair-scope-id",help="项目命名空间，用于复现同一份中性任务标识")
    s.add_argument("--fallback-solc-js","--pair-solc-js",dest="pair_solc_js",action="append",default=[],help="关系和鉴权检查可选的本地编译器模块，可重复")
    contexts=s.add_mutually_exclusive_group()
    contexts.add_argument("--audit-fixture",action="append",default=[],help="C1 历史本地 fixture，可重复")
    contexts.add_argument("--instance-state",help="带来源、实例及阶段的部分状态 JSON")
    s.add_argument("--audit-scope",help="审计范围文件，每行一个相对项目根的 Solidity 文件或生产目录")
    s.add_argument("--semantic-first", action="store_true", help="使用五族普通扫描默认的写入和守卫语义前端")
    s.add_argument("--config"); s.add_argument("--cache"); s.add_argument("--solc-js",help="本地安装的 solc-js 模块路径")
    state=commands.add_parser("state",help="核验本地实例配置并对该阶段的部分状态做只读查询")
    state.add_argument("project")
    state.add_argument("--instance-state",required=True)
    state.add_argument("--queries",help="包含 instance、kind、member 和可选 arguments 的 JSON 列表")
    state.add_argument("--audit-scope"); state.add_argument("--config"); state.add_argument("--solc-js")
    state.add_argument("--fallback-solc-js",dest="pair_solc_js",action="append",default=[])
    deploy=commands.add_parser("deployment-scope",help="从历史验证构建解析构造阶段创建的生产合约，生成共用审计清单")
    deploy.add_argument("project")
    for name in ("audit-scope","output"): deploy.add_argument("--"+name,required=True)
    deploy.add_argument("--config"); deploy.add_argument("--solc-js")
    project=commands.add_parser("project-scope",help="从同一项目场景的已核验构建生成共同审计范围")
    project.add_argument("manifest",type=Path)
    project.add_argument("--output",type=Path,required=True)
    i=commands.add_parser("import-receipt",help="按原始请求指纹导入历史回执")
    for k in ("cache","request","receipt"): i.add_argument("--"+k,required=True)
    args=p.parse_args()
    try:
        if args.command=="list":
            for key,r in CATALOG.items():
                details = "v1 D/B · 类型 IR / 语义抽取 / 授权图求解" if key in authorization.FAMILIES else r["version"]+" · "+r["stages"]
                print(f"{key}  {r['title']}  [{details}]")
        elif args.command=="import-receipt":
            print(import_receipt(Path(args.cache),Path(args.request).read_bytes(),json.loads(Path(args.receipt).read_bytes())))
        elif args.command=="deployment-scope":
            from .deployment_scope import prepare
            with run_folder(Path(args.output).resolve()) as folder: prepare(args,folder)
        elif args.command=="project-scope":
            from .project_scope import prepare
            result = prepare(args.manifest,args.output)
            print(f"{len(result['builds'])} 个构建，{len(result['production'])} 份生产源码。{args.output / 'scope.txt'}")
        elif args.command=="state":
            read_state(args)
        else: return scan(args)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(2,f"Scanner 无法完成运行。{exc}\n")
    return 0


if __name__=="__main__":
    sys.exit(main())
