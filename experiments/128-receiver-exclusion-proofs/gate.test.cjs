'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {parseSources}=require('../116-cross-contract-source-authorization/source-ast.cjs');
const {makeGate}=require('./gate.cjs');
function inspect(code,method='run',extra=[]) {
  const {views}=parseSources([{path:'B.sol',text:'pragma solidity ^0.8.20;\n'+code},...extra]);
  const v=views.find(v=>v.path==='B.sol');
  const c=v.tree.nodes.find(n=>n.name==='B'), fn=c.nodes.find(n=>n.name===method);
  return makeGate(views)({receiver:'B',entry:v.location(fn),receiverDeclaration:v.location(c)});
}
const pref='contract B { address a; address b; uint n; constructor(){a=msg.sender;b=msg.sender;} ';
const effect='function run() external {require(msg.sender==a||msg.sender==b);n++;}}';
test('both members of an authority disjunction need protected writers',()=>{
  const ok=inspect(pref+'function set(address x) external {require(msg.sender==a);b=x;}'+effect);
  assert.equal(ok.proof.kind,'configured_caller');
  assert.equal(ok.proof.fields.length,2);
  for(const writer of ['function set(address x) external {b=x;}',
    'function set(address x) external {go(x);} function go(address x) internal {b=x;}',
    'function set(address x) external {assembly{sstore(1,x)}}'])
    assert.equal(inspect(pref+writer+effect).lane,'review');
});
test('a conditional modifier that can skip its body cannot discharge a caller check',()=>{
  assert.equal(inspect(pref+'modifier sometimes(){if(n==1){_;}else{n++;}} function run() external sometimes {require(msg.sender==a||msg.sender==b);n++;}}').lane,'review');
});
test('an open configuration path is never protected by a later identity check',()=>{
  assert.equal(inspect(pref+'function set(address x) external {b=x;require(msg.sender==b);}'+effect).lane,'review');
});
const iface={path:'interfaces/I.sol',text:'pragma solidity ^0.8.20; interface I { function run() external; }'};
const local='import {I} from "./interfaces/I.sol"; import {Missing} from "./Unavailable.sol"; contract B is I { address immutable peer; uint flag; constructor(address x){peer=x;} error Denied(); modifier gate(){_check();_;} modifier lock(){require(flag==0);flag=1;_;flag=0;} function _check() internal view {if(msg.sender!=peer) revert Denied();} function run() external override lock gate {flag=4;} }';
test('exact local immutable comparisons with typed interface bases survive an unrelated missing import',()=>{
  assert.equal(inspect(local,'run',[iface]).proof.kind,'local_immutable_caller');
  for (const source of [local.replace('address immutable peer','address peer'),local.replace('internal view {if','internal view virtual {if'),
    local.replace('require(flag==0);flag=1;_;flag=0;','if(flag==0){_;}else{flag=0;}'),
    local.replace('gate(){_check();','gate(){_;_check();'),local.replace('import {Missing}','import * as Wild')])
    assert.equal(inspect(source,'run',[iface]).lane,'review');
  assert.equal(inspect(local,'run',[]).lane,'review');
});
const token='contract B {mapping(address=>uint) public balanceOf; mapping(address=>mapping(address=>uint)) public allowance; ';
const transfer='function transfer(address to,uint amount) external returns(bool){uint n=balanceOf[msg.sender];require(n>=amount);balanceOf[msg.sender]=n-amount;balanceOf[to]+=amount;return true;}';
const approved='function approve(address spender,uint amount) external returns(bool){allowance[msg.sender][spender]=amount;return true;}';
test('caller-funded transfers and caller-issued allowances need a closed body',()=>{
  for (const [fn,name] of [[transfer,'transfer'],[approved,'approve']]) assert.equal(inspect(token+fn+'}',name).proof.kind,'caller_scoped_ledger');
  for (const code of [approved.replace('[msg.sender][spender]','[spender][msg.sender]'),
    approved.replace('return true;','balanceOf[spender]=amount;return true;'),
    approved.replace('return true;','payable(spender).transfer(amount);return true;')])
    assert.equal(inspect(token+code+'}','approve').lane,'review');
  assert.equal(inspect(token+transfer.replace('balanceOf[to]+=amount;','balanceOf[to]=n+amount;')+'}','transfer').lane,'review');
});
test('an allowance must bind the owner and actual spender even on the unlimited branch',()=>{
  const spend='function transferFrom(address from,address to,uint amount) external returns(bool){uint a=allowance[from][msg.sender];if(a!=type(uint).max){require(a>=amount);allowance[from][msg.sender]=a-amount;}require(balanceOf[from]>=amount);balanceOf[from]-=amount;balanceOf[to]+=amount;return true;}';
  const standard=spend.replace('type(uint).max','type(uint256).max');
  assert.equal(inspect(token+standard+'}','transferFrom').proof.kind,'caller_scoped_ledger');
  for(const code of [standard.replaceAll('allowance[from][msg.sender]','allowance[from][to]'),
    standard.replace('a!=type(uint256).max','a==type(uint256).max'),standard.replace('require(a>=amount);','')])
    assert.equal(inspect(token+code+'}','transferFrom').lane,'review');
});
test('object-scoped units must debit the caller and credit the same asset and amount',()=>{
  const code='contract B{mapping(address=>mapping(address=>uint)) public units;function run(uint n,address asset,address who) external {units[asset][msg.sender]-=n;units[asset][who]+=n;}}';
  assert.equal(inspect(code).proof.kind,'caller_scoped_units');
  for (const broken of [code.replace('[msg.sender]-=','[who]-='),code.replace('units[asset][who]+=','units[who][who]+='),
    code.replace('+=n','+=n+1'),code.replace('{units[asset]', '{unchecked{units[asset]').replace('+=n;}}','+=n;}}}')])
    assert.equal(inspect(broken).lane,'review');
});
test('per-account and aggregate ledgers must share the caller namespace on every reachable write',()=>{
  const code=`library Accounts { struct Account {uint balance;} function add(Account storage x,uint a) internal {x.balance+=a;} }
    contract B {mapping(address=>mapping(address=>Accounts.Account)) accounts; mapping(address=>Accounts.Account) totals; uint shared;
    function run(address user,uint amount) external {update(msg.sender,user,amount);}
    function update(address vault,address user,uint amount) internal {
      Accounts.Account storage account=accounts[vault][user];Accounts.add(account,amount);Accounts.add(totals[vault],amount);}
    }`;
  assert.equal(inspect(code).proof.kind,'caller_partitioned_accounts');
  for(const bad of [code.replace('totals[vault]','totals[user]'),code.replace('update(msg.sender,user,amount)','update(user,user,amount)'),
    code.replace('Accounts.add(account,amount);','shared+=amount;Accounts.add(account,amount);'),
    code.replace('x.balance+=a;','assembly{sstore(0,a)} x.balance+=a;'),
    code.replace('Accounts.Account storage account=', 'vault=user;Accounts.Account storage account=')])
    assert.equal(inspect(bad).lane,'review');
});
