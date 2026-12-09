"""Read-only verification of frozen inputs, receipts, candidate outcomes and evaluation."""
import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'misc/dataset-workbench'))
from evaluation_references import digest as reference_digest


def read(path):
    if path.suffix == '.gz':
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    plan = read(HERE / 'manifest.json')
    snapshot = gzip.decompress((ROOT / plan['snapshot']).read_bytes())
    assert sha(snapshot) == plan['registry_sha256']
    cases = {r['case_id']:r for r in json.loads(snapshot)['cases']}
    all_usage = Counter()
    score = read(HERE / 'results.json')
    for sample, evaluation in zip(plan['samples'], score['cases'], strict=True):
        alias = sample['alias']
        artifacts = read(HERE / (alias + '.json.gz'))
        case = cases[sample['case']]
        assert (alias, sample['case']) == (evaluation['alias'], evaluation['case'])
        reference = ROOT / case['directory'] / 'description/assets/evaluation-reference.json'
        assert reference_digest(read(reference)) == case['evaluation_reference']['sha256']
        assert evaluation['finding'] in {row['id'] for row in read(reference)['findings']}
        for source in sample['files']:
            assert sha((ROOT / source['path']).read_bytes()) == source['sha256']
        receipts = HERE / 'receipts' / alias
        requests = sorted(receipts.glob('*.request.gz'))
        assert len(requests) == len(list(receipts.glob('*.json.gz'))) <= plan['call_limits'][alias]
        stages, usage = Counter(), Counter()
        for p in requests:
            record = read(p)
            body = record['request']
            assert record['sha256'] == sha(json.dumps(body, ensure_ascii=False).encode())
            compound = [record['stage'], record['path'], record['attempt'], record['sha256']]
            assert p.name.split('.')[0] == sha(json.dumps(compound).encode())
            assert body['model'] == plan['model'] and body['max_output_tokens'] == plan['max_output_tokens']
            assert len(body['input']) == 1 and body['input'][0]['role'] == 'user'
            output = read(p.with_suffix('').with_suffix('.json.gz'))
            assert output['status'] == 'completed' and output['model'] == score['model_snapshot']
            stages[record['stage']] += 1
            usage.update({k:output['usage'][k] for k in ('input_tokens','output_tokens')})
            usage['cached_tokens'] += output['usage']['input_tokens_details']['cached_tokens']
            if record['stage'] == 'SensFuncIdentify':
                relative = Path(record['path']).relative_to('target/repo/' + alias)
                source = next(s for s in sample['files'] if s['name'] == str(relative))
                assert body['input'][0]['content'].endswith((ROOT / source['path']).read_text())
                raw_answer = ''.join(part['text'] for msg in output['output'] if msg['type']=='message'
                                     for part in msg['content'] if part['type']=='output_text')
                assert raw_answer == artifacts['sens_sig_res/repo/' + alias + '/' + str(relative.with_suffix('.txt'))]
        assert dict(stages) == evaluation['calls'] and dict(usage) == evaluation['tokens']
        all_usage.update(usage)
        rows = evaluation['candidates']
        assert len(rows) == len([k for k in artifacts if k.endswith('.res')])
        assert len(rows) == len([k for k in artifacts if k.endswith('.code')])
        for row in rows:
            target = row['target']
            decision = json.loads(artifacts['logs/static/sol_code/' + target + '.json'])['decision']
            assert row['return_line'] == decision['return_line'] and row['modifiers'] == decision['modifiers']
            assert row['result'] == artifacts['result/' + target + '.res'] == 'Secure'
            assert 'Pass compilation.' in artifacts['logs/reflect/sol_code/' + target + '.log']
            assert sha(artifacts['sol_code/' + target + '.sol'].encode()) == row['generated_sha256']
            assert sha(artifacts['sens_code/' + target + '.code'].encode()) == row['snippet_sha256']
        assert evaluation['root_hit'] is False and evaluation['entry_hit'] is False
    assert score['tokens'] == dict(all_usage)
    assert (score['TP'], score['FN'], score['FP'], score['alerts'], score['precision']) == (0, 2, 0, 0, None)
    control = read(HERE / 'control.json')
    assert sha((ROOT / control['source']).read_bytes()) == control['sha256']
    assert control['result'] == control['observation']['decision']['returned'] == 'State variable modification without permission control.'
    for line in (HERE / 'SHA256SUMS').read_text().splitlines():
        checksum, name = line.split('  ', 1)
        assert sha((HERE / name).read_bytes()) == checksum, name
    print('OK: registry, 3 inputs, 30 request/response pairs, 23 native decisions, 2 GT evaluations, archive hashes.')


if __name__ == '__main__':
    verify()
