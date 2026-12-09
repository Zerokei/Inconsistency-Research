"""Compile ordinary and counterexample settlements through the production CLI."""
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest


@pytest.fixture(scope='module', params=['opaque', 'descriptive'])
def entries(tmp_path_factory, request):
    work = tmp_path_factory.mktemp('quota')
    code = """pragma solidity ^0.8.0;
interface T { function transfer(address to,uint n) external returns(bool); }
contract Book {
    struct Row { uint usedField; uint capField; }
    mapping(address=>Row) r;
    mapping(address=>uint) v;
    mapping(address=>uint) lim;
    T asset;
    uint scalar;
    function issue(uint n) internal { require(asset.transfer(msg.sender,n)); }
    function a(uint n) external { require(n+v[msg.sender]<=lim[msg.sender]); v[msg.sender]+=n; issue(n); }
    function b(uint n) external { require(n<=r[msg.sender].capField-r[msg.sender].usedField);
        r[msg.sender].usedField=r[msg.sender].usedField+n; issue(n); }
    function c(uint n) external { if (v[msg.sender]<n) revert(); v[msg.sender]-=n; issue(n); }
    function boundedCounter(uint n) external { require(100>=n+v[msg.sender]); v[msg.sender]+=n; issue(n); }
    function differentRecipient(uint n,address dst) external { require(n<=v[msg.sender]);
        v[msg.sender]-=n; require(asset.transfer(dst,n)); }
    function differentAccount(uint n,address u) external { require(n+v[u]<=lim[u]); v[u]+=n; issue(n); }
    function differentBound(uint n,address u) external { require(n+v[msg.sender]<=lim[u]); v[msg.sender]+=n; issue(n); }
    function loose(uint n,bool flag) external { require(n+v[msg.sender]<=lim[msg.sender] || flag);
        v[msg.sender]+=n; issue(n); }
    function differentQuantity(uint n,uint m) external { require(n<=v[msg.sender]); v[msg.sender]-=n; issue(m); }
    function skipWrite(uint n,bool flag) external { require(n<=v[msg.sender]); if (flag) v[msg.sender]-=n; issue(n); }
    function topUp(uint n) external { lim[msg.sender]+=n; require(n+v[msg.sender]<=lim[msg.sender]);
        v[msg.sender]+=n; issue(n); }
    function reset(uint n) external { require(n<=v[msg.sender]); v[msg.sender]-=n; issue(n); v[msg.sender]+=n; }
    function secondPay(uint n) external { require(n<=v[msg.sender]); v[msg.sender]-=n; issue(n); issue(n); }
    function freeAsset(uint n,T target) external { require(n<=v[msg.sender]); v[msg.sender]-=n;
        require(target.transfer(msg.sender,n)); }
    function writeOnly(uint n) external { require(n+v[msg.sender]<=lim[msg.sender]); v[msg.sender]+=n; }
    function changedQuantity() external { require(v[msg.sender]>0); uint n=v[msg.sender];
        require(n<=v[msg.sender]); v[msg.sender]-=n; issue(v[msg.sender]); }
    function staleSnapshot(uint m) external { uint saved=scalar; scalar=m;
        require(scalar<=v[msg.sender]); v[msg.sender]-=scalar; issue(saved); }
    function interrupted(uint n) external { require(n<=v[msg.sender]); require(asset.transfer(address(this),0));
        v[msg.sender]-=n; issue(n); }
}"""
    source = work/'Book.sol'
    names = (dict(usedField='x', capField='y') if request.param=='opaque' else
             dict(usedField='spent', capField='entitlement', v='units', lim='accountLimit', r='accounts'))
    source.write_text(re.sub(r'\b(?:'+ '|'.join(names) +r')\b', lambda m:names[m[0]], code))
    out = work/'out'
    subprocess.run([sys.executable,'-m','scanner','scan',str(source),'--detectors','E2,E3',
                    '--static-only','--output',str(out)], cwd=Path(__file__).resolve().parents[1], check=True)
    rows = json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    return {r['entry']['signature'].split('(')[0]:r for r in rows}


def destinations(entries, name):
    return [d for d in entries[name]['decisions'] if d['kind']=='destination']


def test_consumption_resolves_only_its_own_payment(entries):
    for name, sign in [('a','+'),('b','+'),('c','-'),('boundedCounter','+')]:
        pay, = destinations(entries, name)
        assert pay['quota_evidence']['movement']==sign and pay['risk']==[False]
        assert not any(d['kind']=='ledger credit' for d in entries[name]['decisions'])
        assert not entries[name]['semantic_sites']


def test_unbound_settlements_keep_the_payment_alert(entries):
    for name in ('differentRecipient', 'differentAccount', 'differentBound', 'differentQuantity',
                 'loose', 'skipWrite', 'topUp', 'reset', 'freeAsset', 'changedQuantity', 'staleSnapshot'):
        pay, = destinations(entries, name)
        assert 'quota_evidence' not in pay and pay['risk']==[True], name
    first, second = destinations(entries, 'secondPay')
    assert first['risk']==[False] and 'quota_evidence' in first
    assert second['risk']==[True] and 'quota_evidence' not in second
    last = destinations(entries, 'interrupted')[-1]
    assert last['risk']==[True] and 'quota_evidence' not in last
    assert entries['writeOnly']['semantic_sites'] or any(
        d['kind']=='ledger credit' for d in entries['writeOnly']['decisions'])
