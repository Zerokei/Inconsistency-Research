"""Replay verified identification receipts through the single format fallback."""
import hashlib
import json
import re
from unittest.mock import patch

from settings import ARM, PARENT, PLAN
import identify
from transport import read, response_text


def accept_raw_json(answer):
    if re.search(r'```json(.*?)```', answer, re.S):
        return answer
    body = json.loads(answer)
    if not isinstance(body, dict) or not isinstance(body.get('functions'), list):
        raise ValueError('Expected a functions array')
    for entry in body['functions']:
        if not isinstance(entry, dict) or not isinstance(entry.get('name'), str):
            raise ValueError('Invalid function entry')
    # Pass the unchanged JSON to the original extractor through its native envelope.
    return '```json\n' + answer + '\n```'


def replay():
    original = PARENT / 'gpt-6-luna'
    unique = set()
    files = {}
    audit = json.loads((original / 'format-audit.json').read_text())
    for ident, source in PLAN['sources'].items():
        old = read(original / 'files' / (ident + '.json.gz'))

        def cached(stage, prompt):
            key = old['request']
            receipt = read(original / 'receipts' / key[:2] / (key + '.json.gz'))
            request = receipt['request']
            identity = json.dumps([stage, 0, request], sort_keys=True, ensure_ascii=False).encode()
            assert hashlib.sha256(identity).hexdigest() == key
            assert receipt['stage'] == stage == 'SensFuncIdentify' and receipt['attempt'] == 0
            assert receipt['http'] == 200 and receipt['response']['model'] == PLAN['model']
            assert request['input'] == [dict(role='user', content=prompt)]
            assert request['model'] == PLAN['model'] and request['reasoning']['effort'] == PLAN['reasoning']
            return key, accept_raw_json(response_text(receipt['response']))

        with patch.object(identify, 'call', cached):
            identify.one((ident, source))
        new = read(ARM / 'files' / (ident + '.json.gz'))
        if old['status'] == 'upstream_path_filter':
            assert new == old
        else:
            assert new['status'] == 'complete' and new['request'] == old['request']
            assert len(new['candidates']) == audit['files'][ident]['eligible']
            unique.add(old['request'])
        files[ident] = len(new['candidates'])
    result = dict(file_identities=len(files), source_receipts=len(unique), candidates=sum(files.values()),
                  identification_calls=0, original_totals=PLAN['prior_arm_usd'])
    dest = ARM / 'replay.json'
    dest.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    replay()
