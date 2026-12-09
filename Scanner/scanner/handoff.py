from pathlib import Path

from . import economic_credit, identity, identity_prompt
from .economy.bindings import obligation
from .economy.debit import queue, authorize
from .economy.detect import Detector, anchor
from .economy.documents import attach_declarations, document
from .economy.order import select
from .review import load

CONFIG=Path(__file__).parent/"config"


def attach(key, row, sources, functions, compiler):
    if key=="C2":
        task=row["task"]
        task.update(question="谁能决定外部合约的地址？协议是否把这个地址当作具备特定资格的主体，并让它影响受保护的资产、资格或状态？检查该次效果的身份依据、有效授权或独立约束。",
                    parameters=identity.group_parameters(row["evidence"]["relations"]))
        row["task"]={k:task[k] for k in ("question","entry","parameters","documents")}
        if task.get("modifier_context"):
            row["task"]["modifier_context"]=task["modifier_context"]
        row["instructions"]=identity_prompt.render(load("C2.json")["instructions"],row["task"])
    if key=="E3":
        e=row["evidence"]
        packet=economic_credit.task(e,e["fragments"],list(e["fragments"]),e["compatible"],
                                    {s["sha256"][:12]:s["text"].splitlines() for s in sources.values()})
        attach_declarations(packet,sources,functions,compiler)
        row["task"]=packet
    if key not in ("E1","E2"): return True
    ir=row.pop("ir")
    source=sources[row["path"]]
    h=source["sha256"]
    status=queue(ir) if key=="E1" else select(ir,compiler)
    candidates=status["candidates"]
    if not candidates: return False
    row["evidence"]=status
    lines={h:set()}
    def capture(site, full=False):
        selected=lines.setdefault(site["source_sha256"],set())
        selected.update(range(site["start_line"],site["end_line"]+1) if full else [site["start_line"]])
    if key=="E1":
        decisions=authorize(ir,status)
        assessment={"alert":"potential_unauthorized_debit","supported":"authorization_evidence","review":"needs_review"}
        by_id={r["effect"]:r for r in decisions["judgments"]}
        enriched=[]
        for c in candidates:
            judgment=by_id[c["effect"]]
            enriched.append(dict(c,static_hint=dict(assessment=assessment[judgment["status"]],
                              reason=judgment["reason"],evidence=judgment["evidence"])))
            capture(c["source"])
            for a in [c["ledger"]["source"],*judgment["evidence"]]:
                capture(a,full=True)
        candidates=enriched
        limits={k:status[k] for k in ("truncated","unresolved")}
    else:
        det=Detector(ir)
        for c in candidates:
            e=det.effects[c["effect"]]
            facts=[c["source"],*c["static_hint"]["evidence"]]
            facts.extend(anchor(det.frames[f]) for f in e["path"])
            facts.extend(anchor(det.conditions[g]) for g in det.guards(e["conditions"]))
            # The previous adapter attached a separate proof for helper-mediated encoding.
            # Inline encodings are already captured by the candidate's typed effect span.
            if "dispatch_frame" in e and det.frames[e["dispatch_frame"]]["kind"]!="low_level":
                proof={k:anchor({"evidence":e[k]}) for k in ("encoding_evidence","selector_evidence","token_family_evidence","evidence")}
                c["payment_encoding"]=dict(selector=e["selector"],family_basis=e["token_family_basis"],proof=proof)
                for a in proof.values():
                    capture(a,full=True)
            for a in facts:
                capture(a)
            for check in c["signer_checks"]:
                for site in (check["check"],check["recovery"]):
                    if site["source_sha256"]!=h:
                        capture(site,full=True)
        limits=status["analysis_limits"]
    by_hash={s["sha256"]:s for s in sources.values()}
    if set(lines)-by_hash.keys() or set(lines)-functions.keys():
        raise ValueError("经济效果引用的源码或编译声明不在本次范围中")
    obs=dict(entry=[h[:10],row["line"],row["entry"]],related_lines=[[sha[:10],n] for sha,ns in lines.items() for n in sorted(ns)],
             candidates=candidates,analysis_limits=limits)
    packet=dict(question=(CONFIG/"economy-question.txt").read_text().strip(),
                obligations=[obligation(c) for c in candidates],observations=obs,
                documents=[document(by_hash[sha]["text"].encode(),sha,functions[sha]["segments"],
                                    ns | ({row["line"]} if sha==h else set())) for sha,ns in lines.items()])
    attach_declarations(packet,sources,functions,compiler)
    row["task"]=packet
    return True
