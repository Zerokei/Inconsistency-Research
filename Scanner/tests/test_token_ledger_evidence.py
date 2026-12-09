"""Check typed ledger evidence through the ordinary source-only entry point."""
import json
from pathlib import Path
import subprocess
import sys


def test_ledger_evidence_is_bound_to_its_role_cell_and_success_path(tmp_path):
    # An isolated accounting model. Only local counters are updated.
    src = tmp_path / 'Book.sol'
    src.write_text("""pragma solidity ^0.8.0;
contract Book {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) private caps;
    function allowance(address a, address s) public view returns(uint256) { return caps[a][s]; }
    function note(address s, uint n) external { caps[msg.sender][s] = n; }
    function noteFor(address a, address s, uint n) external { caps[a][s] = n; }
    function book(address a, address b, uint n) external {
        caps[a][msg.sender] -= n;
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function otherRole(address a, address b, address s, uint n) external {
        caps[a][s] -= n;
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function otherAccount(address a, address b, address x, uint n) external {
        caps[x][msg.sender] -= n;
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function otherValue(address a, address b, uint n, uint x) external {
        caps[a][msg.sender] -= x;
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function optional(address a, address b, uint n, bool applyCap) external {
        if (applyCap) caps[a][msg.sender] -= n;
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function wrapped(address a, address b, uint n) external {
        unchecked { caps[a][msg.sender] -= n; }
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function allChecks(address a, address b, uint n, bool enabled) external {
        require(caps[a][msg.sender] >= n && enabled);
        unchecked { caps[a][msg.sender] -= n; }
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function eitherCheck(address a, address b, uint n, bool enabled) external {
        require(caps[a][msg.sender] >= n || enabled);
        unchecked { caps[a][msg.sender] -= n; }
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
    function stale(address a, address b, uint n) external {
        uint old = caps[a][msg.sender];
        caps[a][msg.sender] = 0;
        caps[a][msg.sender] = old - n;
        balanceOf[a] -= n;
        balanceOf[b] += n;
    }
}""")
    out = tmp_path / 'report'
    subprocess.run([sys.executable,'-m','scanner','scan',str(src),'--static-only',
                    '--detectors','E1,E2,E3','--output',str(out)],check=True,
                   cwd=Path(__file__).resolve().parents[1])
    rows = json.loads((out/'authorization-graphs.json').read_bytes())['entries']
    decisions = {r['entry']['signature'].split('(')[0]:r['decisions'] for r in rows}
    def find(name,kind):
        result, = [d for d in decisions[name] if d['kind']==kind]
        assert result['feasible']
        return result
    assert find('note','allowance update')['risk']==[False]
    assert find('noteFor','allowance update')['risk']==[True]
    for kind in ('debit','ledger destination'):
        booked = find('book',kind)
        assert booked['risk']==[False] and 'paired allowance consumption' in booked['basis_sources']
        assert find('allChecks',kind)['risk']==[False]
        for name in ('otherRole','otherAccount','otherValue','optional','wrapped','stale','eitherCheck'):
            assert find(name,kind)['risk']==[True], (name,kind)
