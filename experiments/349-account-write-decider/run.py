"""Prepare neutral questions, or replay the experiment from fixed source and receipts."""
import argparse
from collections import Counter
import math

from arithmetic import Functions, WriteProbe
from panel import HERE, PANEL, ROOT, canonical, compile_units, digest, profile_table, read, source, write
from sample import inputs
from scanner import review
from scanner.routing_review import request_bytes


def identity(body):
    return digest(request_bytes('decider',body))


def receipt(body):
    key = identity(body)
    path = HERE/'receipts'/digest(canonical(body))/(key+'.json')
    response = review.cached(path, body, key)
    if response is None:
        return None
    assert response['model'] == review.DEC_VERSION
    assert set(body['questions']) == set(response['answers'])
    for a in response['answers'].values():
        p = a['probabilities']
        assert a['type']=='choice' and set(p)=={'yes','no'} and a['choice'] in p
        assert all(type(v) in (float,int) and 0<=v<=1 for v in p.values())
        assert math.isclose(sum(p.values()),1,abs_tol=.001) and p[a['choice']]==max(p.values())
    return response


def replay():
    lock = read(HERE/'manifest.json')
    assert lock['panel']==PANEL
    for path, pinned in lock['question_files_sha256'].items():
        assert digest((HERE/path).read_bytes()) == pinned
    for k in ('cohort','source_profiles'):
        assert digest((ROOT/lock[k]).read_bytes())==lock[k+'_sha256']
    _,runs=inputs()
    questions, guard = read(HERE/'question.json'),read(HERE/'guard-question.json')
    packets, modes, all_rows = {},{},{}
    comparisons = {}
    static_examples = {}
    def register(context, qs, mode):
        body = dict(model=lock['model'], state=context, questions=qs)
        key=identity(body)
        if key not in packets:
            packets[key]=body
            modes[key]=[]
        if mode not in modes[key]:
            modes[key].append(mode)
        return key

    for name, file in PANEL.items():
        profile_name = 'formal-c4-backd' if name=='control' else name.rsplit('--',1)[0]
        profile = profile_table()[profile_name,1]
        pin = lock['profiles'][name]
        assert digest(canonical(profile))==pin['profile_sha256'] and pin['compiler']==profile['compiler']
        ast,src=compile_units(name)
        assert digest(src[file])==pin['unit_sha256']
        version=tuple(int(x) for x in profile['compiler']['version'].split('+')[0].split('.')[:2])
        funcs=Functions(ast,src,version >= (0,8))
        def answer(context):
            key=register(context,questions,'fallback')
            ans=receipt(packets[key])
            return key, ans and ans['answers']['difference']['choice']
        rows=sorted(WriteProbe(funcs,answer).rows(ast[file]),key=lambda r:tuple(map(int,r['span'])))
        prior={}
        if name in runs:
            for e in runs[name]['entries']:
                for d in e['decisions']:
                    site=d['site']
                    if site[0]==file:
                        prior.setdefault((site[3],site[4]),set()).add(d['kind'])
        for row in rows:
            start,size=map(int,row['span'])
            row['dev11_decisions']=sorted(prior.get((start,start+size),()))
            for v in row['alternatives']:
                if v.get('origin')=='static' and v['sign'] not in static_examples:
                    # Audit the first standalone positive and negative body, only after the primary experiment.
                    match=next((i for i in funcs.cache if funcs.snippet(funcs.decls[i])[:2]==tuple(v['helper'])),None)
                    context=funcs.packet(match) if match else None
                    if context:
                        static_examples[v['sign']]=context
        all_rows[name]=rows
    for sign,context in static_examples.items():
        key=register(context,questions,'static_summary_audit')
        comparisons['difference_'+sign]=key
    context=static_examples['-']
    comparisons['bound_single']=register(context,guard,'shared_context')
    comparisons['both']=register(context,questions|guard,'shared_context')
    assert len(packets)<=lock['budget']['distinct_decider_requests']

    metrics={}
    for name,rows in all_rows.items():
        count=Counter()
        helpers=set()
        keys=set()
        for row in rows:
            vs=row['alternatives']
            count['writes']+=1
            if all(v['stage']=='direct' for v in vs):
                count['direct']+=1
                continue
            count['direction_unresolved_at_entry']+=1
            hs={tuple(v['helper']) for v in vs if 'helper' in v}
            if hs:
                count['helper_sites']+=1
                helpers.update(hs)
            keys.update(v['question'] for v in vs if v.get('question'))
            if all(v.get('sign')=='-' for v in vs):
                count['subtraction_summary_sites']+=1
            if all(v['direction']=='-' for v in vs):
                count['validated_debit_sites']+=1
        metrics[name]=dict(count,distinct_helpers=len(helpers),distinct_fallback_questions=len(keys))

    replies={}
    for key,body in packets.items():
        response=receipt(body)
        if response:
            usage=response['usage']
            replies[key]={'choice':{k:v['choice'] for k,v in response['answers'].items()},
                          'usage':{k:usage[k] for k in ('input_tokens','output_tokens','cost')},'modes':modes[key]}
        else:
            replies[key]=dict(modes=modes[key],choice=None,usage=None)
    return packets,dict(metrics=metrics, rows=all_rows, answers=replies, comparisons=comparisons)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('prepare','freeze','verify'))
    mode=parser.parse_args().mode
    packets,results = replay()
    if mode=='prepare':
        write(HERE/'requests.json',packets)
    else:
        assert read(HERE/'requests.json')==packets
        assert all(v['choice'] is not None for v in results['answers'].values())
        if mode=='freeze':
            write(HERE/'results.json',results)
        else:
            assert read(HERE/'results.json')==results
    print(results['metrics'])
