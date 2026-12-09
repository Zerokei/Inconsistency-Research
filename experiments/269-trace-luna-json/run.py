"""Use the frozen downstream implementation with an isolated arm directory."""
import argparse
import runpy
import sys
from pathlib import Path

import settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['generate','classify','repair_environment','evaluation','score'])
    args, rest = parser.parse_known_args()
    script = settings.PARENT / (args.stage + '.py')
    # run the pool entry point locally so spawned processes import 269's settings
    sys.argv = [str(script), *rest]
    if args.stage == 'classify':
        import classify
        import time
        from concurrent.futures import ProcessPoolExecutor
        p = argparse.ArgumentParser()
        p.add_argument('--workers', type=int, default=3)
        p.add_argument('--watch', action='store_true')
        options = p.parse_args(rest)
        with ProcessPoolExecutor(options.workers) as pool:
            while True:
                tasks = []
                for source in sorted((settings.ARM / 'generated').glob('*.json.gz')):
                    target = settings.ARM / 'static' / source.name
                    if not target.exists():
                        tasks.append(source)
                    else:
                        row = classify.read(target)
                        if classify.retry_static(row) or row['generation'] != classify.read(source)['status']:
                            tasks.append(source)
                if tasks:
                    print('queued', len(tasks), flush=True)
                    for _ in pool.map(classify.classify, tasks): pass
                if not options.watch or (not tasks and (settings.ARM/'generation-finished.json').exists()):
                    return
                if not tasks: time.sleep(5)
    else:
        runpy.run_path(str(script), run_name='__main__')


if __name__ == '__main__':
    main()
