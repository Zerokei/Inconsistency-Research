"""Read-only source extraction, encoding and saved-run audit; never calls model."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.analysis.solidity_ast_facts import Extractor, build_graph, walk
from src.analysis.compact_graph import validate_compact
from src.analysis.compact_graph_objects import unpack_objects
from src.prompts import GRAPH_AUTHORIZATION_INSTRUCTIONS


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(inputs_only=False, manifest=False):
    facts = json.loads((EXP/'inputs/facts.json').read_text())
    source = ROOT/facts['source']['path']
    compiler = json.loads((EXP/'inputs/compiler-output.json').read_text())
    ast = compiler['sources']['source.sol']['ast']
    recreated = Extractor(source.read_text(),ast,facts['source']['path']).extract()
    graph = json.loads((EXP/'inputs/semantic-graph.json').read_text())
    rebuilt = build_graph(facts)
    rebuilt['facts_sha256'] = sha(EXP/'inputs/facts.json')
    model = json.loads((EXP/'inputs/semantic-graph.model.json').read_text())
    compact = json.loads((EXP/'inputs/semantic-graph.compact.json').read_text())
    mapping = json.loads((EXP/'provenance/id-map.json').read_text())
    req = json.loads((EXP/'requests/detect-001.json').read_text())
    counts = Counter(n['nodeType'] for n in walk(ast))
    check_counts = Counter(f['subtype'] for f in facts['facts'] if f['kind']=='check')
    checks = {
        'source_sha256_matches': sha(source)==facts['source']['sha256'],
        'successful_compile': not [e for e in compiler.get('errors',[]) if e['severity']=='error'],
        'facts_rebuild_equal': recreated==facts,
        'graph_uses_facts_only_rebuild_equal': rebuilt==graph,
        'all_function_declarations_included': len(facts['units'])==counts['FunctionDefinition'],
        'all_if_statements_have_checks': check_counts['branch']==counts['IfStatement'],
        'all_for_loops_have_checks': check_counts['loop']==counts['ForStatement'],
        'all_assembly_blocks_explicitly_opaque': sum(f['subtype']=='opaque_assembly' for f in facts['facts'])==counts['InlineAssembly'],
        'v2_to_v1_roundtrip_equal': unpack_objects(model)==compact,
        'v1_to_graph_all_fields_equal': validate_compact(graph,compact,mapping)['all_passed'],
        'graph_hash_matches_request': sha(EXP/'inputs/semantic-graph.model.json')==req['graph_sha256'],
        'analysis_prompt_unchanged_from_ethena': req['instructions']==GRAPH_AUTHORIZATION_INSTRUCTIONS,
        'per_field_characters_within_limit': max(len(req['base_instructions']),len(req['prompt']))<1048576,
    }
    a=req['base_instructions'].split('BEGIN GRAPH DATA PART 1 OF 2\n',1)[1].rsplit('\nEND GRAPH DATA PART 1 OF 2\n',1)[0]
    b=req['prompt'].split('BEGIN GRAPH DATA PART 2 OF 2\n',1)[1].split('\nEND GRAPH DATA PART 2 OF 2\n',1)[0]
    checks['transport_lossless'] = a+b==(EXP/'inputs/semantic-graph.model.json').read_text()
    lines = source.read_text().split('\n')
    checks['all_source_evidence_exact'] = all(e['source']['text']=='\n'.join(lines[e['source']['start_line']-1:e['source']['end_line']]) for e in graph['evidence'].values())
    unit_by_ast={u['ast_id']:u for u in facts['units']}
    calls=[f for f in facts['facts'] if f['subtype']=='call' and f['callee_declaration'] in unit_by_ast]
    checks['all_static_call_parameter_arities_match']=all(len(f['bindings'])==len(unit_by_ast[f['callee_declaration']]['parameters']) for f in calls)
    meta_path=EXP/'results/raw/detect-001.meta.json'
    if meta_path.exists() and not inputs_only:
        meta=json.loads(meta_path.read_text())
        checks['run_successful']=meta['status']=='ok'
        checks['raw_output_hash_matches']=sha(EXP/'results/raw/detect-001.txt')==meta['output_sha256']
        checks['request_context_hash_matches']=req['base_instructions_sha256']==meta['base_instructions_sha256'] and req['prompt_sha256']==meta['prompt_sha256']
        checks['no_tools_no_compaction_no_errors']=not (meta['tool_events'] or meta['compaction_events'] or meta['errors'])
        events=[json.loads(l) for l in (EXP/'results/raw/detect-001.events.jsonl').read_text().splitlines()]
        checks['one_completed_draw']=sum(e.get('type')=='turn.completed' for e in events)==1
    if manifest:
        saved=json.loads((EXP/'manifest.json').read_text())
        checks['manifest_artifact_hashes_match']=all((EXP/path).is_file() and sha(EXP/path)==digest
                                                    for path,digest in saved['artifact_hashes'].items())
        checks['implementation_hashes_match']=all((ROOT/path).is_file() and sha(ROOT/path)==digest
                                                 for path,digest in saved['implementation_hashes'].items())
    result={'all_passed':all(checks.values()),'checks':checks,'fact_counts':facts['coverage']['fact_counts'],
            'nodes':len(graph['nodes']),'edges':len(graph['edges']),
            'limits':'Deterministic extraction/encoding/isolation validation, not proof of Solidity equivalence, policy intent, aliases or executable exploit.'}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs-only',action='store_true')
    parser.add_argument('--manifest',action='store_true')
    args=parser.parse_args()
    sys.exit(0 if verify(args.inputs_only,args.manifest)['all_passed'] else 1)
