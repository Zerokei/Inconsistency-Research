"""Post-run scoring using the frozen operation-to-root alignment from experiment 254."""
import argparse
import json
from run import HERE,save

TARGETS={
    'traitforge-h6': [('TraitForgeNft._incrementGeneration','EntropyGenerator.initializeAlphaIndices')],
    'traitforge-m8': [(None,'Airdrop.allowDaoFund')],
    'wildcat-h3': [(None,'WildcatMarket.closeMarket'),(None,'WildcatMarket.setMaxTotalSupply')],
}


def score(results):
    cases={}
    for case,ops in TARGETS.items():
        hits=[]
        for operation,target in ops:
            matches=[r for r in results[case]['records'] if (r.get('operation'),r['target'])==(operation,target)]
            hits.append({'operation':operation or target,'target':target,'found':bool(matches),
                         'direct':any(r['verdict']=='direct' for r in matches)})
        cases[case]=hits
    direct=sum(any(m['direct'] for m in hits) for hits in cases.values())
    return dict(cases=cases, direct_case_tp=direct,case_fn=len(cases)-direct,case_total=len(cases),
                direct_operations=sum(m['direct'] for hits in cases.values() for m in hits),
                operation_total=sum(map(len,cases.values())),
                candidate_or_direct_cases=sum(any(m['found'] for m in hits) for hits in cases.values()))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    output={k:score(json.loads(path.read_bytes())) for k,path in
            [('254',HERE.parent/'254-call-identity-reachability/results.json'),('255',HERE/'results.json')]}
    save('scores.json',output,args.write)
    print('Direct case hits:',{k:v['direct_case_tp'] for k,v in output.items()})
