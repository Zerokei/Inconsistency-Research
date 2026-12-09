"""Regress the read, cell identity, bound and freshness independently using the CLI."""
import json
from pathlib import Path
import subprocess
import sys

SCANNER = Path(__file__).resolve().parents[1]


def scan(tmp_path, source, *options):
    file = tmp_path / 'Book.sol'
    file.write_text(source)
    output = tmp_path / 'out'
    run = subprocess.run([sys.executable, '-m', 'scanner', 'scan', str(file), '--detectors', 'E1,E2,E3',
                    '--output', str(output), *options], cwd=SCANNER)
    assert run.returncode in (0,2)
    result = json.loads((output / 'authorization-graphs.json').read_bytes())
    return {row['entry']['signature'].split('(')[0]: row for row in result['entries']}


def test_snapshot_and_current_charge(tmp_path):
    rows = scan(tmp_path, """pragma solidity ^0.8.0;
library Numbers {
    function combine(uint a, uint b) internal pure returns (uint) { unchecked { return a-b; } }
}
interface Hook { function touch() external; }
contract Book {
    using Numbers for uint;
    mapping(address=>uint) balances;
    function balanceOf(address a) external view returns (uint) { return balances[a]; }
    function stable(address b, uint x) external {
        uint v = balances[msg.sender]; uint copy = v; require(v>=x);
        balances[msg.sender] = copy.combine(x); balances[b] += x;
    }
    function crossed(address a, address b, uint x, Hook hook) external {
        uint v = balances[a]; require(v>=x); hook.touch();
        balances[a] = v.combine(x); balances[b] += x;
    }
    function different(address a,address b,uint x) external {
        uint v=balances[a]; require(v>=x); balances[b]=v.combine(x);
    }
    function unrelatedBound(address a,address b,uint x) external {
        uint v=balances[a]; require(balances[b]>=x); balances[a]=v.combine(x);
    }
    function wrongAmount(address a,address b,uint x,uint y) external {
        uint v=balances[a]; require(v>=x); balances[a]=v.combine(x); balances[b]+=y;
    }
    function overwritten(address b,uint x) external {
        uint v=balances[msg.sender]; require(v>=x); balances[msg.sender]=17;
        balances[msg.sender]=v-x; balances[b]+=x;
    }
}""", '--static-only')
    for name, freshness in [('stable','proven'), ('crossed','unproven'), ('overwritten','unproven')]:
        decisions = rows[name]['decisions']
        debit, = [d for d in decisions if 'writeback_evidence' in d]
        assert debit['kind'] == 'debit' and debit['writeback_evidence']['current_value'] == freshness
        credit, = [d for d in decisions if 'writeback_pair' in d]
        assert credit['writeback_pair']['current_value'] == freshness
        assert credit['risk'] == [freshness != 'proven']
    for name in ('different','unrelatedBound'):
        assert not any('writeback_evidence' in d for d in rows[name]['decisions'])
    assert not any('writeback_pair' in d for d in rows['wrongAmount']['decisions'])


def test_guarded_helper_receipt(tmp_path):
    # The old receipt covers helper arithmetic only. Account-use semantics is a separate question.
    pilot = SCANNER.parent / 'experiments/349-account-write-decider'
    source = (pilot / 'Controls.sol').read_text().replace('pragma solidity 0.8.10;', 'pragma solidity ^0.8.0;')
    rows = scan(tmp_path, source.replace('cells','balances'), '--cache', str(pilot / 'receipts'))
    chosen = {}
    for name, row in rows.items():
        sites = [s for s in row['semantic_sites'] if s.get('kind') == 'snapshot difference']
        if sites:
            assert len(sites) == 1 and sites[0]['status'] == 'cache'
            chosen[name] = sites[0]['choice']
        facts = [d['writeback_evidence'] for d in row['decisions'] if 'writeback_evidence' in d]
        assert not facts
        if name=='guarded':
            assert any(p.get('axis')=='debit' and p['outcome']=='incomplete' for p in row['semantic_front'])
    assert chosen == {'guarded':'yes', 'applySecond':'no'}


def test_transfer_instruction_scope(tmp_path):
    # Each control uses exactly the same two balance writes. Only the evidence
    # about who submitted the instruction changes.
    template = """pragma solidity ^0.8.0;
interface Hook { function checkpoint() external; }
contract Book {
    mapping(address=>uint) private units;
    mapping(address=>mapping(address=>uint)) public allowance;
    function balanceOf(address a) external view returns(uint) { return units[a]; }
    FUNCTIONS
}"""
    guards = {
        'selfOnly': 'require(msg.sender == a);',
        'delegated': 'require(allowance[a][msg.sender] >= x);',
        'otherSource': 'require(allowance[b][msg.sender] >= x);',
        'otherDelegate': 'require(allowance[a][b] >= x);',
        'uncheckedRole': '',
        'otherQuantity': 'require(allowance[a][msg.sender] >= y);',
        'optionalGrant': 'uint lim = open ? type(uint).max : allowance[a][msg.sender]; require(lim >= x);',
    }
    functions = []
    for name, guard in guards.items():
        functions.append(f'function {name}(address a,address b,uint x,uint y,bool open,Hook h) external {{'
                         + guard + 'uint old=units[a]; h.checkpoint(); units[a]=old-x; units[b]+=x; }')
    rows = scan(tmp_path, template.replace('FUNCTIONS', '\n'.join(functions)), '--static-only')
    for name in guards:
        debit, = [d for d in rows[name]['decisions'] if d['kind'] == 'debit']
        credit, = [d for d in rows[name]['decisions'] if d['kind'] == 'ledger credit']
        assert debit['feasible'] and credit['feasible']
        assert credit['writeback_pair']['current_value'] == 'unproven'
        expected_risk = [name not in ('selfOnly', 'delegated')]
        assert debit['risk'] == credit['risk'] == expected_risk, name
        if name == 'delegated':
            for d in (debit,credit):
                row = rows[name]['graphs'][d['graph']]
                proof_sites = {tuple(s['site']) for sources in row['sources'].values() for s in sources
                               if s.get('role')=='evidence' and s.get('basis')=='source allowance for caller'}
                assert set(map(tuple,d['instruction_evidence']['allowance_checks'])) <= proof_sites
        assert 'transfer source' in credit['basis_sources']
        assert bool(credit['instruction_evidence']['allowance_checks']) == (name in ('delegated', 'optionalGrant'))


