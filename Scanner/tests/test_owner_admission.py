"""Compile the same renamed gates and adversarial variations with the local solc."""
import json
from pathlib import Path
import subprocess
import unittest

from scanner.authorization.owner_admission import EntryOwners
from test_phase1_authorization import scan


SOURCE = """
pragma solidity ^0.8.0;
interface Oracle { function who() external view returns(address); }
library Read { function read(uint v) external pure returns(uint) {return v;} }
contract Direct {
    address internal chief = msg.sender; uint internal status;
    modifier gate() virtual {require(msg.sender == chief); _;}
    function op() external gate {status = 7;}
}
contract Facade {
    address internal chief;
    uint internal status;
    string constant MESSAGE = "denied";
    error Denied(address);
    constructor() {chief = msg.sender;}
    function owner() public virtual view returns(address out) {out = chief;}
    function _msgSender() internal virtual view returns(address) {return msg.sender;}
    modifier gate() virtual {verify(); _;}
    function verify() internal view {if (!(owner() == _msgSender())) revert Denied(msg.sender);}
    modifier mutex() {require(status == 0); status = 1; _; status = 0;}
    function op() external mutex gate {status = 7;}
    function alt() external {require(status == 0); require(owner() == _msgSender(), MESSAGE); status = 2;}
    function count(address a) external view returns(uint n) {assembly {n := extcodesize(a)}}
    function slotIndex() external pure returns(uint n) {assembly {n := chief.slot}}
    function read(uint n) external view returns(uint) {return Read.read(n);}
}
contract Derived is Facade {
    function owner() public view override returns(address) {return chief;}
    modifier gate() override {if (_msgSender() != owner()) {revert Denied(msg.sender);} _;}
}
contract Collapsed is Facade {modifier gate() override {_ ;}}
contract Left is Facade {function owner() public view virtual override returns(address){return chief;}}
contract Right is Facade {function owner() public view virtual override returns(address){return tx.origin;}}
contract Diamond is Right, Left {
    function owner() public view override(Left,Right) returns(address){return super.owner();}
}
contract Reversed is Left, Right {
    function owner() public view override(Left,Right) returns(address){return super.owner();}
}
contract PayableGetter is Facade {
    function _msgSender() internal view override returns(address){return payable(msg.sender);}
}
contract Origin is Facade {function _msgSender() internal view override returns(address) {return tx.origin;}}
contract External is Facade {Oracle target; function owner() public view override returns(address) {return target.who();}}
contract Conditional is Facade {
    function owner() public view override returns(address) {if (status > 1) return chief; return address(0);}
}
contract Arguments is Direct {
    function owner(address a) internal pure returns(address){return a;}
    modifier gate() override {require(msg.sender == owner(msg.sender)); _;}
}
contract Bare is Direct { modifier gate() override {if(msg.sender != chief) {msg.sender == chief;} _;} }
contract Optional is Direct { modifier gate() override {if(status == 0){require(msg.sender == chief);} _;} }
contract Early is Direct {
    function check() internal view {if(status == 0) return; require(msg.sender == chief);}
    modifier gate() override {check(); _;}
}
contract Late is Direct {
    Oracle target;
    modifier gate() override {target.who(); require(msg.sender == chief); _;}
}
contract Open is Direct {function replace(address a) external {install(a);} function install(address a) private {chief = a;}}
contract First is Direct {modifier gate() override {chief=msg.sender; require(msg.sender == chief); _;}}
contract Shift is Direct {function update(address a, bytes memory d) external gate {a.delegatecall(d);}}
contract PathBound is Direct {
    function dispatch(address a, bytes memory d) internal {a.delegatecall(d);}
    function branch(bool choose, address a, bytes memory d) external {
        if (choose) {require(chief==msg.sender);dispatch(a,d);}
    }
}
contract BranchLeak is PathBound {
    function other(address a, bytes memory d) external {dispatch(a,d);}
}
contract Bypass is Shift {function act(address a, bytes memory d) external {a.delegatecall(d);}}
contract UnknownSlot is Direct {function write(uint s,uint v) external {assembly{sstore(s,v)}}}
contract KnownCallerSlot is Direct {function write(uint s,uint v) external gate {assembly{sstore(s,v)}}}
contract Pointer is Direct {
    struct Item {address a;}
    function ref(uint s) private pure returns(Item storage p){assembly{p.slot := s}}
    function change(uint s,address v) external {ref(s).a = v;}
}
contract Upgrade {
    uint256[50] private padding; bool internal used; address internal principal; uint value;
    modifier once(){require(!used); used=true; _;}
    function start(address a) external once {principal=a;}
    function op() external {require(msg.sender==principal);value++;}
}
contract Reset is Upgrade {function again() external {used=false;}}
contract LateLock {
    bool used; address principal;
    function start(address a) external {require(!used); principal=a; used=true;}
    function op() external view {require(msg.sender==principal);}
}
contract DoubleStart is Upgrade {
    bool other;
    function second(address a) external {require(!other);other=true;principal=a;}
}
contract Versioned {
    uint internal version; address principal;
    function start(address a) external {require(version < 1); version = 1; principal = a;}
    function op() external view {require(principal==msg.sender);}
}
contract Incremented {
    uint version; address principal;
    function start(address a) external {require(version == 0); ++version; principal=a;}
    function op() external view {require(msg.sender==principal);}
}
contract Mixed is Upgrade {
    address second=msg.sender;
    function other() external view {require(msg.sender==second);}
    function change(address a) external {principal=a;}
}
contract Two is Direct {
    address pending;
    function nominate(address a) external gate {pending = a;}
    function next() public view returns(address){return pending;}
    function sender() internal view returns(address){return msg.sender;}
    function accept() external {address caller=sender(); if(next()!=caller) revert(); delete pending; chief=caller;}
}
contract BadNominee is Two {function redirect(address a) external {pending=a;}}
contract Independent {
    address a = msg.sender; address b = msg.sender;
    function change(address v) external {require(b==msg.sender);a=v;}
    function op() external view {require(a==msg.sender);}
    function update(bytes memory d,address t) external {require(b==msg.sender);t.delegatecall(d);}
}
"""


