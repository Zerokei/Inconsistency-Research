'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {original, repaired} = require('./build.cjs');
const iface = 'interface IPort { function save(uint256 v) external; }';
const source = (path, text) => ({path,text:'pragma solidity ^0.8.20;\n' + text});
const caller = source('Caller.sol', `import "./IPort.sol";
contract Caller {
  IPort port;
  function put(uint256 v) external { port.save(v); }
  function send(address to, uint256 v) external { IPort(to).save(v); }
}`);
const implementation = name => source(name + '.sol', iface +
  ' contract ' + name + ' is IPort { uint n; function save(uint256 v) external { n = v; } }');
const sinks = (engine, sources) => engine.detect(sources).candidates.filter(c=>c.signature==='save(uint256)');

test('identical copies preserve source sites and all explicitly implementing receivers', () => {
  const sources = [caller,implementation('PortOne'),implementation('PortTwo')];
  assert.equal(sinks(original,sources).length,0);
  const actual = sinks(repaired,sources);
  assert.deepEqual(actual.map(r=>r.receiver).sort(),['PortOne','PortTwo']);
  for (const r of actual) {
    assert.deepEqual(r.edges.map(e=>caller.text.slice(e.site.start,e.site.end)),['port.save(v)','IPort(to).save(v)']);
    assert.ok(r.edges.every(e=>e.resolution==='interface_implementation' && !e.allocation));
  }
});

test('conflicting interface copies cannot supply a missing imported declaration', () => {
  const conflict = source('Unrelated.sol',iface.replace('uint256','address'));
  assert.equal(sinks(repaired,[caller,implementation('PortOne'),conflict]).length,0);
});
