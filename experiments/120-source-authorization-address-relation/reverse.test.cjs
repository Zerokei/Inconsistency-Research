'use strict';

const assert = require('node:assert/strict');
const test = require('node:test');
const { parseSources } = require('../116-cross-contract-source-authorization/source-ast.cjs');
const { makeReverse } = require('./reverse.cjs');

function fixture(main, others = []) {
  const input = [{ path: 'main.sol', text: main }, ...others];
  const { views, unresolved } = parseSources(input);
  assert.deepEqual(unresolved, []);
  const reverse = makeReverse(views);
  return {
    views,
    relation(upstream, name = 'Sink', path = 'main.sol') {
      const callerView = views.find((view) => view.path === path);
      const caller = callerView.tree.nodes.find((node) => node.nodeType === 'ContractDefinition' && node.name === upstream);
      const method = caller.nodes.find((node) => node.name === 'forward');
      const view = views.find((candidate) => candidate.path === 'main.sol');
      const receiver = view.tree.nodes.find((node) => node.nodeType === 'ContractDefinition' && node.name === name);
      return reverse({ receiver: name, receiverDeclaration: view.location(receiver) },
        { caller: upstream, callerEntry: callerView.location(method) });
    },
  };
}

test('finds an inherited configuration field of the exact upstream type', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    contract AlphaRouter { function forward() external {} }
    contract Config {
      AlphaRouter private upstream;
      constructor(address configured) { upstream = AlphaRouter(configured); }
    }
    contract Sink is Config { constructor(address configured) Config(configured) {} }
  `);
  assert.equal(source.relation('AlphaRouter').kind, 'concrete_type');
  assert.equal(source.relation('AlphaRouter').confirmed, true);
});

test('finds a concrete parameter assigned to a scalar address field', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    contract AlphaRouter { function forward() external {} }
    contract Sink {
      address private router;
      constructor(AlphaRouter configured) { router = address(configured); }
    }
  `);
  assert.equal(source.relation('AlphaRouter').kind, 'concrete_write');
});

test('finds a direct creation site paired with receiver construction writes', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    contract AlphaRouter {
      function forward() external { new Sink(); new SecondSink(address(this)); }
    }
    contract Sink { address private upstream; constructor() { upstream = msg.sender; } }
    contract SecondSink { address private upstream; constructor(address r) { upstream = r; } }
  `);
  assert.ok(source.relation('AlphaRouter').deployment);
  assert.ok(source.relation('AlphaRouter', 'SecondSink').deployment);
});

test('keeps exact component names as clues and drops generic, partial and unwritten names', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    contract AlphaRouter { function forward() external {} }
    contract Router { function forward() external {} }
    contract Config { address internal _alphaRouter; }
    contract Sink is Config { constructor(address r) { _alphaRouter = r; } }
    contract Partial { address private alpha; constructor(address r) { alpha = r; } }
    contract Generic { address private router; constructor(address r) { router = r; } }
    contract Unwritten { address private alphaRouter; }
    contract Empty { address private alphaRouter = address(0); }
  `);
  assert.equal(source.relation('AlphaRouter').kind, 'component_name');
  assert.equal(source.relation('AlphaRouter').confirmed, false);
  assert.equal(source.relation('AlphaRouter', 'Partial'), null);
  assert.equal(source.relation('Router', 'Generic'), null);
  assert.equal(source.relation('AlphaRouter', 'Unwritten'), null);
  assert.equal(source.relation('AlphaRouter', 'Empty'), null);
});

test('accepts an explicitly inherited component type as a clue', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    interface IAlphaRouter { function forward() external; }
    contract AlphaRouter is IAlphaRouter { function forward() external override {} }
    contract Sink { IAlphaRouter private upstream; constructor(IAlphaRouter r) { upstream = r; } }
  `);
  assert.equal(source.relation('AlphaRouter').kind, 'declared_interface');
  assert.equal(source.relation('AlphaRouter').confirmed, false);
});

test('resolves imported aliases by declaration and rejects a same-name contract', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    import {AlphaRouter as Forwarder} from './Left.sol';
    contract Sink { Forwarder private upstream; constructor(Forwarder r) { upstream = r; } }
  `, ['Left.sol', 'Right.sol'].map((path) => ({ path, text: `pragma solidity ^0.8.0;
    contract AlphaRouter { function forward() external {} }` })));
  assert.deepEqual(source.views.map(({ mode }) => mode), ['typed', 'typed', 'typed']);
  assert.equal(source.relation('AlphaRouter', 'Sink', 'Left.sol').kind, 'concrete_write');
  assert.equal(source.relation('AlphaRouter', 'Sink', 'Right.sol'), null);
});

test('syntax mode does not confuse a shadowed name with an inherited scalar field', () => {
  const source = fixture(`pragma solidity ^0.8.0;
    import './Missing.sol';
    contract AlphaRouter { function forward() external {} }
    contract Config { address internal alphaRouter; }
    contract Sink is Config { function init(address alphaRouter, address r) external { alphaRouter = r; } }
    contract Configured is Config { constructor(address r) { alphaRouter = r; } }
  `);
  assert.equal(source.views[0].mode, 'syntax');
  assert.equal(source.relation('AlphaRouter'), null);
  assert.equal(source.relation('AlphaRouter', 'Configured').kind, 'component_name');
});

test('an explicit unresolved base name supports a unique configured role clue', () => {
  const input = `pragma solidity ^0.8.0;
    import {MissingConnector} from './Missing.sol';
    contract Forwarder is MissingConnector { function forward() external {} }
    contract Sink {
      address private immutable missingConnector;
      constructor(address connector) { missingConnector = connector; }
    }
  `;
  const source = fixture(input);
  assert.equal(source.views[0].mode, 'syntax');
  const clue = source.relation('Forwarder');
  assert.equal(clue.kind, 'component_name');
  assert.equal(clue.confirmed, false);
  assert.equal(clue.unresolvedBase, true);

  const ambiguous = fixture(input + `contract AnotherForwarder is MissingConnector {}`);
  assert.equal(ambiguous.relation('Forwarder'), null);
});
