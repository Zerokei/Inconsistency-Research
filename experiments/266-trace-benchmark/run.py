"""Run upstream TRACE stages with a receipt-preserving OpenAI transport."""
import argparse
import gzip
import hashlib
import inspect
import json
import os
import re
import subprocess
import sys
from contextlib import redirect_stdout
from unittest.mock import patch
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLAN = json.loads((HERE / 'manifest.json').read_text())
UP = Path(os.getenv('TRACE_UPSTREAM', '/private/tmp/trace179-upstream'))
VENV = Path(os.getenv('TRACE_VENV', '/private/tmp/trace179-venv'))
BASE = Path(os.getenv('TRACE_WORK', '/private/tmp/trace266-native'))
SOLC_STORE = VENV / '.solc-select/artifacts'


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def receipt_dir(alias):
    return HERE / 'receipts' / alias


def transport(alias):
    folder = receipt_dir(alias)
    folder.mkdir(parents=True, exist_ok=True)

    def get_response(prompt):
        caller = inspect.currentframe().f_back
        where = caller.f_locals
        path = where.get('file_path') or where['filepath']
        attempt = where.get('times', where.get('no_code_output', 0))
        stage = caller.f_code.co_name
        body = dict(model=PLAN['model'], input=[dict(role='user', content=prompt)],
                    max_output_tokens=PLAN['max_output_tokens'], store=False)
        encoded = json.dumps(body, ensure_ascii=False).encode()
        key = sha(json.dumps([stage, path, attempt, sha(encoded)]).encode())
        stem = folder / key
        payload = stem.with_suffix('.json.gz')
        if not payload.exists():
            if '--online' not in sys.argv:
                raise RuntimeError(f'missing receipt for {stage}: {path}')
            if len(prompt.encode()) > PLAN['max_input_bytes_per_call']:
                raise RuntimeError('input budget exceeded')
            if len(list(folder.glob('*.request.gz'))) >= PLAN['call_limits'][alias]:
                raise RuntimeError('request budget reached')
            request = dict(stage=stage, path=path, attempt=attempt, sha256=sha(encoded), request=body)
            journal = stem.with_suffix('.request.gz')
            retry = stem.with_suffix('.dns-failure')
            if journal.exists():
                if not retry.exists() or json.loads(gzip.decompress(journal.read_bytes())) != request:
                    raise RuntimeError('unresolved previous dispatch')
                retry.unlink()
            else:
                with journal.open('xb') as pending:
                    pending.write(gzip.compress(json.dumps(request, ensure_ascii=False).encode(), mtime=0))
            secret = os.getenv('OPENAI_API_KEY')
            if not secret:
                for line in (ROOT / '.env').read_text().splitlines():
                    if line.startswith('OPENAI_API_KEY='):
                        secret = line.partition('=')[2].strip().strip('"').strip("'")
                        break
            if not secret:
                raise RuntimeError('OpenAI key unavailable')
            try:
                response = requests.post('https://api.openai.com/v1/responses',
                                         headers={'Authorization': f'Bearer {secret}'}, json=body,
                                         timeout=(15, 130), allow_redirects=False)
            except requests.ConnectionError as error:
                if 'Failed to resolve' in str(error):
                    retry.write_text('DNS lookup failed before opening a connection.\n')
                raise
            raw = response.content
            temporary = stem.with_suffix('.partial')
            temporary.write_bytes(gzip.compress(raw, mtime=0))
            temporary.replace(payload)
            print(stage, path, 'HTTP', response.status_code, flush=True)
        result = json.loads(gzip.decompress(payload.read_bytes()))
        if result.get('status') != 'completed':
            raise RuntimeError(f"provider status {result.get('status')} / {(result.get('error') or {}).get('code')}")
        answer = ''.join(part['text'] for msg in result['output'] if msg['type'] == 'message'
                         for part in msg['content'] if part['type'] == 'output_text')
        if not answer:
            raise RuntimeError('no model output')
        if stage == 'SensFuncIdentify':
            block = re.search(r'```json(.*?)```', answer, re.S)
            if block:
                names = json.loads(block[1]).get('functions', [])
                if any(not re.fullmatch(r'[A-Za-z_$][\w$]*', f['name']) for f in names):
                    raise ValueError('unsafe generated file name')
        return answer

    return get_response


