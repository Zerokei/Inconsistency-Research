"""Compile positive and negative controls through the default source-to-graph path."""
import json
import sys
from scanner.__main__ import main


def scan(tmp_path, monkeypatch, source, detectors, *, role_answer=None):
    src = tmp_path/'Book.sol'
    src.write_text(source)
    output = tmp_path/'out'
    mode = []
    if role_answer:
        from scanner.authorization.decider import CreditDecider
        from scanner.authorization.semantic_front import OPERATION_AUTHORITY
        def binary(self, context, questions):
            choice = role_answer(context) if questions == OPERATION_AUTHORITY else 'no'
            return dict(status='fixture', choice=choice, request_sha256='fixture')
        monkeypatch.setattr(CreditDecider,'binary',binary)
        mode = ['--semantic-first']
    monkeypatch.setattr(sys,'argv',['scanner','scan',str(src),'--detectors',detectors,
                                   '--static-only',*mode,'--output',str(output)])
    assert main() == 0
    entries = json.loads((output/'authorization-graphs.json').read_bytes())['entries']
    return {(r['entry']['host'], r['entry']['signature'].split('(')[0]):r['decisions'] for r in entries}


def test_caller_policy_scope(tmp_path, monkeypatch):
    source = """pragma solidity ^0.8.0;
interface Coin { function transfer(address,uint) external returns(bool);
    function transferFrom(address,address,uint) external returns(bool); }
contract Cabinet {
    address anchor;
    mapping(address=>bool) circle;
    Coin coin;
    constructor() { anchor=msg.sender; circle[msg.sender]=true; }
    function rotate(address next) external { require(msg.sender==anchor); anchor=next; }
    function enroll(address a) external { require(circle[msg.sender]); circle[a]=true; }
    function disown() external { circle[msg.sender]=false; }
    function allowed(address a) internal view returns(bool) { return circle[a]; }
    modifier certified() { require(msg.sender==anchor || allowed(msg.sender)); _; }
    function base(address dst) external certified { coin.transfer(dst,1); }
    function toggle(address dst,bool gate) external {
        require(allowed(msg.sender) || gate); coin.transfer(dst,1); }
    function chosen(address dst) external { require(allowed(dst)); coin.transfer(dst,1); }
    function charge(address src,address dst) external certified { coin.transferFrom(src,dst,1); }
    function afterEffect(address dst,bool stop) external {
        coin.transfer(dst,1); if (stop) require(allowed(msg.sender)); }
}
contract OpenCabinet is Cabinet {
    function open() external { circle[msg.sender]=true; }
}"""
    rows = scan(tmp_path, monkeypatch, source, 'E2', role_answer=lambda _: 'yes')
    def d(host, name, kind='destination'):
        return next(v for v in rows[host,name] if v['kind']==kind)
    authorized = d('Cabinet','base')
    assert authorized['feasible'] and authorized['risk']==[False] and authorized['policy_guards']
    delegated = d('Cabinet','charge','payment source')
    assert delegated['risk']==[False] and delegated['policy_guards'][0]['delegated_role_domain']['principal']=='A0'
    for host, name, kind in [('Cabinet','toggle','destination'),('Cabinet','chosen','destination'),
                            ('Cabinet','afterEffect','destination'),
                            ('OpenCabinet','base','destination')]:
        item = d(host,name,kind)
        assert item['risk']==[True] and 'policy_guards' not in item, (host,name)


ASSET_BOOK = """pragma solidity ^0.8.0;
interface T { function transferFrom(address,address,uint) external returns(bool);
    function transfer(address,uint) external returns(bool); function collect() external payable; }
contract Ledger {
    mapping(address=>mapping(address=>uint)) public balances;
    mapping(address=>uint) public extra;
    T collector;
    function put(address coin,address who,uint n) external payable {
        if (coin==address(0)) { require(msg.value==n); }
        else { require(T(coin).transferFrom(msg.sender,address(this),n)); }
        balances[who][coin] += n;
    }
    function take(address coin,uint n) external {
        balances[msg.sender][coin] -= n;
        if (coin==address(0)) payable(msg.sender).transfer(n);
        else T(coin).transfer(msg.sender,n);
    }
    function otherCurrency(address coin,address other,uint n) external {
        balances[msg.sender][coin] -= n;
        if (coin!=address(0)) T(other).transfer(msg.sender,n);
    }
    function otherAccount(address coin,address dst,uint n) external {
        balances[msg.sender][coin] -= n;
        if (coin!=address(0)) T(coin).transfer(dst,n);
    }
    function otherPayer(address coin,address src,uint n) external {
        balances[src][coin] -= n;
        if (coin!=address(0)) T(coin).transfer(msg.sender,n);
    }
    function twice(address coin,uint n) external {
        balances[msg.sender][coin] -= n;
        if (coin!=address(0)) { T(coin).transfer(msg.sender,n); T(coin).transfer(msg.sender,n); }
    }
    function fee(address coin,address who,uint n,uint charge) external payable {
        if (coin==address(0)) { require(msg.value==charge); }
        else { require(T(coin).transferFrom(msg.sender,address(this),n)); }
        balances[who][coin] += n;
    }
    function reused(address coin,address who,uint n) external payable {
        if (coin==address(0)) { require(msg.value==n); }
        else { require(T(coin).transferFrom(msg.sender,address(this),n)); }
        balances[who][coin] += n; extra[who] += n;
    }
    function forwarded(address coin,address who,uint n) external payable {
        if (coin==address(0)) { require(msg.value==n); collector.collect{value:msg.value}(); }
        else { require(T(coin).transferFrom(msg.sender,address(this),n)); }
        balances[who][coin] += n;
    }
}"""


def test_currency_and_account_are_bound_together(tmp_path, monkeypatch):
    rows = scan(tmp_path, monkeypatch, ASSET_BOOK, 'E2,E3')
    def decisions(name, kind):
        return [v for v in rows['Ledger',name] if v['kind']==kind]
    credit, = decisions('put','ledger credit')
    assert credit['native_receipt'] and credit['feasible'] and credit['risk']==[False]
    pay = decisions('take','destination')
    assert len(pay)==2 and all(v['asset_redemption'] and v['risk']==[False] for v in pay)
    for name in ('otherCurrency','otherAccount','otherPayer','twice'):
        ds = decisions(name,'destination')
        assert ds and all('asset_redemption' not in v and v['risk']==[True] for v in ds), name
    for name in ('fee','reused','forwarded'):
        ds = decisions(name,'ledger credit')
        assert ds and all('native_receipt' not in v for v in ds) and any(v['risk']==[True] for v in ds), name
    # E2 alone can reconstruct the currency coordinate from a deposit in another entry.
    single = tmp_path/'single'
    single.mkdir()
    e2 = scan(single, monkeypatch, ASSET_BOOK, 'E2')
    assert [v for v in e2['Ledger','take'] if v['kind']=='destination'] == pay
