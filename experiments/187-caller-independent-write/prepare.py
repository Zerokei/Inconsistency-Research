"""Offline Task Builder -> source-level SMT -> Perplexity Decisions packet."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
BUILDER = HERE.parent / '186-business-config-decider'
MANIFEST = json.loads((HERE / 'manifest.json').read_bytes())
spec = importlib.util.spec_from_file_location('builder186', BUILDER / 'prepare.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def prepare(key):
    cohort, neutral = builder.build()
    previous = neutral[key]
    baseline = hashlib.sha256(builder.encoded(previous)).hexdigest()
    if baseline != builder.read(BUILDER / 'cohort.json')[key]['request_sha256']:
        raise ValueError('Task Builder output differs from frozen neutral input')
    enriched = subprocess.run(
        ['node', str(HERE / 'stage.cjs')],
        input=builder.encoded({'source': cohort[key]['source'], 'state': previous['state']}),
        capture_output=True, check=False,
    )
    if enriched.returncode:
        raise RuntimeError(enriched.stderr.decode())
    state = json.loads(enriched.stdout)
    if {k:v for k,v in state.items() if k != 'source_proofs'} != previous['state']:
        raise ValueError('source evidence changed in SMT stage')
    packet = {**previous, 'state':state}
    return packet, {
        'source_sha256':cohort[key]['source'], 'entry_key':key,
        'compiler':state['compiler_entry']['solc'],
        'solver':subprocess.check_output(['z3','-version'],text=True).strip(),
        'upstream_request_sha256':baseline,
        'enriched_request_sha256':hashlib.sha256(builder.encoded(packet)).hexdigest(),
        'proofs':state['source_proofs'],
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['check','packet','verify'])
    parser.add_argument('--key', default=MANIFEST['entry_key'])
    args = parser.parse_args()
    if args.mode == 'verify':
        for path, expected in MANIFEST['sha256'].items():
            if hashlib.sha256((HERE / path).read_bytes()).hexdigest() != expected:
                raise ValueError('frozen artifact changed: ' + path)
    packet, proof = prepare(args.key)
    if args.mode == 'verify':
        if proof != builder.read(HERE / 'result.json'):
            raise ValueError('recomputed proof or input mismatch')
        print('Verified frozen artifacts, source proof and both packet identities.')
    else:
        print(builder.encoded(packet if args.mode == 'packet' else proof).decode(), end='')
