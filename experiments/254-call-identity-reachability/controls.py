"""Synthetic structural positives and counterexamples, plus a same-source binding control."""
import argparse
import json
from run import HERE, analyze, packets

source = """
pragma solidity ^0.8.20;
contract Gate {
    address public boss;
    bool public live;
    bool public ready;
    constructor(address b) { boss = b; }
    modifier admin() { require(msg.sender == boss); _; }
    function start() public admin { live = true; }
    function finish() public admin { ready = true; }
}
contract Holder {
    Gate gate;
    constructor(Gate g) { gate = g; }
    function begin() public { gate.start(); }
    EXTRA
}
"""
graph = {'instances':{'A':'Gate','B':'Holder','D':'@account'},
         'edges':[['A','Gate','boss','B'],['B','Holder','gate','A']]}
conflict = """
pragma solidity ^0.8.20;
contract Sink {
    address public boss;
    uint public revision;
    constructor(address owner) { boss=owner; }
    modifier admin() { require(msg.sender == boss); _; }
    function update() public admin { revision=1; }
}
contract Driver {
    bool public live;
    Sink sink;
    constructor(Sink s) { sink=s; }
    function advance() public { live=true; sink.update(); }
}
"""


def run():
    out = {}
    for key, extra, expected in [
        ('simple_closed_holder','','direct'),
        ('explicit_forward','function next() external {gate.finish();}',None),
        ('generic_executor','function run(address a, bytes calldata d) external { (bool ok,) = a.call(d); require(ok); }',None),
        ('restricted_dynamic_call','function run(address a, bytes calldata d) external { require(a == address(this)); (bool ok,) = a.call(d); require(ok); }','candidate'),
        ('inherited_forward', '', None),
        ('alternate_writer','','candidate'),
    ]:
        s = source.replace('EXTRA',extra)
        if key=='inherited_forward':
            s = s.replace('contract Holder {','abstract contract Parent { Gate internal gate; function other() public { gate.finish(); } }\ncontract Holder is Parent {').replace('    Gate gate;','')
        if key=='alternate_writer':
            s = s.replace('function finish()', 'function unlock() public { ready = true; } function finish()')
        packet = {'units':[s], **graph}
        if key=='inherited_forward':
            packet['edges']=[graph['edges'][0],['B','Parent','gate','A']]
        result=analyze(packet)
        reports=result['records']
        target=[r for r in reports if r['target']=='Gate.finish' and r['authority_host']=='Holder']
        actual=target[0]['verdict'] if target else None
        assert actual==expected,(key,target)
        out[key]={'verdict':actual,'obligations':target[0]['obligations'] if target else []}
        if key=='generic_executor':
            out[key]['recognized']=result['generic_alternatives']
            assert any(x['target']=='Gate.finish' for x in out[key]['recognized'])
    for authority,expected in [('D','direct'),('B',None)]:
        p={'units':[conflict], 'instances':{'A':'Sink','B':'Driver','D':'@account'},
           'edges':[['A','Sink','boss',authority],['B','Driver','sink','A']]}
        rows=[r for r in analyze(p)['records'] if r['mechanism']=='bound_call_rejected']
        actual=rows[0]['verdict'] if rows else None
        assert actual==expected,(authority,rows)
        out['fixed_sender_'+authority]=actual
    corpus=dict(packets())
    without=corpus['traitforge-m8']
    with_graph=corpus['traitforge-h6']
    assert with_graph['units']==without['units']
    raw=json.loads((HERE/'results.json').read_bytes())
    stripped={**with_graph,'instances':{},'edges':[]}
    assert analyze(stripped)==raw['traitforge-m8']
    out['same_source_without_bindings']=raw['traitforge-m8']['packet_sha256']
    rebound = {**with_graph, 'edges':[edge.copy() for edge in with_graph['edges']]}
    for edge in rebound['edges']:
        if rebound['instances'][edge[3]]=='@account':
            incoming, = {s for s,_,_,t in rebound['edges'] if t==edge[0]}
            edge[3] = incoming
    assert not any(r['mechanism']=='bound_call_rejected' for r in analyze(rebound)['records'])
    out['same_owner_now_passes']=True
    market=corpus['wildcat-h3']
    revised=[]
    for unit in market['units']:
        anchor='  function _resetTmpMarketParameters()'
        wrapper='  function forwardClose(address market) external onlyBorrower { WildcatMarket(market).closeMarket(); }\n'
        revised.append(unit.replace(anchor,wrapper+anchor))
    assert sum(a!=b for a,b in zip(revised,market['units']))==1
    left={r['target'] for r in analyze({**market,'units':revised})['records']}
    assert 'WildcatMarket.closeMarket' not in left and 'WildcatMarket.setMaxTotalSupply' in left
    out['one_market_forward_added']=sorted(left)
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    result=run()
    dest=HERE/'controls.json'
    if args.write:
        dest.write_text(json.dumps(result,indent=2)+'\n')
    else:
        assert result==json.loads(dest.read_bytes())
        print('Controls verified')
