"""Read-only comparison of the original protected files; append a research report."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    destination=args.output.resolve()
    if not destination.is_relative_to(RUN):
        raise ValueError('Verification report must remain in the independent run')
    start=RUN/'reference/protected-files.start.json'
    source=json.loads(start.read_text())
    changed=[];missing=[];total=0
    for row in source['files']:
        path=ROOT/row['path']
        if not path.is_file():
            missing.append(row['path']);continue
        body=path.read_bytes();total+=len(body)
        actual=hashlib.sha256(body).hexdigest()
        if actual!=row['sha256'] or len(body)!=row['bytes']:
            changed.append({'path':row['path'],'before_sha256':row['sha256'],'after_sha256':actual,
                            'before_bytes':row['bytes'],'after_bytes':len(body)})
    report={'checked_at':datetime.now(timezone.utc).isoformat(),'comparison':'All 2690 files captured before research; no source file is written or restored by this verifier.',
            'reference_sha256':hashlib.sha256(start.read_bytes()).hexdigest(),
            'files_planned':len(source['files']),'bytes_checked':total,
            'changed':changed,'missing':missing,'unchanged':len(source['files'])-len(changed)-len(missing),
            'passed':not changed and not missing,
            'limit':'This hash comparison is for the captured existing files. Separate Git/path-scope inspection records added files; external user changes must never be reverted to force this check to pass.'}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in {'changed','missing'}}))
    return 0 if report['passed'] else 1

if __name__=='__main__':
    raise SystemExit(main())
