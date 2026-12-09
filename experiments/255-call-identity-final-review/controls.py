"""Counterfactual controls evaluated on independent copies of the same anonymous packet."""
import argparse
from run import analyze, preparer, save


def change(packet,old,new):
    unit,=packet['units']
    assert unit.count(old)==1,old
    return {**packet,'units':[unit.replace(old,new)]}


def decisions(packet):
    return [dict(verdict=r['verdict'],cut=bool(r['review']['rollback_cut']),
                 guard=r['review']['guard_mandatory'],prefix=any(
                     x['outcome']=='identity rejected' for x in r['review']['phase_trials']))
            for r in analyze(packet)['records'] if r['mechanism']=='bound_call_rejected']


def controls():
    original,other,market=[p for _,p in preparer.packets()]
    assert original['units']==other['units']
    tests={}
    def check(name,p,expected):
        actual=decisions(p)
        assert [d['verdict'] for d in actual]==expected,(name,actual)
        tests[name]=actual
    check('no_role_binding',other,[])
    rebound=[[*e[:3],next(k for k,t in original['instances'].items() if t=='TraitForgeNft')]
             if original['instances'][e[3]]=='@account' else e for e in original['edges']]
    check('same_identity',{**original,'edges':rebound},[])
    anchor='function _incrementGeneration() private {'
    check('independent_generation_writer',change(original,anchor,
          'function another() external { currentGeneration++; }\n  '+anchor),['candidate'])
    check('other_field_writer',change(original,anchor,
          'function another() external { priceIncrement++; }\n  '+anchor),['direct'])
    check('impossible_normal_prefix',change(original,anchor,anchor+' require(false);'),['candidate'])
    check('optional_callback',change(original,'    entropyGenerator.initializeAlphaIndices();',
          '    if (msg.value > 0) { entropyGenerator.initializeAlphaIndices(); }'),[])
    wrapper='modifier whenNotPaused() {\n        _requireNotPaused();\n        _;'
    check('guard_skipped_in_wrapper',change(original,wrapper,
          'modifier whenNotPaused() { if (!paused()) { _; }'),['candidate'])
    check('no_matching_counter_producer',change(original,'generationMintCounts[currentGeneration]++;',
          'generationMintCounts[currentGeneration] += 0;'),['candidate'])
    anchor='  function _resetTmpMarketParameters()'
    wrapper='  function forwardClose(address m) external onlyBorrower { WildcatMarket(m).closeMarket(); }\n'
    revised=[s.replace(anchor,wrapper+anchor) for s in market['units']]
    assert sum(a!=b for a,b in zip(revised,market['units'],strict=True))==1
    rows=analyze({**market,'units':revised})['records']
    left=sorted(r['target'] for r in rows)
    assert left==['WildcatMarket.setMaxTotalSupply'],left
    tests['selective_controller_forward']=left
    return tests


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--write',action='store_true')
    args=cli.parse_args()
    save('controls.json',controls(),args.write)
    print('Counterfactual checks passed')
