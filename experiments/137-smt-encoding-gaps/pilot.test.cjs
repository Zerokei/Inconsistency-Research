'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const {walk}=require('../73-smt-path-feasibility/ast.cjs');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {Encoding}=require('../135-always-passing-auth/proof.cjs');
const {Pilot,configurations}=require('./pilot.cjs');

test('whole-guard probes respect missing siblings, require combinations, and produce Boolean SMT terms',()=>{
  const text=`pragma solidity ^0.8.0;
    contract Sample {
      address owner; mapping(address=>bool) allowed; uint[] values;
      function isAllowed(address a) internal view returns(bool) {return allowed[a];}
      function validate(address a, uint end, int signedValue) external view {
        require(a != address(0));
        require(block.timestamp <= end);
        require(allowed[a] && a != address(0));
        require(values.length > 0);
        require(a != address(this) && isAllowed(a));
        require(end <= type(uint128).max);
        require(int256(end) >= type(int128).min);
        require(signedValue >= type(int128).min);
      }
    }`;
  const {views,unresolved}=parseSources([{path:'Sample.sol',text,target_scope:null}]);
  assert.equal(unresolved.length,0); assert.equal(views[0].mode,'typed');
  const ast=[...walk(views[0].tree)], byId=new Map(ast.map(n=>[n.id,n]));
  const decl=n=>byId.get(n.referencedDeclaration);
  const guards=ast.filter(n=>n.nodeType==='FunctionCall' && n.expression.name==='require').map(n=>n.arguments[0]);
  const expected=[[1,0,0,0,1],[0,1,0,0,1],[0,0,0,0,1],[0,0,1,0,1],[0,0,0,0,0],
    [0,0,0,1,1],[0,0,0,0,0],[0,0,0,1,1]];
  for(const [i,guard] of guards.entries()){
    assert.equal(new Encoding(decl).term(guard,'Bool'),null);
    for(const [j,key] of ['address','environment','read','bounds','all_four'].entries()){
      const encoder=new Pilot(decl,new Set(configurations[key]));
      const term=encoder.term(guard,'Bool');
      assert.equal(Number(Boolean(term)),expected[i][j],key+' / '+i);
      if(term){
        if(i===7) assert(term.includes('(_ bv'+((1n<<256n)-(1n<<127n))+' 256)'));
        const run=spawnSync('z3',['-in'],{encoding:'utf8',
          input:encoder.declarations()+'\n(define-fun guard () Bool '+term+')\n'});
        assert.equal(run.status,0,run.stdout);
      }
    }
  }
  assert.equal(guards.length,expected.length);
});
