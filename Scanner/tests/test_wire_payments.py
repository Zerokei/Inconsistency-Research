import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scanner.__main__ import main
from scanner.authorization import pipeline, semantic_facts
from scanner.authorization.payment_result import success_at
from scanner.authorization.terms import FALSE


SOURCE = """pragma solidity ^0.8.0;
interface Token { function transfer(address to, uint256 n) external returns (bool); }
contract Book {
    address treasury;
    address approved;
    constructor(address payee, address asset) { treasury = payee; approved = asset; }
    function pay(address t, uint n) external {
        (bool ok,) = t.call(abi.encodeWithSignature("transfer(address,uint256)", treasury, n));
        require(ok);
        require(Token(t).transfer(treasury, n));
    }
    function uncheckedReturn(address t, uint n) external {
        (bool ok,) = t.call(abi.encodeWithSignature("transfer(address,uint256)", treasury, n));
        require(ok);
        Token(t).transfer(treasury, n);
    }
    function configured(address t, uint n) external {
        require(t == approved);
        (bool ok,) = t.call(abi.encodeWithSignature("transfer(address,uint256)", treasury, n));
        require(ok);
        require(Token(t).transfer(treasury, n));
    }
}
"""


class WirePaymentTests(unittest.TestCase):
    def scan(self, *, omit_references=False):
        views = set()

        def decisions(row, model, selected, bindings, immutable):
            # Exercise the real frontend and the path taken by archived rows without wireReferences.
            self.assertEqual(row['ir']['effects'][0]['k'], 'low_level_call')
            self.assertEqual(row['wire']['effects'][0]['k'], 'asset_transfer_intent')
            self.assertNotEqual(row['references']['effects']['0'], row['wireReferences']['effects']['0'])
            if omit_references:
                row = {k: v for k, v in row.items() if k != 'wireReferences'}
            for decision in semantic_facts.path_decisions(row, model, selected, bindings, immutable):
                _, _, _, graph, _ = decision
                view = graph.model
                self.assertIs(view.ir, row['wire'])
                self.assertIsNot(view.references, model.references)
                if omit_references:
                    self.assertEqual(view.references, {})
                    # A native transfer also needs an observation for its effect in this view.
                    native = {'i': 0, 'k': 'native_transfer_intent', 'dispatch': 'transfer'}
                    self.assertEqual(success_at(view, native, native), FALSE)
                else:
                    self.assertIs(view.references, row['wireReferences'])
                views.add(row['entry']['signature'])
                yield decision

        with TemporaryDirectory() as temp:
            src, out = Path(temp) / 'Book.sol', Path(temp) / 'out'
            src.write_text(SOURCE)
            argv = ['scanner', 'scan', str(src), '--static-only', '--detectors', 'E2', '--output', str(out)]
            with patch.object(sys, 'argv', argv), patch.object(pipeline, 'path_decisions', decisions):
                self.assertEqual(main(), 0)
            entries = json.loads((out / 'authorization-graphs.json').read_bytes())['entries']
        self.assertEqual(len(views), 3)
        return entries

    def assert_payments(self, entries, expected_paid):
        for row in entries:
            method = row['entry']['signature'].split('(')[0]
            decisions = [d for d in row['decisions'] if d['kind'] == 'custody asset choice']
            self.assertEqual(len(decisions), 2)
            for d in decisions:
                group = row['graphs'][d['graph']]
                has_payment = any(
                    edge['kind'] == 'FLOW' and any(source.get('site') == d['site'] for source in group['sources'][str(i)])
                    for i, edge in enumerate(group['graph']['edges'])
                )
                self.assertEqual(has_payment, d['effect'] == 1 and method in expected_paid)
                self.assertTrue(d['feasible'])
                # A payment can succeed even when the caller chose an unapproved asset.
                self.assertEqual(any(d['risk']), method != 'configured')

    def test_checked_return_and_unchecked_return(self):
        self.assert_payments(self.scan(), {'pay', 'configured'})

    def test_missing_wire_observations_do_not_reuse_the_primary_view(self):
        self.assert_payments(self.scan(omit_references=True), set())
