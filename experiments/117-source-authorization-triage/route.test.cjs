'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const {alternativeReceivers, ambiguousOnly} = require('./route.cjs');
const span = start => ({path:'source.sol',start,end:start+5});
function c(receiver, edges) {
  return {receiver, entry:span(100), edges:edges.map(n=>({site:span(n),resolution:'interface_implementation'}))};
}
test('defers candidates only if every producing site has indistinguishable receiver alternatives',()=>{
  const a=c('One',[1,8]), b=c('Two',[1,8]), unique=c('Solo',[21]);
  let sites=alternativeReceivers([a,b,unique]);
  assert(ambiguousOnly(a,sites));
  assert(!ambiguousOnly(unique,sites));
  b.edges.pop();
  sites=alternativeReceivers([a,b,unique]);
  assert(!ambiguousOnly(a,sites));
  assert(ambiguousOnly(b,sites));
  b.edges[0].allocation=span(40);
  assert(!ambiguousOnly(b,sites));
});
test('separate sites, repeated edges and differing binding evidence do not establish ambiguity',()=>{
  const a=c('One',[1,1]), b=c('Two',[21]);
  assert(!ambiguousOnly(a,alternativeReceivers([a,b])));
  b.edges[0].site=span(1);
  b.edges[0].dependencies=[{kind:'configuration_assignment',entry:span(41)}];
  assert(!ambiguousOnly(a,alternativeReceivers([a,b])));
});
