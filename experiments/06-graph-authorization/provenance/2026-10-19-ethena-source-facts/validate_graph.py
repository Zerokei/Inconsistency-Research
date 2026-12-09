"""Read-only source-graph checks. Uses facts.json, never a model or network."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pointer(document,path):
    value=document
    for key in path.strip('/').split('/'):
        key=key.replace('~1','/').replace('~0','~')
        value=value[int(key)] if isinstance(value,list) else value[key]
    return value


def validate_saved():
    facts_raw=(HERE/'facts.json').read_bytes()
    graph_raw=(HERE/'semantic-graph.json').read_bytes()
    facts=json.loads(facts_raw);g=json.loads(graph_raw)
    ns={n['id']:n for n in g['nodes']};es=g['edges']
    out=defaultdict(list)
    for edge in es: out[edge['source']].append(edge)
    checks={}
    checks['input_unchanged']=sha(facts_raw)==g['input']['sha256']
    checks['unique_node_and_edge_ids']=len(ns)==len(g['nodes']) and len({e['id'] for e in es})==len(es)
    checks['all_edge_endpoints_resolve']=all(e['source'] in ns and e['target'] in ns for e in es)
    checks['all_nodes_and_edges_have_evidence']=all(x['evidence'] and all(e in g['evidence'] for e in x['evidence']) for x in list(ns.values())+es)
    source_count=0
    for evidence in g['evidence'].values():
        original=pointer(facts,evidence['facts_pointer'])
        if 'source' not in evidence: continue
        source=evidence['source']
        anchor=original.get('source',original)
        assert source['file']==anchor['file']
        begin=source['start_line']-anchor['start_line']
        end=source['end_line']-anchor['start_line']+1
        assert 0<=begin<end<=len(anchor['text'].splitlines())
        assert source['text']=='\n'.join(anchor['text'].splitlines()[begin:end])
        source_count+=1
    checks['all_source_evidence_matches_input']=True
    checks['all_90_facts_included_and_anchored']=(
        {n['fact_id'] for n in ns.values() if n['type']=='fact'}=={f['id'] for f in facts['facts']}
        and {'fact:'+f['id'] for f in facts['facts']} <= {e['target'] for e in es if e['type']=='realizes_fact'})
    checks['all_47_call_bindings_retained']=({n['call_binding'] for n in ns.values() if n['type']=='call_site'}=={c['id'] for c in facts['call_bindings']})
    for call in facts['call_bindings']:
        instances=[n for n in ns.values() if n['type']=='call_site' and n['call_binding']==call['id']]
        for instance in instances:
            binds=sorted([e for e in es if e['type']=='binds_argument' and e['call_frame']==instance['id']],key=lambda e:e['position'])
            assert len(binds)==len(call['arguments'])
            for arg,binding in zip(call['arguments'],binds):
                assert binding['nominal_formal']==arg['formal']
                assert ns[binding['source']]['text']==arg['actual_expression']
                assert ns[binding['source']]['scope']==instance['context']
                assert ns[binding['target']]['unit']==instance['resolved_callee']
    checks['every_argument_preserves_actual_scope_and_position']=True

    # Source-specific checkpoints exercise inheritance, branch structure and
    # hook binding. These are code-structure checks, not expected-policy tests.
    for bid,target in {'B24':'staked.before','B25':'staked.before','B26':'staked.before',
                       'B30':'staked.deposit','B31':'staked.deposit','B32':'staked.withdraw',
                       'B33':'staked.withdraw','B35':'vault.withdraw.internal','B07':'ac.grant'}.items():
        assert all(n['resolved_callee']==target for n in ns.values() if n['type']=='call_site' and n['call_binding']==bid)
    checks['recorded_virtual_and_super_targets_match_source']=True
    def flow(fid,context):
        return next(e['source'] for e in es if e['type']=='realizes_fact' and e['target']=='fact:'+fid and e['context']==context)
    def call_point(context,bid):
        return next(e['target'] for e in out['call:'+context+':'+bid] if e['type']=='at_execution_point')
    c26=flow('C26','vault.withdraw.internal')
    branches={e['outcome']:e['target'] for e in out[c26] if e['type']=='control_flow'}
    assert branches['true']==call_point('vault.withdraw.internal','B40')
    assert branches['false']==call_point('vault.withdraw.internal','B41')
    for fid,next_fid in [('C37','C38')]:
        p=flow(fid,'staked.before')
        bs={e['outcome']:e['target'] for e in out[p] if e['type']=='control_flow'}
        assert bs['false']==flow(next_fid,'staked.before')
        assert ns[bs['true']]['statement_kind']=='revert'
    checks['conditional_calls_and_hook_branches_preserved']=True

    # The modifier application ordering is checked independently of the parser.
    host='staked.withdraw'
    ctx=lambda i:f'{host}@modifier:{i}'
    assert any(e['target']==f'flow:{ctx(0)}:entry' for e in out[f'flow:{host}:entry'])
    for i,next_entry in [(0,f'flow:{ctx(1)}:entry'),(1,f'flow:{ctx(2)}:entry'),(2,f'flow:{host}:body_entry')]:
        holes=[n for n in ns.values() if n['type']=='execution_point' and n['context']==ctx(i) and n['statement_kind']=='_']
        assert len(holes)==1
        assert any(e['target']==next_entry and e.get('outcome')=='modifier_body' for e in out[holes[0]['id']])
        assert any(e['target']==f'flow:{host}:revert' and e.get('outcome')=='propagate_modifier_revert' for e in out[f'flow:{ctx(i)}:revert'])
    suffix=next(n for n in ns.values() if n['type']=='modifier_resume' and n['context']==ctx(0))
    assert any(e['target']==call_point(ctx(0),'B13') for e in out[suffix['id']])
    checks['modifier_nesting_suffix_and_failure_propagation_preserved']=True
    for instance in [n for n in ns.values() if n['type']=='call_site' and n['dispatch_syntax']!='base_constructor']:
        frame=instance['id']
        assert sum(e['type']=='invoke' and e.get('call_frame')==frame for e in es)==1
        assert sum(e['type']=='return_from_call' and e.get('call_frame')==frame for e in es)==1
        assert sum(e['type']=='propagate_revert' and e.get('call_frame')==frame for e in es)==1
    checks['call_and_return_frames_are_matched']=True

    apps=[n for n in ns.values() if n['type']=='accessor_application' and n['unit']=='ac.has' and n['scope']=='staked.withdraw']
    assert {tuple(n['arguments']) for n in apps}=={('FULL_RESTRICTED_STAKER_ROLE','caller'),('FULL_RESTRICTED_STAKER_ROLE','receiver')}
    right=next(n for n in apps if n['arguments'][1]=='receiver')
    assert right['activation_guards']==[{'expression':'hasRole(FULL_RESTRICTED_STAKER_ROLE, caller)','required_value':False,'scope':'staked.withdraw'}]
    result=next(e['target'] for e in out[right['id']] if e['type']=='accessor_result')
    read=next(e for e in out[result] if e['type']=='reads_storage')
    assert read['activation_guards']==right['activation_guards']
    assert any(e['type']=='storage_family' and e['target']=='state.roles' for e in out[read['target']])
    checks['accessor_storage_reads_retain_argument_and_short_circuit_guards']=True
    min_check=next(e['target'] for e in out['fact:C34'] if e['type']=='uses_value')
    operands={min_check}
    pending=[min_check]
    while pending:
        for edge in out[pending.pop()]:
            if edge['type']=='operand' and edge['target'] not in operands:
                operands.add(edge['target']);pending.append(edge['target'])
    assert any(e['type']=='uses_symbol' and e['target']=='symbol:staked.minShares::_totalSupply' for n in operands for e in out[n])
    assert not any(e['type']=='reads_storage' for n in operands for e in out[n])
    nonce_expr=next(e['target'] for e in out['symbol:permit.useNonce::nonce'] if e['type']=='initialized_from')
    assert any(e['type']=='references_storage' for e in out[nonce_expr])
    assert not any(e['type']=='reads_storage' for e in out[nonce_expr])
    checks['lexical_shadowing_and_storage_reference_binding_preserved']=True
    for fact in facts['facts']:
        if 'write' not in fact: continue
        writes=[e for e in out['fact:'+fact['id']] if e['type']=='writes_storage']
        assert len(writes)==1
        assert any(e['type']=='storage_family' and e['target']==fact['write']['storage_declaration'] for e in out[writes[0]['target']])
    checks['all_recorded_writes_link_to_declared_storage_family']=True
    checks['comments_remain_non_executable']=all(n.get('executable') is False for n in ns.values() if n['type']=='source_comment')
    checks['no_policy_or_finding_output']=not {'rules','findings','vulnerabilities','expected_policy','attack_paths','fixes'} & g.keys()
    checks['summary_counts_match']=(g['summary']['nodes']==len(ns) and g['summary']['edges']==len(es)
                                  and g['summary']['node_types']==dict(Counter(n['type'] for n in ns.values()))
                                  and g['summary']['edge_types']==dict(Counter(e['type'] for e in es)))
    report={'all_passed':all(checks.values()),'checks':checks,'facts_sha256':sha(facts_raw),'graph_sha256':sha(graph_raw),
            'source_evidence_records_verified':source_count,'facts_retained':len(facts['facts']),
            'original_call_bindings_retained':len(facts['call_bindings']),'nodes':len(ns),'edges':len(es),
            'scope':'Artifact identity, provenance and selected code-structure invariants; not complete Solidity compilation, alias/feasibility analysis or policy validation.'}
    return report


if __name__=='__main__':
    result=validate_saved()
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(0 if result['all_passed'] else 1)
