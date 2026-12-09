"""Recover only when every API message has the exact same structured answer."""
from types import SimpleNamespace
import json
import trial
from freeze import HERE, digest, read, save_new

if __name__=='__main__':
    trial.m=read(HERE/'manifest.json')
    assert all(digest(HERE/k)==v for k,v in trial.m['artifacts'].items())
    trial.packets=read(HERE/'packets.json')
    trial.prompt=(HERE/'prompt.txt').read_text()
    trial.args=SimpleNamespace(retry_dns=False)
    trial.dest=HERE/'identical-messages'
    trial.dest.mkdir(exist_ok=True)
    for f in sorted((HERE/'receipts').glob('*-0.json')):
        r=read(f)
        if r['status']!='unknown' or r.get('response',{}).get('status')!='completed':
            continue
        replies=[''.join(c['text'] for c in o['content'] if c['type']=='output_text') for o in r['response']['output'] if o['type']=='message']
        if len(replies)<2 or len(set(replies))!=1:
            continue
        answer=json.loads(replies[0])
        assert set(answer)==set(trial.fields)
        save_new(trial.dest/f.name,dict(hash=r['hash'],status='completed',loaded=r['loaded'],answer=answer,original_receipt_sha256=digest(f),identical_messages=len(replies)))
        s,arm,_=f.stem.split('-')
        trial.run((s,arm))
