'use strict';

const test=require('node:test');
const assert=require('node:assert/strict');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {repaired}=require('../242-receiver-interface-copies/build.cjs');
const {indexSources,registryEvidence,roleEvidence,dynamicReceiver,receiverResolver}=require('./evidence.cjs');

const input=body=>[{path:'Protocol.sol',text:'pragma solidity ^0.8.20;\n'+body}];
test('a returned object is registered, looked up, and consumed by a blocking check',()=>{
  const sources=input(`
    contract Maker { function make() external returns(address) {return address(this);} }
    interface IBook { function chosen(address who) external view returns(address); }
    contract Book is IBook {
      Maker m; mapping(address=>address) saved;
      function assign(address who) external { address next=m.make(); saved[who]=next; }
      function unrelated(address who) external { m.make(); saved[who]=msg.sender; }
      function chosen(address who) public view returns(address){ return saved[who]; }
    }
    contract Action {
      IBook b;
      function configure(address prior) external { address x=b.chosen(msg.sender); require(x==prior); }
      function unused() external view returns(address){return b.chosen(msg.sender);}
    }`);
  const ix=indexSources(parseSources(sources).views);
  const c=repaired.detect(sources).candidates.find(c=>c.receiver==='Maker' && c.signature==='make()');
  const funcs=e=>registryEvidence(ix,e).filter(d=>d.kind==='state_registration_consumer').map(d=>d.signature);
  assert.deepEqual(funcs(c.edges.find(e=>e.signature==='assign(address)')),['configure']);
  assert.deepEqual(funcs(c.edges.find(e=>e.signature==='unrelated(address)')),[]);
});

test('dynamic origin and same-key boolean role writers are checked independently',()=>{
  const sources=input(`
    contract Endpoint {
      mapping(address=>bool) allowed; mapping(address=>bool) subtype; mapping(address=>bool) unrelated; uint stored;
      modifier authorized(){require(allowed[msg.sender]); _;}
      function enroll(address who,address another,bool flag) external {
        allowed[who]=true; subtype[who]=flag; unrelated[another]=flag;
      }
      function useSubtype(address who) external {if(subtype[who]) stored=1;}
      function write(uint x) external authorized {stored=x;}
    }
    contract Dispatcher {
      Endpoint fixedReceiver;
      function forward(Endpoint receiver,uint x) external {receiver.write(x);}
      function regular(uint x) external {fixedReceiver.write(x);}
    }`);
  const views=parseSources(sources).views, ix=indexSources(views);
  const c=repaired.detect(sources).candidates.find(c=>c.receiver==='Endpoint' && c.signature==='write(uint256)');
  assert.equal(dynamicReceiver(ix,c.edges.find(e=>e.signature.startsWith('forward('))),true);
  assert.equal(dynamicReceiver(ix,c.edges.find(e=>e.signature.startsWith('regular('))),false);
  const context=roleEvidence(receiverResolver(views),c);
  const decls=context.filter(d=>d.kind==='state_coindexed_declaration').map(d=>sources[0].text.slice(d.site.start,d.site.end));
  assert.equal(decls.length,1);
  assert.match(decls[0],/subtype/);
  assert.ok(context.some(d=>d.signature==='enroll' && d.kind==='state_membership_writer'));
  assert.ok(context.some(d=>d.signature==='useSubtype'));
});