def test_committed_transfer_guards(tmp_path):
    template = """pragma solidity ^0.8.0;
contract Book {
    mapping(address=>uint) private units;
    mapping(address=>mapping(address=>uint)) public allowance;
    function balanceOf(address a) external view returns(uint) { return units[a]; }
    FUNCTIONS
}"""
    bodies = {
        'postcheck': 'require(allowance[a][msg.sender]>=x);',
        'maximumOrCheck': 'if (allowance[a][msg.sender]<type(uint).max) { require(allowance[a][msg.sender]>=x); }',
        'optionalCheck': 'if (enforce) { require(allowance[a][msg.sender]>=x); }',
        'wrongDelegate': 'require(allowance[a][b]>=x);',
        'unrelatedQuantity': 'require(allowance[a][msg.sender]>=y);',
        'returnWithoutCheck': 'if (enforce) return; require(allowance[a][msg.sender]>=x);',
    }
    functions = [f'function {name}(address a,address b,uint x,uint y,bool enforce) external {{'
                 + 'units[a]-=x; units[b]+=x;' + guard + '}' for name,guard in bodies.items()]
    rows = scan(tmp_path,template.replace('FUNCTIONS','\n'.join(functions)),'--static-only')
    for name in bodies:
        decisions = [d for d in rows[name]['decisions'] if d['kind'] in ('debit','ledger destination')]
        assert {d['kind'] for d in decisions} == {'debit','ledger destination'}
        assert all(d['feasible'] and d['risk']==[name not in ('postcheck','maximumOrCheck')]
                   for d in decisions), name


def test_transfer_legs_follow_the_execution_path(tmp_path):
    rows = scan(tmp_path, """pragma solidity ^0.8.0;
contract Book {
    mapping(address=>uint) private units;
    mapping(address=>mapping(address=>uint)) public allowance;
    function balanceOf(address a) external view returns(uint) { return units[a]; }
    function take(address a,uint x) internal { units[a]-=x; }
    function give(address a,uint x) internal { units[a]+=x; }
    function routed(address a,address b,uint x,bool mine) external {
        if (mine) { take(msg.sender,x); give(b,x); }
        else { take(a,x); give(b,x); require(allowance[a][msg.sender]>=x); }
    }
    function duplicated(address a,address b,uint x,bool extra) external {
        take(a,x); give(b,x); if (extra) give(b,x); require(allowance[a][msg.sender]>=x);
    }
}""",'--static-only')
    routed=[d for d in rows['routed']['decisions'] if d['kind']=='ledger credit']
    assert len(routed)==2 and all(d['feasible'] and d['risk']==[False] and
                                   'instruction_evidence' in d for d in routed)
    duplicate=[d for d in rows['duplicated']['decisions'] if d['kind']=='ledger credit']
    assert duplicate and any(d['risk']==[True] for d in duplicate)
    assert all('instruction_evidence' not in d for d in duplicate)


def test_allowance_checked_after_an_external_hook(tmp_path):
    rows = scan(tmp_path, """pragma solidity ^0.8.0;
interface Hook { function run() external; }
contract Book {
    mapping(address=>uint) public balanceOf;
    mapping(address=>mapping(address=>uint)) public allowance;
    function move(address a,address b,uint n) internal { balanceOf[a]-=n; balanceOf[b]+=n; }
    function checked(Hook h,address a,address b,uint n) external {
        h.run(); require(allowance[a][msg.sender]>=n); move(a,b,n);
    }
    function stale(Hook h,address a,address b,uint n) external {
        uint saved=allowance[a][msg.sender]; h.run(); require(saved>=n); move(a,b,n);
    }
    function comparisonOnly(address a,address b,uint n) external {
        if(allowance[a][msg.sender]!=type(uint).max) { emit Limited(a); } move(a,b,n);
    }
    function optional(address a,address b,uint n,bool check) external {
        if(check){ allowance[a][msg.sender]-=n; } move(a,b,n);
    }
    event Limited(address a);
}""",'--static-only')
    for name in ('checked','stale','comparisonOnly','optional'):
        ds = [d for d in rows[name]['decisions'] if d['kind'] in ('debit','ledger destination')]
        assert {d['kind'] for d in ds} == {'debit','ledger destination'},name
        assert all(d['risk']==[name!='checked'] for d in ds),name
