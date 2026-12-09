"""Scoped delegation covers only the ownership transition and its two balance updates."""
import json
from pathlib import Path
import subprocess
import sys


def test_collection_authority(tmp_path):
    source = tmp_path/'Records.sol'
    source.write_text("""pragma solidity ^0.8.0;
interface Coin { function transferFrom(address,address,uint) external returns(bool); }
contract Records {
    Coin private paymentToken;
    mapping(uint=>address) private held;
    mapping(uint=>address) private delegate;
    mapping(address=>mapping(address=>bool)) private agents;
    mapping(address=>uint) private units;
    mapping(address=>uint) private extraBalance;
    address private admin;
    address private agent;
    address private openAgent;
    constructor(){admin=msg.sender;}
    function setAgent(address a) external {require(msg.sender==admin); agent=a;}
    function setOpen(address a) external {openAgent=a;}
    function ownerOf(uint i) public view returns(address) { return held[i]; }
    function balanceOf(address a) public view returns(uint) { return units[a]; }
    function getApproved(uint i) public view returns(address) { return delegate[i]; }
    function isApprovedForAll(address a,address b) public view returns(bool) { return agents[a][b]; }
    function authorized(uint i) internal view returns(bool) {
        return ownerOf(i)==msg.sender || getApproved(i)==msg.sender || isApprovedForAll(ownerOf(i),msg.sender);
    }
    function move(address a,address b,uint i) private {
        require(ownerOf(i)==a); units[a]--; units[b]++; held[i]=b;
    }
    function normal(address a,address b,uint i) external { require(authorized(i)); move(a,b,i); }
    function another(address a,address b,uint i,uint j) external { require(authorized(j)); move(a,b,i); }
    function optional(address a,address b,uint i,bool skip) external { require(authorized(i)||skip); move(a,b,i); }
    function differentOwner(address a,address b,uint i) external {
        require(authorized(i)); units[a]--; units[b]++; held[i]=b;
    }
    function irregular(address a,address b,uint i) external {
        require(authorized(i) && ownerOf(i)==a); units[a]--; units[b]+=2; held[i]=b;
    }
    function companion(address a,address b,uint i) external {
        require(authorized(i)); move(a,b,i); extraBalance[a]-=1; paymentToken.transferFrom(a,b,1);
    }
    function priorGap(address a,address b,uint i) external {
        require(authorized(i)); assembly { pop(gas()) } move(a,b,i);
    }
    function laterGap(address a,address b,uint i) external {
        require(authorized(i)); move(a,b,i); assembly { pop(gas()) }
    }
    function managed(address a,address b,uint i) external {
        if(msg.sender!=address(0)){require(authorized(i)||msg.sender==agent);} move(a,b,i);
    }
    function open(address a,address b,uint i) external {
        require(authorized(i)||msg.sender==openAgent); move(a,b,i);
    }
    function skip(address a,address b,uint i,bool enforce) external {
        if(enforce){require(authorized(i));} move(a,b,i);
    }
    function conditionalCredit(address a,address b,uint i,bool credit) external {
        require(authorized(i) && ownerOf(i)==a); units[a]--;
        if(b!=address(0) && credit){units[b]++;} held[i]=b;
    }
}
""")
    out = tmp_path/'out'
    subprocess.run([sys.executable,'-m','scanner','scan',str(source),'--detectors','E1,E2,E3',
                    '--static-only','--output',str(out)],cwd=Path(__file__).resolve().parents[1],check=True)
    rows = json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    def decisions(name):
        row, = [r for r in rows if r['entry']['signature'].split('(')[0]==name]
        assert not row['limitations']
        return row['decisions']
    for name in ('normal','laterGap','companion','managed'):
        proof = [d for d in decisions(name) if 'collection_evidence' in d]
        assert {d['kind'] for d in proof} >= {'debit','ledger destination'},name
        assert all(d['feasible'] and d['risk']==[False] for d in proof)
    for name in ('another','optional','differentOwner','irregular','priorGap','open','skip','conditionalCredit'):
        ds = decisions(name)
        assert not any('collection_evidence' in d for d in ds),name
        assert any(d['feasible'] and d['risk']==[True] for d in ds),name
    assert any(d['kind']=='payment source' and d['risk']==[True] and 'collection_evidence' not in d
               for d in decisions('companion'))
