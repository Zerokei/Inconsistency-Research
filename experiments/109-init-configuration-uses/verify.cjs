"use strict";
const assert = require("node:assert/strict");
const {sha} = require("../73-smt-path-feasibility/ast.cjs");
const {compile,sourceUnit} = require("../75-authority-slot-writes/source.cjs");
const {indexSources} = require("./task-builder.cjs");
const source = `pragma solidity ^0.8.0;
interface Book { function accepts(uint v) external view returns (bool); }
contract Config {
  uint fraction; Book book; bool fresh;
  function setup(uint rate, Book b) external { fraction=rate; book=b; fresh=true; }
  function quote(uint x) external view returns(uint) { return x*fraction/100; }
  function eligible(uint x) external view { require(book.accepts(x)); }
  function shadow(uint fraction) external pure returns(uint) { return 2*fraction; }
}
contract Second { uint fraction; function quote() external view returns(uint) { return 3*fraction; } }`;
for (const typed of [true,false]) {
  const tree = compile("0.8.17",source,!typed);
  const sha256 = sha(source);
  const unit = sourceUnit({file:"Fixture.sol",sha:sha256,typed}, Buffer.from(source),tree,typed?"typed":"syntax");
  const packet = indexSources([unit])({sha:sha256,contract:"Config",fn:"setup",line:5});
  const byName = Object.fromEntries(packet.configuration_writes.map(s=>[s.declaration.name,s]));
  assert.equal(byName.fraction.assignments[0].rhs_kind,"function_parameter");
  assert.deepEqual(byName.fraction.uses.map(c=>[c.role,c.count,c.name]),[["arithmetic",1,"quote"]]);
  assert.equal(byName.book.uses[0].role,"call_in_guard");
  assert.equal(byName.fresh.assignments[0].rhs_kind,"literal");
  assert.equal(byName.fresh.uses.length,0);
}
console.log("Passed typed and syntax-only controls for fee, receiver, constant and shadowed names.");
