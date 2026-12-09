"""Materialize the full mechanical baseline; no project-specific symbol filters."""
import json
from pathlib import Path
here = Path(__file__).resolve().parent
for label, sample in [('A','sample-004'),('B','sample-071')]:
    store = next(here.parent.glob('22-*'))/'results/validation-stores-v1'/sample/'store'
    def records(kind):
        return [r for f in sorted((store/kind).glob('*.json')) for r in json.loads(f.read_text())['records']]
    catalog = json.loads((store/'catalog.json').read_text())
    funcs = {f['id']:f['canonical_name'] for f in catalog['function_index']}
    rel = {r['variable_ref']:r for r in records('state-relations')}
    rows = []
    for v in records('variables'):
        if v['origin'] != 'state':
            continue
        r = rel.get(v['id'], {})
        rows.append(dict(variable=v['name'], type=v['type'], declaration=v['source_ref'],
                         readers=sorted({funcs[i] for i in r.get('reader_function_refs',[])}),
                         writers=sorted({funcs[i] for i in r.get('writer_function_refs',[])})))
    (here/f'{label}.static.json').write_text(json.dumps(rows,indent=2)+'\n')
