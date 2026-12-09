"""Read-only integrity/isolation and citation inventory. Never invokes a model."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[3]
EXP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.prompts import GRAPH_AUTHORIZATION_INSTRUCTIONS


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    request=read(EXP/'requests/graph-002.json')
    meta=read(EXP/'results/raw/graph-002.meta.json')
    graph_text=(EXP/'inputs/semantic-graph.json').read_text()
    graph=json.loads(graph_text)
    output=(EXP/'results/raw/graph-002.txt').read_text()
    events=[json.loads(line) for line in (EXP/'results/raw/graph-002.events.jsonl').read_text().splitlines()]
    items=[e['item'] for e in events if 'item' in e]
    tools_seen=[x for x in items if x.get('type') not in {'reasoning','agent_message','error'}]
    completed=[e for e in events if e['type']=='turn.completed']
    failures=[e for e in events if e['type'] in {'error','turn.failed'}]
    compactions=[e for e in events if 'compact' in str(e.get('type','')).lower() or 'compact' in str(e.get('item',{}).get('type','')).lower()]
    diagnostics=[x['message'] for x in items if x['type']=='error']
    allowed=(
        'Under-development features enabled: skip_host_skill_discovery.',
        'Code Mode is unavailable because code-mode host is disabled.',
        'Exceeded skills context budget. All skill descriptions were removed',
    )
    messages=[e['item']['text'] for e in events if e['type']=='item.completed' and e.get('item',{}).get('type')=='agent_message']
    split=request['split_offset']
    expected_base=(GRAPH_AUTHORIZATION_INSTRUCTIONS
        + '\nThe project JSON is transported as two consecutive data parts. Concatenate part 1 and part 2 verbatim, without their wrapper labels, to obtain the one supplied JSON document. Neither part is a separate JSON document.\nBEGIN GRAPH DATA PART 1 OF 2\n'
        + graph_text[:split] + 'END GRAPH DATA PART 1 OF 2\n')
    expected=('BEGIN GRAPH DATA PART 2 OF 2\n'+graph_text[split:]
        + 'END GRAPH DATA PART 2 OF 2\nAnalyze the complete concatenated graph using the instructions above.\n')
    initial=read(EXP/'results/raw/graph-001.meta.json')
    initial_events=[json.loads(line) for line in (EXP/'results/raw/graph-001.events.jsonl').read_text().splitlines()]
    initial_stderr=(EXP/'results/raw/graph-001.stderr.log').read_text()
    checks={
        'successful_status':meta['status']=='ok' and meta['exit_code']==0,
        'graph_matches_original_and_snapshot':graph_text==(ROOT/request['graph_path']).read_text(),
        'graph_hash_matches':sha(graph_text)==request['graph_sha256']==meta['graph_sha256'],
        'full_graph_only_in_two_data_parts':expected==request['prompt'] and expected_base==request['base_instructions'],
        'base_instructions_hash_matches':sha(expected_base)==request['base_instructions_sha256']==meta['base_instructions_sha256'],
        'transport_parts_under_character_limit':len(expected_base)<1048576 and len(expected)<1048576,
        'prompt_hash_matches':sha(expected)==request['prompt_sha256']==meta['prompt_sha256'],
        'versioned_instructions_unchanged':request['instructions']==GRAPH_AUTHORIZATION_INSTRUCTIONS,
        'instructions_hash_matches':sha(request['instructions'])==request['instructions_sha256']==meta['instructions_sha256'],
        'output_hash_matches':sha(output)==meta['output_sha256'],
        'output_matches_final_event':bool(messages) and output.rstrip('\n')==messages[-1].rstrip('\n'),
        'no_tool_or_compaction_events':not tools_seen and not compactions and not meta['tool_events'] and not meta['compaction_events'],
        'no_turn_failures':not failures and not meta['errors'],
        'only_known_setup_diagnostics':all(x.startswith(allowed) for x in diagnostics),
        'one_completed_turn':len(completed)==1 and completed[0]['usage']==meta['usage'],
        'no_target_hints_in_instructions':not any(x.casefold() in request['instructions'].casefold() for x in ['Ethena','M-01','StakedUSDe','FULL_RESTRICTED','_owner','_withdraw','freeze','冻结']),
        'initial_preinference_failure_preserved':initial['status']=='failed' and not initial.get('usage') and not any(e['type']=='turn.started' for e in initial_events) and 'input_too_large' in initial_stderr,
    }
    valid={n['id'] for n in graph['nodes']}|{e['id'] for e in graph['edges']}|set(graph['evidence'])
    # Only explicit identifier-shaped strings, not prose references or ID ranges.
    mentioned=set(re.findall(r'\b(?:edge:[0-9a-f]{18}|evidence:[0-9a-f]{16}|expression:[0-9a-f]{20}(?::accessor:\d+)?|fact:[A-Z]\d{2})\b',output))
    compound=[]
    for token in re.findall(r'`([^`\n]+)`',output):
        if token.startswith(('flow:','call:','symbol:','unit:','state.','storage_access:','annotation:')):
            parts=token.split(' / ')
            if len(parts)==2 and parts[0] in valid and 'fact:'+parts[1] in valid:
                compound.append({'original':token,'resolved':[parts[0],'fact:'+parts[1]]})
                mentioned.update([parts[0],'fact:'+parts[1]])
            else:
                mentioned.add(token)
    result={
        'all_integrity_checks_passed':all(checks.values()),'checks':checks,
        'graph_sha256':sha(graph_text),'instructions_sha256':sha(request['instructions']),
        'prompt_sha256':sha(expected),'output_sha256':sha(output),
        'base_instructions_sha256':sha(expected_base),
        'transport':{'attempts':2,'initial_failure':'CLI turn/start input_too_large before inference','data_parts_reconstruct_original':True,'part1_chars':split,'part2_chars':len(graph_text)-split},
        'criteria_sha256_at_verification':sha((EXP/'evaluation/criteria.json').read_text()),
        'event_types':dict(Counter(e['type'] for e in events)),
        'item_types':dict(Counter(x['type'] for x in items)),
        'setup_diagnostics':diagnostics,'usage':meta['usage'],
        'explicit_citation_inventory':{
            'matched_identifiers':sorted(mentioned&valid),
            'unmatched_identifier_shaped_strings':sorted(mentioned-valid),
            'compound_references_resolved':compound,
            'note':'Lexical identity audit only. Correct membership does not prove a cited relation supports the claim; shorthand/ranges need manual review.'},
        'limits':'Input/event integrity and literal citation membership; not blind evaluation, pretraining exclusion or semantic/path-feasibility validation.',
    }
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['all_integrity_checks_passed'] else 1


if __name__=='__main__':
    sys.exit(main())
