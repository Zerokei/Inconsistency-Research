"""Rebuild the five frozen source/IR pairs or analyze one self-contained Solidity file."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from render import markdown


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def frozen_cases(manifest):
    registry = gzip.decompress((HERE / manifest['registry']).read_bytes())
    if sha256(registry) != manifest['registry_sha256']:
        raise ValueError('Frozen registry digest mismatch')
    registry = json.loads(registry)
    if registry['registry_version'] != manifest['registry_version']:
        raise ValueError('Frozen registry version mismatch')
    by_id = {row['case_id']: row for row in registry['cases']}
    for sample in manifest['samples']:
        case = by_id[sample['case_id']]
        path = sample['source']['path']
        if not path.startswith(f"{case['directory']}/buggy/") or not path.startswith('datasets/test_cases/'):
            raise ValueError(f'Unregistered buggy source: {path}')
        registered = [row for row in case['source_files'] if row['path'] == path]
        if len(registered) != 1 or registered[0]['sha256'] != sample['source']['sha256']:
            raise ValueError(f'Frozen source differs from registry: {path}')
        if registered[0].get('target_scope') != sample['source']['target_scope']:
            raise ValueError(f'Source target scope differs from registry: {path}')
        if sample['source']['target_scope'] is not None:
            raise ValueError(f'Source target scope requires explicit handling: {path}')
        if (registered[0].get('source_provenance') == 'public-reproduction' or
                'public-reproduction' in registered[0].get('source_flags', [])):
            raise ValueError(f'Source is a public reproduction: {path}')
    return {sample['id']: sample for sample in manifest['samples']}


def run_sample(sample, bounds, registry_version=None):
    source = sample['source']
    raw = (ROOT / source['path']).read_bytes()
    if sha256(raw) != source['sha256']:
        raise ValueError(f"Source digest mismatch: {source['path']}")
    request = {
        'source': raw.decode('utf-8'),
        'compiler_version': sample['compiler_version'],
        'target': sample['target'],
        'bounds': bounds,
    }
    process = subprocess.run(
        ['node', str(HERE / 'cli.cjs')], input=encoded(request), capture_output=True,
    )
    if process.returncode:
        raise ValueError(f"{source['path']}: {process.stderr.decode().strip()}")
    compiled = json.loads(process.stdout)
    if sample['compiler_version'] and compiled['compiler'].split('+')[0] != sample['compiler_version']:
        raise ValueError(f"Compiler version mismatch: {compiled['compiler']}")
    packet = {
        'schema_version': '218-source-ir-v1',
        'sample': {'id': sample['id'], 'case_id': sample['case_id'], 'target': sample['target']},
        'registry_version': registry_version,
        'source': source,
        **compiled,
    }
    return packet


def write_artifact(path, data):
    try:
        with path.open('xb') as stream:
            stream.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError(f'Output exists with different bytes: {path}. Use a fresh output directory.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--case', type=int, action='append', help='Frozen sample number; repeat to select several')
    parser.add_argument('--source', type=Path, help='One self-contained UTF-8 Solidity file')
    parser.add_argument('--contract', help='Execution contract, including inherited functions')
    parser.add_argument('--signature', help='Canonical signature, e.g. burn(address,uint256)')
    parser.add_argument('--compiler', help='Local solc version for --source; defaults to a compatible build')
    args = parser.parse_args()
    if args.source:
        if args.case or not args.contract or not args.signature:
            parser.error('--source requires --contract and --signature and cannot be combined with --case')
        name, opening, _ = args.signature.partition('(')
        if not opening or not name.isidentifier() or not args.signature.endswith(')'):
            parser.error('--signature must include the function name and canonical parameter types')
    elif args.contract or args.signature or args.compiler:
        parser.error('--contract, --signature and --compiler require --source')

    try:
        manifest = json.loads((HERE / 'manifest.json').read_bytes())
        if args.source:
            path = args.source.resolve()
            source = {
                'path': str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
                'sha256': sha256(path.read_bytes()),
                'target_scope': None,
            }
            samples = [{
                'id': None, 'case_id': None, 'slug': 'function', 'source': source,
                'target': {'contract': args.contract, 'function': name, 'signature': args.signature},
                'compiler_version': args.compiler,
            }]
            registry_version = None
        else:
            cases = frozen_cases(manifest)
            ids = list(dict.fromkeys(args.case)) if args.case else cases
            missing = set(ids) - cases.keys()
            if missing:
                raise ValueError('Unknown frozen sample number: ' + ', '.join(map(str, sorted(missing))))
            samples = [cases[number] for number in ids]
            registry_version = manifest['registry_version']
        output = [
            (sample['slug'], run_sample(sample, manifest['bounds'], registry_version)) for sample in samples
        ]
        artifacts = {}
        for slug, packet in output:
            artifacts[f'{slug}.json'] = encoded(packet)
            artifacts[f'{slug}.md'] = markdown(packet, f'{slug}.json').encode('utf-8')
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, data in artifacts.items():
            path = args.output_dir / name
            if path.exists() and path.read_bytes() != data:
                raise ValueError(f'Output exists with different bytes: {path}. Use a fresh output directory.')
        for name, data in artifacts.items():
            path = args.output_dir / name
            write_artifact(path, data)
            print(path)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    sys.exit(main())
