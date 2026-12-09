"""Offline classifier control using a frozen positive from experiment 179."""
import json
import os
import tempfile
from pathlib import Path

import run


def control():
    previous = run.ROOT / 'experiments/179-trace-sc'
    sample = next(s for s in json.loads((previous / 'manifest.json').read_text())['samples'] if s['id'] == 9)
    row = next(r for r in json.loads((previous / 'results.json').read_text())['rows']
               if r['id'] == 9 and r['function'] == 'setCurves')
    source = (run.ROOT / sample['source']).read_bytes()
    assert run.sha(source) == sample['sha256']
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as directory:
        run.BASE = Path(directory)
        try:
            work = run.prepare(dict(alias='control', files=[]))
            folder = Path('sol_code/repo/control')
            folder.mkdir(parents=True)
            (folder / 'setCurves.sol').write_bytes(source)
            run.run_candidates(work, str(folder), 'static')
            result = Path('result/repo/control/setCurves.res').read_text()
            assert result == row['result'] == 'State variable modification without permission control.'
            record = dict(source=sample['source'], sha256=sample['sha256'], compiler=row['version'],
                          mode='dapp', function='setCurves', result=result,
                          observation=json.loads(Path('logs/static/sol_code/repo/control/setCurves.json').read_text()))
            print(json.dumps(record, ensure_ascii=False))
            return record
        finally:
            os.chdir(original)


if __name__ == '__main__':
    control()