class OwnerAdmission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inp = dict(language='Solidity', sources={'Case.sol': {'content': SOURCE}},
                   settings={'outputSelection': {'*': {'': ['ast']}}})
        node = "const fs=require('fs');process.stdout.write(require('solc').compile(fs.readFileSync(0,'utf8')));"
        output = json.loads(subprocess.check_output(['node', '-e', node], input=json.dumps(inp).encode(),
                                                   cwd=Path(__file__).resolve().parents[1]))
        assert not [e for e in output.get('errors', []) if e['severity'] == 'error'], output.get('errors')
        cls.index = EntryOwners(output['sources'], {'Case.sol': SOURCE.encode()})
        cls.proofs = {host[1]: cls.index.analyze(host) for host in cls.index.hosts}
        cls.functions = {v: cls.index.decls[k]['name'] for k, v in cls.index.spans.items()
                         if cls.index.decls[k]['nodeType'] == 'FunctionDefinition'}

    def methods(self, host):
        return {self.functions[span]: proof for span, proof in self.proofs[host].items()}

    def test_constructed_roots_and_virtual_dispatch(self):
        for host in ('Direct', 'Facade', 'Derived', 'Diamond', 'PayableGetter', 'Shift', 'KnownCallerSlot', 'Two', 'PathBound'):
            with self.subTest(host=host):
                self.assertEqual(self.methods(host)['op']['initialization'], 'constructor')
        self.assertIn('alt', self.methods('Derived'))
        self.assertNotIn('op', self.methods('Collapsed'))
        self.assertIn('nominate', self.methods('Two'))
        self.assertTrue(self.methods('Two')['accept']['handover_roots'])
        self.assertNotIn('branch', self.methods('PathBound'))

    def test_bootstrap_and_reset(self):
        for host in ('Upgrade', 'Versioned', 'Incremented'):
            self.assertEqual(self.methods(host)['op']['initialization'], 'monotonic_lock')
            self.assertNotIn('start', self.methods(host))
        self.assertFalse(self.proofs['Reset'])
        for host in ('Mixed','LateLock','DoubleStart'):
            self.assertFalse(self.proofs[host],host)
        self.assertIn('missing_monotonic_init_lock', {r['reason'] for r in self.index.rejections['Case.sol', 'Reset']})

    def test_rejections_are_scoped_to_each_host_and_root(self):
        for host in ('Origin','Reversed','External','Conditional','Arguments','Bare','Optional','Early','Late',
                     'Open','First','Bypass','BranchLeak','UnknownSlot','Pointer','BadNominee','Independent'):
            with self.subTest(host=host):
                self.assertNotIn('op', self.methods(host))
        for host, reason in [('Open', 'unprotected_root_write'), ('Bypass', 'unguarded_opaque_op'),
                             ('UnknownSlot','unguarded_opaque_op'), ('Pointer','unguarded_opaque_op')]:
            rows = self.index.rejections['Case.sol',host]
            self.assertTrue(any(r['reason'] == reason and r.get('site_line') and r.get('entry_line') for r in rows))

    def test_handover_covers_only_installing_the_nominee(self):
        from scanner.__main__ import main
        from scanner.authorization.decider import CreditDecider
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import sys

        source = """
pragma solidity ^0.8.0;
contract Hand {
    address current = msg.sender; address pending; address route;
    function nominate(address a) external {require(current==msg.sender);pending=a;}
    function accept(address a) external {require(pending==msg.sender);current=msg.sender;route=a;}
    function use() external view returns(address){require(current==msg.sender);return route;}
}"""
        with TemporaryDirectory() as directory:
            path = Path(directory)/'Hand.sol'
            path.write_text(source)
            out = path.parent/'out'
            argv = ['scanner','scan',str(path),'--detectors','T4','--semantic-first','--output',str(out)]
            def answer(_, state, proposition):
                return dict(choice='yes' if 'control_plane' in proposition else 'no',status='fixture',
                            request_sha256='0'*64)
            with patch.object(CreditDecider,'binary',answer), patch.object(sys,'argv',argv):
                self.assertIn(main(), (0,2))
            graph = json.loads((out/'authorization-graphs.json').read_bytes())
        row, = [r for r in graph['entries'] if r['entry']['signature']=='accept(address)']
        flags = {d['influence']['value']: d for d in row['decisions']}
        self.assertEqual(flags['U']['risk'], [False])
        self.assertEqual(flags['U']['owner_admission']['handover_to'], flags['U']['authority_domain']['declaration'])
        self.assertEqual(flags['A0']['risk'], [True])
        self.assertNotIn('owner_admission',flags['A0'])

    def test_personal_asset_domain(self):
        rows = scan("""
contract Book {
    address chief = msg.sender; mapping(address=>uint) public balanceOf;
    modifier gate(){require(chief == msg.sender); _;}
    function grant(address to,uint n) external gate {balanceOf[to]+=n;}
    function spend(address from,address to,uint n) external gate {balanceOf[from]-=n;balanceOf[to]+=n;}
}""", 'E1,E2,E3')
        self.assertIn('owner_admission', rows['Book','grant','ledger credit'])
        debit = rows['Book','spend','debit']
        self.assertNotEqual('S', debit['authority_domain']['principal'])
        self.assertNotIn('owner_admission', debit)
        self.assertEqual([True], debit['risk'])
