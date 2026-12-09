"""Different decision coordinates on the same source effect must have their own evidence."""
import json
import sys
from scanner.__main__ import main


def test_influence_coordinates(tmp_path,monkeypatch):
    src = tmp_path/'Roles.sol'
    src.write_text("""pragma solidity ^0.8.0;
interface Asset {
    function transferFrom(address,address,uint256) external returns(bool);
    function permit(address,address,uint256,uint256,uint8,bytes32,bytes32) external;
}
contract Roles {
    Asset asset;
    address payable fixedReceiver;
    address other;
    function fixedPull(address charged, uint n) external { asset.transferFrom(charged,address(this),n); }
    function twoRoles(address charged,address to,uint n) external { asset.transferFrom(charged,to,n); }
    function helper(address) internal view returns(address) { return other; }
    function ignored(address supplied,uint n) external { asset.transferFrom(msg.sender,helper(supplied),n); }
    function pinned(address supplied,uint n) external { require(supplied==address(this)); asset.transferFrom(msg.sender,supplied,n); }
    function choose(bool first,uint n) external { asset.transferFrom(msg.sender,first?other:fixedReceiver,n); }
    function forward(bytes calldata payload,uint n) external { fixedReceiver.call{value:n}(payload); }
    function pay(address payable to,uint n) external { to.transfer(n); }
    function raw(address payable to) external { to.call(""); }
    function paySelf(uint n) external { payable(msg.sender).transfer(n); }
    function pullAfterPermit(address who, address to, uint n) external {
        asset.permit(who,address(this),n,0,0,0,0);
        asset.transferFrom(who,to,n);
    }
    function unrelatedPermit(Asset otherToken,address who, address to,uint n) external {
        otherToken.permit(who,address(this),n,0,0,0,0);
        asset.transferFrom(who,to,n);
    }
}
""")
    out=tmp_path/'out'
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(src),'--detectors','C1,E2','--static-only','--output',str(out)])
    assert main()==0
    rows=json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    ds={r['entry']['signature'].split('(')[0]:{d['kind']:d for d in r['decisions']} for r in rows}
    assert set(ds['fixedPull'])=={'payment source'}
    assert set(ds['twoRoles'])=={'payment source','destination'}
    source=ds['twoRoles']['payment source']
    dest=ds['twoRoles']['destination']
    assert [i['name'] for i in source['influence']['inputs']]==['charged']
    assert [i['name'] for i in dest['influence']['inputs']]==['to']
    assert not ds['ignored']
    assert not ds['pinned']
    chosen=ds['choose']['destination']['influence']['inputs']
    assert all(i['name']=='first' and i['guard_site'] for i in chosen)
    assert set(ds['forward'])=={'instruction'}
    assert [i['name'] for i in ds['forward']['instruction']['influence']['inputs']]==['payload']
    assert set(ds['pay'])=={'destination'}
    assert set(ds['raw'])=={'dispatch target'}
    assert set(ds['paySelf'])=={'destination'}
    assert 'spender' in ds['pullAfterPermit'] and 'spender' not in ds['unrelatedPermit']
    self_pay=ds['paySelf']['destination']
    assert self_pay['influence']['mode']=='identity' and self_pay['operands']['scope']==['native','S']
    for decisions in ds.values():
        for d in decisions.values():
            assert d['influence']['site']==d['site']
            assert d['influence']['call_path'][0]['frame']==1
            assert isinstance(d['graph'],int) and isinstance(d['edge'],int)