def prepare(sample):
    for name, checksum in PLAN['upstream_sources'].items():
        assert sha((UP / 'src' / name).read_bytes()) == checksum
    work = BASE / sample['alias']
    work.mkdir(parents=True, exist_ok=True)
    os.chdir(work)
    select = work / 'compiler/.solc-select'
    select.mkdir(parents=True, exist_ok=True)
    if not (select / 'artifacts').exists():
        (select / 'artifacts').symlink_to(SOLC_STORE)
    os.environ['VIRTUAL_ENV'] = str(select.parent)
    os.environ.pop('SOLC_VERSION', None)
    native = work / 'compiler/bin'
    native.mkdir(parents=True, exist_ok=True)
    os.environ['PATH'] = os.pathsep.join([str(native), str(VENV / 'bin'), os.environ['PATH']])
    sys.path.insert(0, str(UP / 'src'))
    sys.path.insert(0, str(ROOT / 'misc/dataset-workbench'))
    from source_target_scope import require_scope_coverage
    for file in sample['files']:
        source = (ROOT / file['path']).read_bytes()
        assert sha(source) == file['sha256'] and file['target_scope'] is None
        require_scope_coverage(source, file['target_scope'])
        dest = Path('target/repo') / sample['alias'] / file['name']
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source)
    import API_call
    API_call.get_response = transport(sample['alias'])
    return work


def run_candidates(work, directory, stage):
    """Isolate failures per file while keeping all successful upstream decisions."""
    import dapp_analyze as trace
    import vul_detect
    import static_analysis

    candidates = sorted(Path(directory).rglob('*.sol'))
    walk = os.walk
    native_run = subprocess.run
    chain = vul_detect.build_chain_from_edges

    def checked_run(cmd, *args, **kwargs):
        if cmd[:2] == ['solc-select', 'use']:
            version = cmd[2]
            if not version or not (SOLC_STORE / f'solc-{version}' / f'solc-{version}').is_file():
                raise SystemExit(f'compiler unavailable: {version}')
            kwargs['check'] = True
            # Use the exact installed executable for solc and Slither subprocesses.
            # The solc-select 1.0.4 Rosetta probe fails in a restricted macOS shell.
            binary = work / 'compiler/bin/solc'
            target = SOLC_STORE / f'solc-{version}' / f'solc-{version}'
            if not binary.is_symlink() or binary.readlink() != target:
                binary.unlink(missing_ok=True)
                binary.symlink_to(target)
        kwargs.setdefault('timeout', 50)
        return native_run(cmd, *args, **kwargs)

    def checked_chain(edges, start):
        successors, visited = dict(edges), set()
        node = start
        while node in successors:
            if node in visited:
                raise RuntimeError('reachable cycle in upstream CFG traversal')
            visited.add(node)
            node = successors[node]
        return chain(edges, start)

    for candidate in candidates:
        log = Path('logs') / stage / candidate.with_suffix('.log')
        log.parent.mkdir(parents=True, exist_ok=True)
        state = log.with_suffix('.json')
        if state.exists():
            continue

        def only_candidate(path, *args, **kwargs):
            if str(path) == directory:
                return iter([(str(candidate.parent), [], [candidate.name])])
            return walk(path, *args, **kwargs)

        observed = {}
        original_detect = vul_detect.detect

        def observe(contract, mode):
            def on_return(frame, event, result):
                if frame.f_code is original_detect.__code__ and event == 'return':
                    observed.update(return_line=frame.f_lineno, returned=result,
                                    modifiers=[m.get_name() for m in frame.f_locals.get('modifiers', [])])
            sys.setprofile(on_return)
            try:
                return original_detect(contract, mode)
            finally:
                sys.setprofile(None)

        try:
            with log.open('w') as output, redirect_stdout(output), patch.object(os, 'walk', only_candidate), \
                    patch.object(subprocess, 'run', checked_run), patch.object(vul_detect, 'build_chain_from_edges', checked_chain), \
                    patch.object(static_analysis, 'detect', observe):
                if stage == 'reflect':
                    trace.SelfReflection(directory)
                else:
                    trace.StaticAnalysis(directory, 'dapp')
            outcome = {'completed': True}
        except (RuntimeError, SystemExit, subprocess.SubprocessError, ValueError, IndexError, KeyError) as error:
            outcome = {'completed': False, 'error': str(error)}
        if observed:
            outcome['decision'] = observed
        state.write_text(json.dumps(outcome))
        print(stage, candidate.stem, outcome, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['identify', 'complete', 'reflect', 'static'])
    parser.add_argument('alias', choices=[s['alias'] for s in PLAN['samples']])
    parser.add_argument('--online', action='store_true')
    args = parser.parse_args()
    sample = next(s for s in PLAN['samples'] if s['alias'] == args.alias)
    work = prepare(sample)
    import dapp_analyze as trace
    path = 'repo/' + args.alias
    if args.stage == 'identify':
        trace.SensFuncIdentify('target/' + path)
        trace.SensFuncExtract('sens_sig_res/' + path)
    elif args.stage == 'complete':
        trace.CodeCompletion('sens_code/' + path)
    else:
        run_candidates(work, 'sol_code/' + path, args.stage)


if __name__ == '__main__':
    main()
