"""Audit source-built IR and keep an anonymous graph separate from its source map."""
from collections import Counter, defaultdict
from itertools import chain
import json
from pathlib import Path
import subprocess

from ..account_settlement import bind_settlements, bind_position_uses, bind_unsettled_advances
from ..claim_checkpoint import bind_claim_offsets
from ..operation_semantics import interpret_settlements
from ..reporting import entry_locations, measures
from .owner_admission import EntryOwners
from .exchange_settlement import bind_exchanges
from .principal_payment import bind_payments, bind_pool_payments, entry_mutexes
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
from .relations import SCHEMA
from .paths import PathGraphs
from .graph import Graph
from .semantic_front import Proposals, SourceIndex, review_roles
from .control_plane import DeclarationIndex
from .semantic_facts import host_facts, path_decisions
from .identity_policy import authority_domain, candidates as policy_candidates, filtered_guards, bind_policies, policy_shapes
from .asset_account import receipts as native_receipts, bind_redemptions
from .influence import witness
from .redeemable import evidence as redemption_evidence
from .observers import joined, summaries

FAMILIES = ("C1","C2","E1","E2","E3","T4")


def evaluate(folder, groups, files, selected, cache, live, static, instance=None, *, semantic_first=False):
    stages = {k:dict(rows=[],issues=[],decisions=0,semantic_gaps=0) for k in selected}
    sources = {s["path"]:s["text"].encode() for s in files}
    decider = CreditDecider(cache,live,static)
    ledger = []
    control_plane_ledger = []
    owner_rejections = []
    seen = set()
    for name in groups:
        data = json.loads((folder/name).read_bytes())
        units = data.pop("units")
        source_index = SourceIndex(units, sources) if semantic_first else None
        control_planes = {}
        if "T4" in selected:
            for item in DeclarationIndex(units, sources).review(data["rows"], decider):
                control_planes[(item["host"], item["declaration"], item["fields"])] = item
                control_plane_ledger.append(dict(item, host=list(item["host"]), fields=list(item["fields"])))
                if item["outcome"] == "incomplete":
                    stages["T4"]["semantic_gaps"] += 1
                    stages["T4"]["issues"].append(
                        f"{item['host'][1]} · declaration {item['declaration']} control_plane: {item['limitation']}")
        owners = EntryOwners(units, sources)
        fixed_assets = {i for i,d in owners.decls.items() if d.get('stateVariable') and
                       d.get('mutability')=='immutable' and
                       d.get('typeDescriptions',{}).get('typeString','').startswith(('address','contract '))}
        bindings = extract_bindings(units)
        del units
        redemptions = redemption_evidence(data,stages["E1"]["issues"]) if "E1" in selected else {}
        observers = summaries(data) if "C2" in selected else {}
        models = {}
        host_models = defaultdict(list)
        for row in data["rows"]:
            if 'ir' not in row:
                continue
            entry = row['entry']
            host = (entry['host_file'], entry['host'])
            m = Extractor(row['ir'], entry, data['state'], bindings, sources, decider,
                          references=row.get('references'))
            fields = data.get("differenceFields", {})
            bind_settlements(m, fields)
            bind_claim_offsets(m, data.get("claimOffsets", {}))
            variant = row.get('arrayPath') or {}
            if 'ir' in variant:
                sliced = Extractor(variant['ir'],entry,data['state'],bindings,sources,decider,
                                   references=variant.get('references'))
                bind_settlements(sliced, fields)
                bind_claim_offsets(sliced, data.get("claimOffsets", {}))
                m.empty_array_model = sliced
            m.forwarding = data.get("forwarding", [])
            m.compiler_version = data.get("compilerVersion", "")
            for view in (m, m.empty_array_model):
                if view:
                    view.balance_slot = row.get('tokenLedgers', {}).get('balance') or row.get('balanceSlot')
                    view.compiler_version = m.compiler_version
                    view.entry_owner = owners.certificate(host, view)
            m.collection_transfers = transfers(m, row.get('collectionViews'), owners.managed_addresses.get(host, {}))
            m.native_receipts = {i:(when, proof) for i, when, proof in native_receipts(m)}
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
            if control_planes:
                m.control_planes = control_planes
                if m.empty_array_model:
                    m.empty_array_model.control_planes = control_planes
            if source_index:
                m.proposals = Proposals(m, source_index)
                if m.empty_array_model:
                    m.empty_array_model.proposals = Proposals(m.empty_array_model, source_index)
            m.sites = {site['i']:site for site in row.get('sites', [])}
            models[id(row)] = m
            if not m.ir['limits']['truncated'] and m.root_end is not None:
                host_models[host].append(m)
        host_sizes = Counter((r['entry']['host_file'],r['entry']['host']) for r in data['rows'])
        for host, group in host_models.items():
            paths = [*group, *(m.empty_array_model for m in group if m.empty_array_model)]
            complete = len(group) == host_sizes[host] and all(m.references.get('terms') for m in paths)
            locks = [v for m in paths if (v := entry_mutexes(m)) is not None] if complete else []
            mutexes = set.intersection(*locks) if locks else set()
            changed_slots = {w['slot']['id'] for m in paths for w in m.writes}
            stable_slots = set(fixed_assets)
            if complete and not any(m.references.get('opaqueStorage') or any(
                    (e.get('dispatch') or e.get('method')) in ('delegatecall','callcode') for e in m.effects) for m in paths):
                stable_slots.update(int(k) for k in paths[0].state if int(k) not in changed_slots)
            if complete:
                bind_policies(paths, policy_shapes(paths, data.get('immutable', ())))
            bind_redemptions(group)
            bind_position_uses(paths)
            bind_unsettled_advances(paths)
            interpret_settlements(paths)
            for m in paths:
                m.stable_asset_slots = stable_slots
                bind_payments(m, mutexes, fixed_assets)
                bind_pool_payments(m,stable_slots)
            bind_exchanges(paths, complete, stable_slots)
        if "E2" in selected:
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
                if model.proposals:
                    report['semantic_front'] = model.proposals.rows
                    if model.empty_array_model:
                        report['semantic_front_empty_array'] = model.empty_array_model.proposals.rows
                    panels = [report['semantic_front'], report.get('semantic_front_empty_array', [])]
                    if any(p.get('proposal', {}).get('choice') is None for panel in panels for p in panel):
                        report['limitations'].append('语义前端存在缺少上下文或有效回执的位置')
                report["source_facts"] = model.operations.export(model)
                report["source_context"] = model.operations.context(model)
                if sliced := model.empty_array_model:
                    report["source_variants"] = [dict(empty_arrays=row['arrayPath']['args'],
                        facts=sliced.operations.export(sliced), context=sliced.operations.context(sliced))]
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
                if 'E2' in selected and row.get('wireReferenceIssue'):
                    stages['E2']['issues'].append(f"{entry['host']}.{entry['signature']} · wire reference extraction: {row['wireReferenceIssue']}")
                if 'E3' in stages and row.get('arrayPath',{}).get('limit'):
                    report['path_limit'] = row['arrayPath']['limit']
                    stages['E3']['issues'].append(f"{entry['host']}.{entry['signature']} · empty-array path: {report['path_limit']}")
                paths = PathGraphs()
                try:
                    for payment in model.pulls:
                        observation = Graph(model, payment, [], 'U')
                        if observation.observed_payment(payment):
                            paths.add(observation)
                    for effect_id, pair in model.transfers.items():
                        if pair['debit_effect'] != effect_id:
                            continue
                        debit = model.effects_by_id[effect_id]
                        credit = model.effects_by_id[pair['credit_effect']]
                        if model.proposals:
                            if not (model.proposals.accepted_write(debit,'debit') and model.proposals.accepted_write(credit,'credit')):
                                continue
                        elif not model.eligible_ledger(debit):
                            continue
                        transfer = Graph(model,credit,[],pair['target'])
                        transfer.ledger_flow(pair['source'],pair['target'],debit,credit)
                        paths.add(transfer)
                    standard = chain(model.facts(selected),joined(model,observers,instance or {}))
                    variants = path_decisions(row, model, selected, bindings, immutable)
                    for family,kind,e,g,proof in chain(((*d,None) for d in standard), additions[model], variants):
                        influence = witness(g)
                        if influence is None:
                            if g.influence_gap:
                                report.setdefault('decision_gaps',[]).append(dict(kind=kind,site=e['at'],reason=g.influence_gap))
                                issue = f"{entry['host']}.{entry['signature']} · {g.influence_gap}"
                                if issue not in stages[family]['issues']:
                                    stages[family]['issues'].append(issue)
                            continue
                        certificates = g.apply_certificates(kind)
                        domain = authority_domain(g.model, e, kind, g.operands)
                        owner = getattr(g.model, 'entry_owner', None)
                        owner_covers = owner and domain and domain['principal'] == 'S'
                        if owner_covers and 'handover_roots' in owner:
                            root = domain.get('declaration')
                            owner_covers = (domain['resource'] == 'control plane' and root in owner['handover_roots']
                                            and influence.get('value') == 'U')
                            if owner_covers:
                                owner = dict(owner, handover_to=root, initialization=owner['handover_roots'][root])
                        if owner_covers:
                            g.administrator('U')
                        policies = {} if owner_covers else policy_candidates(g.model, e, domain, immutable)
                        reviews, admissions = review_roles(g, e, kind, policies, domain)
                        if g.model.proposals and any(r['review']['choice'] is None for r in reviews):
                            issue = '操作级角色鉴权缺少上下文或有效回执'
                            if issue not in report['limitations']:
                                report['limitations'].append(issue)
                        path_id, edge_id, terms = paths.add(g,kind)
                        decision = dict(family=family,kind=kind,effect=e["i"],site=e["at"],graph=path_id,edge=edge_id,
                                        values={k[1]:terms[i] for k,i in g.ids.items() if k[0]=="v"},
                                        basis_sources=g.provenance,operands=g.operands,influence=influence)
                        if hasattr(g,'signed_instruction'):
                            decision['signed_instruction'] = g.signed_instruction
                        if owner_covers:
                            decision['owner_admission'] = owner
                        if certificates:
                            decision['operation_certificates'] = certificates
                            principal = [c['evidence'] for c in certificates if c['operation_kind'] == 'principal exchange']
                            if principal:
                                decision['principal_payments'] = principal
                        if domain:
                            decision['authority_domain'] = domain
                        filtered = filtered_guards(g.model, e, domain, policies, owner_covers)
                        if filtered:
                            decision['filtered_role_guards'] = filtered
                        if reviews:
                            decision['policy_guards'] = reviews
                        if admissions:
                            decision['semantic_admissions'] = admissions
                        if 'native payment for ledger asset' in g.provenance:
                            decision['native_receipt'] = g.model.native_receipts[e['i']][1]
                        if 'asset-keyed account redemption' in g.provenance:
                            decision['asset_redemption'] = g.model.asset_redemptions[e['i']]
                        if proof is not None:
                            if 'onward' in proof:
                                proof = dict(proof,onward=[dict(x,condition=terms[x['condition']]) for x in proof['onward']])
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
                except (KeyError,ValueError,IndexError,TypeError,RecursionError,subprocess.SubprocessError) as exc:
                    report["limitations"].append(str(exc))
                try:
                    report['graphs'] = paths.solve()
                except (ValueError,subprocess.SubprocessError) as exc:
                    report['limitations'].append(f'path solve: {exc}')
                    report['decisions'] = []
                for j,d in enumerate(report['decisions']):
                    group = report['graphs'][d['graph']]
                    d['feasible'] = group['feasible']
                    risk = group['risk'][group['decisions'].index(d['edge'])]
                    d['risk'] = [risk]
                    stages[d['family']]['decisions'] += 1
                    proof = d.get('semantic_evidence', {})
                    duplicate = 'empty_arrays' in proof and any(
                        prev['risk']==[True] and all(prev[k]==d[k] for k in ('family','kind','site','operands'))
                        for prev in report['decisions'][:j])
                    if risk and not duplicate:
                        stages[d['family']]['rows'].append(dict(path=entry['file'],line=entry['line'],
                            contract=entry['host'],entry=entry['signature'],effect=d['effect'],site=d['site'],
                            decision=d['kind'],**({'instance_conditions':proof['transport']} if proof.get('transport') else {}),
                            graph_entry=len(ledger)-1,graph_decision=j))
                if static and not model.proposals:
                    resolved = {d['effect'] for d in report['decisions']}
                    gaps = []
                    for write in model.writes:
                        if write['i'] in resolved or model.eligible_ledger(write) or model.principal(write) is None:
                            continue
                        if write['i'] in model.quota_writes or write['i'] in model.operations.offset_resets:
                            continue
                        families = set(selected).intersection(('E1','E2','E3'))
                        if families:
                            gaps.append(dict(effect=write['i'],site=write.get('at'),outcome='incomplete',
                                             reason='account-write semantics requires a receipt'))
                            for family in families:
                                stages[family]['semantic_gaps'] += 1
                    if gaps:
                        report['static_semantic_gaps'] = gaps
                for issue in getattr(model,"link_issues",()):
                    stages["C2"]["issues"].append(f"{entry['host']}.{entry['signature']} · {issue}")
                report["semantic_sites"] = model.semantic_sites
                if any(s['choice'] is None and s.get('kind')=='account consumption' for s in model.semantic_sites) and not static:
                    stages['E1']['issues'].append(f"{entry['host']}.{entry['signature']} · 缺少权益消费语义回执")
                if any(s['choice'] is None and s.get('kind')=='snapshot difference' for s in model.semantic_sites) and not static:
                    for family in set(selected).intersection(('E1','E2','E3')):
                        stages[family]['issues'].append(f"{entry['host']}.{entry['signature']} · 缺少扣减语义回执")
                if any(s["choice"] is None and s.get("kind")=="accrual credit" for s in model.semantic_sites) and not static:
                    for stage in stages.values():
                        stage["issues"].append(f"{entry['host']}.{entry['signature']} · 缺少结算写入语义回执")
                if any(s["choice"] is None and s.get("kind") not in ("record beneficiary","account consumption","snapshot difference","accrual credit") for s in model.semantic_sites) and not static:
                    stages["E3"]["issues"].append(f"{entry['host']}.{entry['signature']} 缺少有效的增记语义回执")
                if any(s["choice"] is None and s.get("kind")=="record beneficiary" for s in model.semantic_sites) and not static:
                    stages["E3"]["issues"].append(f"{entry['host']}.{entry['signature']} · 缺少受领人语义回执")
            for issue in report["limitations"]:
                for stage in stages.values():
                    stage["issues"].append(f"{entry['host']}.{entry['signature']} · {issue}")
        owner_rejections.extend(dict(host=host, reasons=rows) for host, rows in owners.rejections.items() if rows)
    out = dict(schema=SCHEMA,entries=ledger,semantic_requests=list(decider.records.values()))
    if owner_rejections:
        out["owner_rejections"] = owner_rejections
    if control_plane_ledger:
        out["control_plane_declarations"] = control_plane_ledger
    return out, stages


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
    return dict(title=title,version="v1 · authorization-operation/v1",status="incomplete" if partial else "static_only" if static else "complete",
                candidates=len(items),adjudicated=0,findings=0,risk_decisions=len(items),decisions=stage["decisions"],
                statuses=Counter(x["status"] for x in items),counts=measures(items),
                frontend_status="typed" if typed else "partial",unclassified_writes=stage["semantic_gaps"],analysis_status="incomplete" if partial or stage["semantic_gaps"] else "complete",
                review_status="not_requested" if static else "graph_evaluated",citation_gaps=0,
                pipeline="typed IR / semantic graph / scope coverage",source_coverage=coverage,issues=stage["issues"],items=items)
