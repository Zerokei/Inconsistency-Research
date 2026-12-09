"""Isolated, one-packet evaluation of the frozen Taint reviewer with source proofs."""
import argparse
import fcntl
import gzip
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
SMT = EXP / '187-caller-independent-write'
TAINT = EXP / '182-business-config-compiler-facts'
sys.path.insert(0, str(EXP / '181-business-config-e2e'))
from e2e import SCHEMA, classify, transport

def material():
    proof = transport.read(SMT / 'result.json')
    key = proof['entry_key']
    prior = transport.read(SMT / 'manifest.json')
    assert key == prior['entry_key']
    for name in ('result.json','../185-aggregate-address-writes/inputs.json.gz'):
        assert transport.digest(SMT / name) == prior['sha256'][name]
    packet = json.loads(gzip.decompress((EXP / '185-aggregate-address-writes/inputs.json.gz').read_bytes()))[key]
    assert {field['write'] for field in packet['observations']['fields']} == {r['write'] for r in proof['proofs']}
    packet['source_proofs'] = proof['proofs']
    cfg = transport.read(TAINT / 'manifest.json')
    prompt = (TAINT / 'prompt.txt').read_text()
    body = transport.encode(transport.payload(packet,prompt,cfg,SCHEMA))
    return key, packet, body, dict(experiment=188, registry_version=237,
        registry_sha256=prior['registry_sha256_uncompressed'], source_sha256=proof['source_sha256'],
        entry_key=key, model=cfg['model'], effort=cfg['effort'], max_output_tokens=cfg['max_output_tokens'],
        question='Does an independent Taint review identify the selected business configuration write?',
        selection='One specified development entry retained by the source proof. No Decider inference, labels, reports, chain observations or historical verdicts.',
        budget={'taint':1,'decider':0,'semantic_retries':0},
        scoring='Match the specified outer entry, authorization root and downstream business use. A different issue at that entry does not count as recovery of this root.',
        taint_prompt_sha256=transport.digest(TAINT / 'prompt.txt'), proof_sha256=transport.digest(SMT / 'result.json'),
        request_sha256=transport.sha(body))

def main(mode):
    key, packet, body, manifest = material()
    manifest_path = HERE / 'manifest.json'
    if mode == 'freeze' and not manifest_path.exists():
        transport.write_once(manifest_path, manifest)
    assert transport.read(manifest_path) == manifest
    if mode == 'freeze':
        return
    transport.HERE = HERE
    if mode == 'run':
        (HERE / 'receipts').mkdir(exist_ok=True)
    with manifest_path.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        receipt = transport.request(key,'taint',body,mode == 'verify')
        result = classify(receipt,packet)
        if result['status'] != 'completed':
            raise SystemExit('Taint status: '+result['status'])
        if mode == 'run' and not (HERE / 'result.json').exists():
            transport.write_once(HERE / 'result.json',result)
        assert transport.read(HERE / 'result.json') == result
        print(json.dumps(result,ensure_ascii=False))

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['freeze','run','verify'])
    main(parser.parse_args().mode)
