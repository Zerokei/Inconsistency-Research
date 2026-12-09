"""Join the third arm to registered evidence for post-detection review."""
import argparse
import json
from pathlib import Path
from settings import ARM
from evaluation import build


def panels():
    rows = build()
    for case in rows:
        for warning in case['warnings']:
            warning['generated'] = str((ARM / 'generated' / (warning['key'] + '.json.gz')).resolve())
    return rows


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    rows = panels()
    temp = args.out.with_suffix('.tmp')
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
    temp.replace(args.out)
    print(len(rows), 'cases;', sum(len(row['warnings']) for row in rows), 'case warnings')
