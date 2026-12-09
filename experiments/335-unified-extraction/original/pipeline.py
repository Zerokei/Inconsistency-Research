"""Audit source-built IR and keep an anonymous graph separate from its source map."""
from collections import Counter
from itertools import chain
import json
from pathlib import Path
import subprocess

from ..reporting import entry_locations, measures
from .decider import CreditDecider
from .extract import Extractor
from .payees import extract_bindings
from .rule import classify
from .redeemable import evidence as redemption_evidence
from .observers import joined, summaries

FAMILIES = ("C1","C2","E1","E2","E3")


def evaluate(folder, groups, files, selected, cache, live, static, instance=None):
    stages = {k:dict(rows=[],issues=[],decisions=0) for k in selected}
    sources = {s["path"]:s["text"].encode() for s in files}
    decider = CreditDecider(cache,live,static)
    ledger = []
    seen = set()
    for name in groups:
        data = json.loads((folder/name).read_bytes())
        bindings = extract_bindings(data.pop("units"))
        redemptions = redemption_evidence(data,stages["E1"]["issues"]) if "E1" in selected else {}
        observers = summaries(data) if "C2" in selected else {}
        for row in data["rows"]:
            entry = row["entry"]
            key = (entry["host_file"],entry["host"],entry["file"],entry["line"],entry["signature"])
            if key in seen:
                continue
            seen.add(key)
            report = dict(entry=entry,decisions=[],semantic_sites=[],limitations=[])
            ledger.append(report)
            if "error" in row:
                report["limitations"].append(row["error"])
            else:
                ir = row["ir"]
                report["unresolved_ir"] = ir["unknown"]
                if ir["limits"]["truncated"]:
                    report["limitations"].append("IR extraction reached its configured bound")
                model = Extractor(ir,entry,data["state"],bindings,sources,decider)
                model.redemptions = redemptions.get((entry["host_file"],entry["host"]),{})
                try:
                    for family,kind,e,g in chain(model.facts(selected),joined(model,observers,instance or {})):
                        graph = g.export()
                        answer = classify(graph)
                        risk, = answer["risk"]
                        decision = dict(family=family,kind=kind,effect=e["i"],site=e["at"],graph=graph,
                                        values={k[1]:i for k,i in g.ids.items() if k[0]=="v"},
                                        basis_sources=g.provenance,operands=g.operands,**answer)
                        if kind=="redeemable debit":
                            decision["redemption_evidence"] = model.redemptions[e["slot"]["id"]]
                        report["decisions"].append(decision)
                        stages[family]["decisions"] += 1
                        if risk:
                            stages[family]["rows"].append(dict(path=entry["file"],line=entry["line"],
                                contract=entry["host"],entry=entry["signature"],effect=e["i"],site=e["at"],
                                decision=kind,graph_entry=len(ledger)-1,graph_decision=len(report["decisions"])-1))
                except (KeyError,ValueError,IndexError,TypeError,RecursionError,subprocess.SubprocessError) as exc:
                    report["limitations"].append(str(exc))
                for issue in getattr(model,"link_issues",()):
                    stages["C2"]["issues"].append(f"{entry['host']}.{entry['signature']} · {issue}")
                report["semantic_sites"] = model.semantic_sites
                if any(s["choice"] is None for s in model.semantic_sites) and not static:
                    stages["E3"]["issues"].append(f"{entry['host']}.{entry['signature']} 缺少有效的增记语义回执")
            for issue in report["limitations"]:
                for stage in stages.values():
                    stage["issues"].append(f"{entry['host']}.{entry['signature']} · {issue}")
    return dict(entries=ledger,semantic_requests=list(decider.records.values())), stages


def report_stage(key,stage,coverage,index,title,static,diagnostics):
    items=[]
    for raw in stage["rows"]:
        item=dict(raw,status="graph_risk",answer=None,stages=[],citations=[],review_task_id=None,
                  review_completion={"status":"not_required","remaining":[]})
        item["entry_locations"]=entry_locations(key,item,index)
        items.append(item)
    coverage = [dict(s,mode="unavailable") if s["mode"]!="typed" else s for s in coverage]
    typed = bool(coverage) and all(s["mode"]=="typed" for s in coverage)
    partial = bool(stage["issues"] or not typed or diagnostics)
    return dict(title=title,version="v1 · D/B 327" if key=="E1" else "v1 · D/B 324",status="incomplete" if partial else "static_only" if static else "complete",
                candidates=len(items),adjudicated=0,findings=0,risk_decisions=len(items),decisions=stage["decisions"],
                statuses=Counter(x["status"] for x in items),counts=measures(items),
                frontend_status="typed" if typed else "partial",analysis_status="incomplete" if partial else "complete",
                review_status="not_requested" if static else "graph_evaluated",citation_gaps=0,
                pipeline="typed IR / semantic graph / scope coverage",source_coverage=coverage,issues=stage["issues"],items=items)
