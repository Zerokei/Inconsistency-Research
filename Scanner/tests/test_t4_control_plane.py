import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scanner.authorization.control_plane import CONTROL_PLANE, DeclarationIndex
from scanner.source import canonical, digest, read_project


class DeclarationSemantics(unittest.TestCase):
    def test_runtime_declarations_and_distinct_receipts(self):
        source = """pragma solidity ^0.8.0;
contract Counter {
    address immutable initial;
    uint internal policy;
    constructor() { initial = msg.sender; policy = 3; }
}
contract Sibling is Counter {
    function irrelevant() external view returns(bool) { return policy == 581; }
}
contract Service is Counter {
    struct Bucket { uint price; uint volume; }
    mapping(uint => Bucket) buckets;
    uint serial;
    function configure(uint n) external { policy = n; }
    function reset() external { policy = 0; }
    function quote(uint n) external view returns(uint) { return n * policy; }
    function record(uint n) external { Bucket storage bucket = buckets[n]; bucket.volume++; serial++; }
    function configureBucket(uint n, uint p) external { buckets[n].price = p; }
    function amount(uint n, uint size) external view returns(uint) { return size * buckets[n].price; }
}"""
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            path = work / 'Service.sol'
            path.write_text(source)
            _, files, settings, _ = read_project(path, None)
            engine = Path(__file__).resolve().parents[1] / 'scanner/engine.cjs'
            payload = dict(sources=files, settings=settings, components=[[path.name]], imports={path.name:[]},
                           detectors=['inventory'], graph_families=['inventory'], graph_dir=tmp, pair_compilers=[])
            run = subprocess.run(['node', str(engine)], input=canonical(payload), capture_output=True, check=True)
            result = json.loads(run.stdout)
            self.assertFalse(result['diagnostics'])
            group, = result['graph_groups']
            ir = json.loads((work / group).read_bytes())
            idx = DeclarationIndex(ir['units'], {path.name:source.encode()})
            contexts = list(idx.contexts(ir['rows']))

        calls = []
        check = self.assertEqual
        class Decider:
            def binary(self, state, proposition):
                check(proposition, CONTROL_PLANE)
                calls.append(state)
                answer = None if 'serial' in state['declaration'] else (
                    'no' if state['fields'] == ['uint volume'] else 'yes')
                return dict(status='fixture' if answer else 'missing_receipt', choice=answer,
                            request_sha256=digest(canonical(state)))

        reviews = list(idx.review(ir['rows'], Decider()))
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(reviews), len(contexts))
        self.assertCountEqual([r['outcome'] for r in reviews], ['accepted', 'accepted', 'rejected', 'incomplete'])
        policy, = (state for state in calls if 'policy' in state['declaration'])
        self.assertEqual({row[0] for row in policy['writes']}, {'configure(uint256)', 'reset()'})
        self.assertIn('policy = 3', policy['initialization'])
        self.assertTrue(any('n * policy' in read for read in policy['reads']))
        self.assertFalse(any('581' in read for read in policy['reads']))
        self.assertTrue(any(state['fields'] == ['uint price'] for state in calls))
        self.assertEqual(next(r['limitation'] for r in reviews if r['outcome'] == 'incomplete'), 'missing_receipt')
        unavailable = DeclarationIndex(ir['units'], {path.name:b''})
        incomplete = list(unavailable.review(ir['rows'], Decider()))
        self.assertEqual(len(incomplete), 4)
        self.assertEqual(len(calls), 4)
        self.assertTrue(all(r['outcome'] == 'incomplete' and r['limitation'] == 'missing_context'
                            for r in incomplete))

    def test_t4_end_to_end_graph_and_z3_coverage(self):
        from unittest.mock import patch
        import sys
        from scanner.__main__ import main as cli_main
        from scanner.authorization.decider import CreditDecider

        source = """pragma solidity ^0.8.0;
contract Protocol {
    address public owner;
    address public oracle;
    uint256 public fee;
    uint256 public reserve;

    constructor(address _oracle) {
        owner = msg.sender;
        oracle = _oracle;
        fee = 10;
    }

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    function isOwner(address a) internal view returns (bool) {
        return a == owner;
    }

    function safeSetFee(uint256 f) external onlyOwner {
        fee = f;
    }

    function safeSetOracle(address o) external onlyOwner {
        oracle = o;
    }

    function unsafeSetOracle(address o) external {
        oracle = o;
    }

    function unsafeResetFees() external {
        fee = 100;
    }

    function brokenGuardSetFee(uint256 f) external {
        isOwner(msg.sender);
        fee = f;
    }

    function recordTrade(uint256 amt) external {
        reserve += amt;
    }

    function quote(uint256 x) external view returns (uint256) {
        return (x * fee) / (reserve + 1) + uint160(oracle);
    }
}

contract BrokenOwner {
    address public owner;
    constructor() { owner = msg.sender; }
    function claimOwner(address next) external { owner = next; }
    function privileged() external view returns (bool) {
        require(msg.sender == owner, "no");
        return true;
    }
}"""
        def fake_binary(self, state, proposition):
            name = next(iter(proposition))
            if name == 'control_plane':
                decl = state.get('declaration', '')
                choice = 'no' if 'reserve' in decl else 'yes'
            elif name == 'admission':
                choice = 'yes' if 'owner' in str(state) else 'no'
            else:
                choice = 'no'
            req_sha = digest(canonical(dict(state=state, proposition=proposition)))
            row = dict(status='cache', choice=choice, request_sha256=req_sha)
            self.records[req_sha] = row
            return row

        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            contract = work / 'Protocol.sol'
            contract.write_text(source)
            out = work / 'out'
            with patch.object(CreditDecider, 'binary', fake_binary), \
                 patch.object(sys, 'argv', ['scanner', 'scan', str(contract),
                                            '--detectors', 'T4', '--semantic-first',
                                            '--output', str(out)]):
                code = cli_main()
            self.assertEqual(code, 0)
            rep = json.loads((out / 'report.json').read_text())
            items = rep['detectors']['T4']['items']
            flagged = {(i['contract'], i['entry']) for i in items}
            self.assertEqual(flagged, {
                ('Protocol', 'unsafeSetOracle(address)'),
                ('Protocol', 'unsafeResetFees()'),
                ('Protocol', 'brokenGuardSetFee(uint256)'),
                ('BrokenOwner', 'claimOwner(address)'),
            })
            self.assertNotIn(('Protocol', 'safeSetFee(uint256)'), flagged)
            self.assertNotIn(('Protocol', 'safeSetOracle(address)'), flagged)
            self.assertNotIn(('Protocol', 'recordTrade(uint256)'), flagged)

