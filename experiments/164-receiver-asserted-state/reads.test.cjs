'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {assertionReads,accessor}=require('./reads.cjs');
const src=`const {expect}=require('chai'); const Pool=artifacts.require('./Pool');
let pool; before(async function(){pool=await Pool.new();});
it("workflow",async function(){expect(await pool.credit(member)).to.equal(2);});`;
test('read only the observed side of a typed contract assertion',()=>{
  const reads=s=>assertionReads(s).map(r=>[r.contract,r.method,r.arity]);
  assert.deepEqual(reads(src),[['Pool','credit',1]]);
  for(const replacement of ['expect(2).to.equal(await pool.credit(member))',
    'expect(discard(await pool.credit(member))).to.equal(1)', 'await pool.credit(member)',
    'expect(await unknown.credit(member)).to.equal(2)']) {
    assert.deepEqual(reads(src.replace('expect(await pool.credit(member)).to.equal(2)',replacement)),[]);
  }
  assert.deepEqual(reads(src.replace('expect(await','pool=other;expect(await')),[]);
});
test('storage getter identity rejects a derived or reordered computation',()=>{
  const map={name:'values',stateVariable:true,id:7};
  const key={nodeType:'Identifier',referencedDeclaration:42};
  const mk=e=>({name:'read',nodeType:'FunctionDefinition',stateMutability:'view',visibility:'public',
    parameters:{parameters:[{id:42}]},modifiers:[],body:{statements:[{nodeType:'Return',expression:e}]}});
  const e={nodeType:'IndexAccess',indexExpression:key,baseExpression:{nodeType:'Identifier',referencedDeclaration:7}};
  const ctx=func=>({members:[map,func],byId:new Map([[7,map]])});
  assert.equal(accessor(ctx(mk(e)),'read',1),map);
  assert.equal(accessor(ctx(mk({...e,indexExpression:{...key,referencedDeclaration:17}})),'read',1),undefined);
  assert.equal(accessor(ctx(mk({nodeType:'BinaryOperation',leftExpression:e,operator:'+'})),'read',1),undefined);
});
