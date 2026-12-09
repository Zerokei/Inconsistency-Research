"""Replay the four frozen legitimate control identities under the mint-only rules."""
import json
from count import BASE, HERE, inspect, encoded
from prepare import analyze

def controls():
    cohort=json.loads((BASE/'cohort.json').read_bytes())
    inputs={u['sha']:u for u in json.loads((BASE/'dev-sources.json').read_bytes())}
    oracle=json.loads((BASE/'evaluation.json').read_bytes())
    seen={}
    result=[]
    for control in oracle['controls']:
        r=cohort[control['key']]
        unit=inputs[r['source']]
        if unit['sha'] not in seen:
            seen[unit['sha']]=inspect(unit,analyze((unit,False)))
        entry=next(e for e in seen[unit['sha']] if (e['host'],e['signature'])==(r['host'],r['signature']))
        assert not entry['external'] and 'open' not in entry['local']
        result.append(dict(key=control['key'],signature=entry['signature'],host=entry['host'],local=entry['local'],
                           external=entry['external']))
    return result

if __name__=='__main__':
    raw=encoded(controls())
    out=HERE/'controls.json'
    if out.exists():
        assert raw==out.read_bytes()
    else:
        out.write_bytes(raw)
