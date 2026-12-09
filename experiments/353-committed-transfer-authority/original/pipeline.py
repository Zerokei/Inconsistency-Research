"""Audit source-built IR and keep an anonymous graph separate from its source map."""
from collections import Counter, defaultdict
from itertools import chain
import json
from pathlib import Path
import subprocess

from ..reporting import entry_locations, measures
from .decider import CreditDecider
from .claim_payout import bind as bind_claim_payouts
from .collection_transfer import transfers
from .funded_transfer import TransferFunding
from .transfer_instruction import instructions
from .writeback import bind_writebacks
from .field_use import bind_field_uses
from .quota import settlements
from .field_transport import joined_consumptions
from .extract import Extractor
from .token_ledger import LedgerEvidence
from .payees import extract_bindings
from .rule import classify
from .semantic_facts import host_facts, path_decisions
from .immutable import required_roles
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
        models = {}
        host_models = defaultdict(list)
        for row in data["rows"]:
            if 'ir' not in row:
                continue
            entry = row['entry']
            host = (entry['host_file'], entry['host'])
            m = Extractor(row['ir'], entry, data['state'], bindings, sources, decider)
            m.references = row.get("references", {})
            m.collection_transfers = transfers(m, row.get('collectionViews'))
            m.forwarding = data.get("forwarding", [])
            m.compiler_version = data.get("compilerVersion", "")
            projection = row.get('unitTransfer') or {'refs':row.get('writebackRefs'), 'slot':None}
            if projection['refs'] and m.root_end is not None:
                unit = TransferFunding(m, projection, row['tokenLedgers'].get('allowance'))
                bind_writebacks(m, unit)
            if 'E2' in selected or 'E3' in selected:
                for write, payment, proof in settlements(m):
                    m.quota_writes.add(write['i'])
                    m.quota_payments[payment['i']] = proof
            m.token = LedgerEvidence(m, row.get('tokenLedgers', {}))
            if row.get('unitTransfer') and m.root_end is not None:
                try:
                    if unit.slot:
                        m.transfer_instructions = dict(instructions(m, unit))
                    funding = {i:p for i,p in unit.certificates() if not m.token.funding.get(i)}
                    allowances = {i:p for i,p in unit.local_allowances() if i not in m.token.permissions}
                    decreases = {i:p for i,p in unit.decreases() if i not in m.token.decreases}
                except RecursionError:
                    row['transferIssue']='balance expression exceeds the supported depth'
                else:
                    m.funded_transfers, m.local_allowances, m.local_decreases = funding, allowances, decreases
            m.redemptions = redemptions.get(host, {})
            m.sites = {site['i']:site for site in row.get('sites', [])}
            models[id(row)] = m
            if not m.ir['limits']['truncated'] and m.root_end is not None:
                host_models[host].append(m)
        if "E2" in selected:
            host_sizes = Counter((r['entry']['host_file'],r['entry']['host']) for r in data['rows'])
            for host,group in host_models.items():
                if len(group)==host_sizes[host]:
                    bind_claim_payouts(group)
        if 'E1' in selected:
            for group in host_models.values():
                bind_field_uses(group)
        additions = host_facts(host_models, stages, data)
        if 'E1' in selected:
            for model, decision in joined_consumptions(host_models,instance or {}):
                additions[model].append(decision)
        immutable = set(data.get('immutable', []))
        if data.get("wireIssue") and "E2" in selected:
            stages["E2"]["issues"].append(data["wireIssue"])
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
                model = models[id(row)]
                if row.get('collectionIssue'):
                    report['limitations'].append('collection getter extraction: '+row['collectionIssue'])
                if row.get('transferIssue'):
                    report['limitations'].append('transfer balance extraction: '+row['transferIssue'])
                if row.get('referenceIssue'):
                    for family in FAMILIES:
                        if family in stages:
                            stages[family]['issues'].append(f"{entry['host']}.{entry['signature']} · reference extraction: {row['referenceIssue']}")
                for issue in ('wireIssue','extensionIssue'):
                    if row.get(issue):
                        report['limitations'].append(row[issue])
                if row.get('arrayPath',{}).get('limit'):
                    report['path_limit'] = row['arrayPath']['limit']
                    stages['E3']['issues'].append(f"{entry['host']}.{entry['signature']} · empty-array path: {report['path_limit']}")
                try:
                    standard = chain(model.facts(selected),joined(model,observers,instance or {}))
                    variants = path_decisions(row, model, selected, bindings, immutable)
                    for family,kind,e,g,proof in chain(((*d,None) for d in standard), additions[model], variants):
                        if proof is None and family == 'E3':
                            for guard,role in required_roles(model,e,immutable):
                                g.basis('chooser',role,'required immutable identity',('g',guard))
                        graph = g.export()
                        answer = classify(graph)
                        risk, = answer["risk"]
                        decision = dict(family=family,kind=kind,effect=e["i"],site=e["at"],graph=graph,
                                        values={k[1]:i for k,i in g.ids.items() if k[0]=="v"},
                                        basis_sources=g.provenance,operands=g.operands,**answer)
                        if proof is not None:
                            decision["semantic_evidence"] = proof
                        if kind == 'debit' and e['i'] in model.claim_fields:
                            decision['field_evidence'] = model.claim_fields[e['i']].evidence()
                        if kind == 'exercise condition':
                            decision['field_evidence'] = model.exercise_fields[e['i']].evidence()
                        if kind=="destination" and e["i"] in model.claim_payouts:
                            decision["claim_evidence"] = model.claim_payouts[e["i"]]
                        if kind=="destination" and e["i"] in model.quota_payments:
                            decision["quota_evidence"] = model.quota_payments[e["i"]]
                        if "authorized item transfer" in g.provenance:
                            decision["collection_evidence"] = model.collection_transfers[e["i"]]
                        if "funded balance transfer" in g.provenance:
                            decision["transfer_evidence"] = model.funded_transfers[e["i"]][1]
                        if 'transfer source' in g.provenance or 'source allowance for caller' in g.provenance:
                            decision['instruction_evidence'] = model.transfer_instructions[e['i']][1]
                        if kind=="debit" and e['i'] in model.local_decreases:
                            decision["decrease_evidence"] = model.local_decreases[e['i']][1]
                        if proof is None and kind in ('debit','redeemable debit') and e['i'] in model.snapshot_debits:
                            decision['writeback_evidence'] = model.snapshot_debits[e['i']]
                        if proof is None and kind in ('ledger credit','ledger destination') and e['i'] in model.writeback_pairs:
                            decision['writeback_pair'] = model.writeback_pairs[e['i']]
                        if kind=="allowance update" and e['i'] in model.local_allowances:
                            owner,spender,label=model.local_allowances[e['i']]
                            decision["allowance_evidence"]=dict(ledger=e['slot']['id'],update=e['at'],
                                owner=owner,spender=spender,basis=label)
                        if kind=="redeemable debit":
                            decision["redemption_evidence"] = model.redemptions[e["slot"]["id"]]
                        report["decisions"].append(decision)
                        stages[family]["decisions"] += 1
                        duplicate = proof and 'empty_arrays' in proof and any(
                            d['risk']==[True] and (d['family'],d['kind'],d['site'],d['operands']) ==
                            (family,kind,e['at'],g.operands) for d in report['decisions'][:-1])
                        if risk and not duplicate:
                            stages[family]["rows"].append(dict(path=entry["file"],line=entry["line"],
                                contract=entry["host"],entry=entry["signature"],effect=e["i"],site=e["at"],
                                decision=kind,**({'instance_conditions':proof['transport']} if proof and proof.get('transport') else {}),graph_entry=len(ledger)-1,graph_decision=len(report["decisions"])-1))
                except (KeyError,ValueError,IndexError,TypeError,RecursionError,subprocess.SubprocessError) as exc:
                    report["limitations"].append(str(exc))
                for issue in getattr(model,"link_issues",()):
                    stages["C2"]["issues"].append(f"{entry['host']}.{entry['signature']} · {issue}")
                report["semantic_sites"] = model.semantic_sites
                if any(s['choice'] is None and s.get('kind')=='account consumption' for s in model.semantic_sites) and not static:
                    stages['E1']['issues'].append(f"{entry['host']}.{entry['signature']} · 缺少权益消费语义回执")
                if any(s['choice'] is None and s.get('kind')=='snapshot difference' for s in model.semantic_sites) and not static:
                    for family in set(selected).intersection(('E1','E2','E3')):
                        stages[family]['issues'].append(f"{entry['host']}.{entry['signature']} · 缺少扣减语义回执")
                if any(s["choice"] is None and s.get("kind") not in ("record beneficiary","account consumption","snapshot difference") for s in model.semantic_sites) and not static:
                    stages["E3"]["issues"].append(f"{entry['host']}.{entry['signature']} 缺少有效的增记语义回执")
                if any(s["choice"] is None and s.get("kind")=="record beneficiary" for s in model.semantic_sites) and not static:
                    stages["E3"]["issues"].append(f"{entry['host']}.{entry['signature']} · 缺少受领人语义回执")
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
    return dict(title=title,version="v1 · D/B 351" if key in ("E1","E2","E3") else "v1 · D/B 336",status="incomplete" if partial else "static_only" if static else "complete",
                candidates=len(items),adjudicated=0,findings=0,risk_decisions=len(items),decisions=stage["decisions"],
                statuses=Counter(x["status"] for x in items),counts=measures(items),
                frontend_status="typed" if typed else "partial",analysis_status="incomplete" if partial else "complete",
                review_status="not_requested" if static else "graph_evaluated",citation_gaps=0,
                pipeline="typed IR / semantic graph / scope coverage",source_coverage=coverage,issues=stage["issues"],items=items)
