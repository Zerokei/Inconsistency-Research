"""Build neutral entry reviews, submit frozen requests, or verify receipts offline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sys

import httpx
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
ROOT = EXP.parent
sys.path.insert(0, str(EXP / '_shared'))
sys.path.insert(0, str(EXP / '200-taint-orphan-recovery'))
from src.detection import taint_budget
from recovery import submit

CHECKS = ('guard', 'phase', 'routes', 'effect')
VERDICTS = ('confirmed', 'refuted', 'unresolved')


def object_schema(fields):
    return dict(type='object', properties=fields, required=list(fields), additionalProperties=False)


def schema():
    string = dict(type='string')
    integer = dict(type='integer')
    citation = object_schema(dict(doc=integer, line=integer))
    check = object_schema(dict(status=dict(enum=['supported','contradicted','unknown'], type='string'),
                               reason=string, citations=dict(type='array', items=citation)))
    return object_schema(dict(operation=string, target=string, **dict.fromkeys(CHECKS, check),
                              alternative=string, assumptions=dict(type='array',items=string),
                              verdict=dict(type='string', enum=list(VERDICTS))))


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def registered(record):
    raw = (ROOT / record['path']).read_bytes()
    if digest(raw) != record['sha256']:
        raise ValueError('changed frozen file: ' + record['path'])
    return json.loads(raw)


def static_evidence(row):
    # Positive and negative static observations travel together; historical
    # classifier verdicts, labels and aggregate scores stay with the evaluator.
    fields = ('target','operation','authority_host','mechanism','binding','entry','checks',
              'required_field','effects','other_writers','peer_calls','alternative_selector_sites',
              'host_unknown','target_unknown','call','sender','receiver','required','caller_effects','solver')
    facts = {k: row[k] for k in fields if k in row}
    facts['operation'] = row.get('operation', row['target'])
    facts['observations'] = row['review']
    facts['additional_analysis'] = row.get('final_review', {})
    return facts


def documents(case, packet, static, manifest):
    sources = dict(enumerate(packet['units']))
    if 'compilation' in static:
        cfg = manifest['compiler_context']
        extra = registered(cfg['bundle'])['sources']
        if {p:digest(v['content'].encode()) for p,v in extra.items()} != cfg['source_sha256']:
            raise ValueError('import digest mismatch')
        roots = [str(Path(p).relative_to(f'datasets/test_cases/{case}/buggy'))
                 for p in manifest['samples'][case]['sources']]
        deps = {p.removeprefix('buggy/'): v['content'] for p,v in extra.items()}
        context = dict(roots=roots, entry=cfg['case_entry'].removeprefix('buggy/'), dependencies=deps)
        for doc, name in static['compilation']['source_map'].items():
            i = int(doc)
            if i in sources:
                assert roots[i] == name
            else:
                sources[i] = deps[name]
        packet = {**packet, 'compiler_context':context}
    if digest(json.dumps(packet).encode()) != static['packet_sha256']:
        raise ValueError('static receipt differs from model source or instance graph')
    # Keep actual line numbers, including lines of NatSpec. Omitting blank lines
    # reduces wire size without removing executable code or project documentation.
    return {str(i): '\n'.join(f'{n} {line}' for n,line in enumerate(raw.splitlines(),1) if line.strip())
            for i, raw in sorted(sources.items())}


def jobs():
    m = read(HERE / 'manifest.json')
    loader = runpy.run_path(str(EXP / '254-call-identity-reachability/run.py'))['packets']
    loader.__globals__['HERE'] = HERE
    result = {}
    for case, packet in loader():
        src = m['static'][case]
        static = registered(src)[src['key']]
        docs = documents(case, packet, static, m)
        for n, row in enumerate(static['records']):
            facts = static_evidence(row)
            payload = dict(instances=packet['instances'], bindings=packet['edges'],
                           candidate=facts, docs=docs)
            if 'compilation' in static:
                payload['resolved_library_calls'] = static['compilation']['library_calls']
            request = dict(model=m['model'], reasoning={'effort':m['reasoning']}, tools=m['tools'],
                           store=m['store'], instructions=(HERE/'prompt.txt').read_text(),
                           input=json.dumps(payload, ensure_ascii=False, separators=(',',':')),
                           text={'format':{'type':'json_schema','name':'identity_reachability',
                                           'strict':True,'schema':schema()}})
            body = taint_budget.prepare_request(json.dumps(request,ensure_ascii=False).encode())
            result[f'{case}/{n}'] = body, facts, docs
    if len(result) != m['budget']['unique_taint']:
        raise ValueError('static handoff population changed')
    return result


def freeze(path, data):
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(data)
    if path.read_bytes() != data:
        raise ValueError('frozen artifact changed: ' + path.name)


def wire_index(tasks, create):
    content = {name:digest(body) for name,(body,_,_) in tasks.items()}
    path = HERE/'requests.json'
    if create:
        freeze(path, (json.dumps(content,indent=2)+'\n').encode())
    if content != read(path):
        raise ValueError('request fingerprint changed')
    for name,(body,_,_) in tasks.items():
        taint_budget.check_request(body, content[name])
    return content


def validate(answer, facts, docs):
    if any(answer[k] != facts[k] for k in ('operation','target')):
        raise ValueError('response operation mismatch')
    lines = {int(i):{int(s.split(' ',1)[0]) for s in doc.splitlines()} for i,doc in docs.items()}
    states = []
    for k in CHECKS:
        check = answer[k]
        if check['status'] not in ('supported','contradicted','unknown') or not check['reason'].strip():
            raise ValueError('invalid obligation')
        if not check['citations'] and check['status'] != 'unknown':
            raise ValueError('positive or contrary evidence needs a citation')
        for ref in check['citations']:
            if ref['line'] not in lines.get(ref['doc'],set()):
                raise ValueError('citation outside source')
        states.append(check['status'])
    expected = ('refuted' if 'contradicted' in states else
                'confirmed' if all(s=='supported' for s in states) else 'unresolved')
    if answer['verdict'] != expected or not answer['alternative'].strip():
        raise ValueError('inconsistent verdict or missing alternative')
    return answer


def outcome(key, facts, docs):
    path = HERE/'receipts'/f'{key}-taint.json'
    if not path.is_file():
        return dict(state='awaiting_taint', final_verdict=None)
    rec = read(path)
    if rec['request_sha256'] != key:
        raise ValueError('response hash mismatch')
    attempt = next((a for a in rec['attempts'] if a['state']=='received'),rec['attempts'][-1])
    state = attempt['state']
    if state != 'received':
        return dict(state=state, final_verdict=None, detail=attempt.get('error'))
    response = json.loads(attempt['raw_response'])
    if response['status'] != 'completed':
        return dict(state=response['status'], final_verdict=None, detail=response.get('incomplete_details'))
    try:
        value, = [c['text'] for item in response['output'] for c in item.get('content',[])
                  if c['type']=='output_text']
        answer = validate(json.loads(value), facts, docs)
    except (KeyError, ValueError, TypeError) as exc:
        return dict(state='invalid', final_verdict=None, detail=str(exc))
    return dict(state='completed', final_verdict=answer['verdict'], answer=answer)


def dispatch(tasks, workers):
    load_dotenv(ROOT/'.env')
    with httpx.Client(timeout=httpx.Timeout(360,connect=20),follow_redirects=False) as client:
        def send(item):
            name,(body,_,_) = item
            result = submit(body, HERE/'receipts',client,lambda:os.getenv('OPENAI_API_KEY'))
            print(name, result['state'], flush=True)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(send,tasks.items()))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('freeze','submit','inspect','verify'))
    cli.add_argument('--workers', type=int, choices=range(1,5), default=3)
    args = cli.parse_args()
    tasks = jobs()
    index = wire_index(tasks, args.action=='freeze')
    if args.action=='submit':
        dispatch(tasks,args.workers)
    rows = {name: dict(operation=facts['operation'], target=facts['target'],
                       **outcome(index[name],facts,docs)) for name,(_,facts,docs) in tasks.items()}
    for name,r in rows.items():
        print(name,r['target'],r['state'],r['final_verdict'],r.get('detail',''))
    if args.action=='inspect':
        print(json.dumps(rows,ensure_ascii=False))
    if args.action=='verify' and rows != read(HERE/'results.json'):
        raise ValueError('adjudication replay mismatch')
    if args.action=='submit' and all(r['state']=='completed' for r in rows.values()):
        freeze(HERE/'results.json',(json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode())


if __name__ == '__main__':
    main()
