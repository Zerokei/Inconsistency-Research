"""Regression controls for the final inference, with no target names in the detector."""
import argparse
import json
from run import HERE, previous

SOURCE = """
pragma solidity ^0.8.20;
contract Switch {
    address private boss;
    bool private ready;
    bool private done;
    modifier admin() { require(msg.sender == boss); _; }
    function prepare() external admin { require(!ready); ready = true; }
    function finish() public admin {
        require(ready);
        require(!done);
        done = true;
    }
    TARGET_EXTRA
}
contract Parent {
    Switch internal destination;
    PARENT_EXTRA
}
contract Driver is Parent {
    function begin() external { destination.prepare(); }
    DRIVER_EXTRA
}
"""
INSTANCES = {'S':'Switch','H':'Driver'}
EDGE = ['S','Switch','boss','H']


def check(name, expected, parent='', driver='', target='', phase=None, edges=None, replace=None):
    source = SOURCE.replace('PARENT_EXTRA',parent).replace('DRIVER_EXTRA',driver).replace('TARGET_EXTRA',target)
    if phase:
        source = source.replace('require(!ready); ready = true;',phase)
    if replace:
        source = source.replace(*replace)
    packet = dict(units=[source],instances=INSTANCES,edges=[EDGE] if edges is None else edges)
    result = previous.analyze(HERE/'review.py',packet)
    assert result['units'][0]['mode']=='typed', name
    rows = [r for r in result['records'] if r['target']=='Switch.finish' and r['authority_host']=='Driver']
    verdict = rows[0]['verdict'] if rows else 'not_reported'
    assert verdict == expected, (name,verdict,rows)
    return dict(name=name,verdict=verdict,blockers=rows[0].get('final_review',{}).get('blockers') if rows else None)


def controls():
    return [
        check('inherited unrelated code','direct',parent='function read() external pure returns(uint) { return 1; }'),
        check('inherited matching forward','not_reported',parent='function next() external { destination.finish(); }'),
        check('literal different selector','direct',driver='function poke() external { address(destination).call(hex"12345678"); }'),
        check('dynamic calldata in helper','candidate',parent='function sendData(bytes memory b) internal { address(destination).call(b); }',driver='function relay(bytes memory b) external { sendData(b); }'),
        check('second state writer','candidate',target='function another() external { done = true; }'),
        check('target internal route','candidate',target='function forwarded() public { finish(); }'),
        check('producer blocked','candidate',phase='require(false); ready = true;'),
        check('exact selector in literal call','candidate',driver='function proxy() external { address(destination).call(hex"d56b2889"); }'),
        check('matching selector through delegate context','candidate',driver='function dispatch(address lib) external { lib.delegatecall(hex"12345678"); }'),
        check('second modifier rejects permitted sender','candidate',replace=(
            'function finish() public admin', 'modifier disabled() { require(false); _; }\n    function finish() public admin disabled')),
        check('missing role binding','candidate',edges=[]),
    ]


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--write',action='store_true')
    args = cli.parse_args()
    rows = controls()
    path = HERE/'controls.json'
    if args.write:
        path.write_text(json.dumps(rows,indent=2)+'\n')
    else:
        assert rows == json.loads(path.read_bytes())
    print(len(rows),'controls passed')
