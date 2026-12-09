"""Compile the September Maia profile offline using the frozen receipt collection."""
import argparse
import gzip
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from sample import BASE, HERE, SEPTEMBER, inputs, profile_table, read
import run_cohort as cli


def run(work):
    lock, previous = inputs()
    assert SEPTEMBER not in previous and cli.implementation() == lock['implementation_sha256']
    cache = work / 'cache'
    cli.receipts(cache)
    hashes = read(BASE / 'artifacts.json')
    for receipt in (BASE / 'receipts').glob('*/*.json'):
        assert cli.digest(receipt.read_bytes()) == hashes[str(receipt.relative_to(BASE))]
        target = cache / receipt.parent.name / receipt.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(receipt, target)
    project, index = SEPTEMBER.rsplit('--', 1)
    profile = profile_table()[project, int(index)]
    with TemporaryDirectory() as temporary:
        result, missing = cli.compile_profile(SEPTEMBER, profile, cache, Path(temporary))
    assert not missing
    assert all(q['choice'] in ('yes', 'no') and q['status'] == 'cache' for q in result['semantic_requests'])
    cli.baseline.validate_profile(result, profile, lock)
    cli.atomic(HERE / 'september.json.gz', gzip.compress(cli.canonical(result), mtime=0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('work', type=Path)
    run(parser.parse_args().work)
