'use strict';

const {makeFilter} = require('./117-filter.cjs');

function siteId(span) {
  return JSON.stringify([span.path, span.start, span.end]);
}

const bindingKinds = new Set(['receiver_declaration','configuration_declaration','configuration_assignment',
  'receiver_creation','argument_binding','return_binding']);

// Group alternatives by the actual source callsite, never by method name alone.
function alternativeReceivers(candidates) {
  const sites = new Map();
  for (const candidate of candidates) {
    const declaration = candidate.receiverDeclaration || candidate.entry;
    const receiver = JSON.stringify([candidate.receiver, declaration.path, declaration.start]);
    for (const edge of candidate.edges) {
      const key = siteId(edge.site);
      if (!sites.has(key)) sites.set(key, {receivers:new Set(), bindings:new Set()});
      const group = sites.get(key);
      group.receivers.add(receiver);
      const bindings = (edge.dependencies || []).filter(d => bindingKinds.has(d.kind))
        .map(d => JSON.stringify([d.kind, d.entry && siteId(d.entry), d.site && siteId(d.site)])).sort();
      group.bindings.add(JSON.stringify(bindings));
    }
  }
  return sites;
}

const interfaceMatches = new Set([
  'compatible_interface', 'interface_implementation', 'partial_interface_hypothesis',
  'imported_interface_hypothesis', 'selector_type_hypothesis'
]);

function ambiguousOnly(candidate, alternatives) {
  if (!candidate.edges.length) return false;
  return candidate.edges.every(edge => {
    const group = alternatives.get(siteId(edge.site));
    return !edge.allocation && interfaceMatches.has(edge.resolution) &&
      group?.receivers.size > 1 && group.bindings.size === 1;
  });
}

function route(sources, candidates) {
  const classify = makeFilter(sources, candidates);
  const alternatives = alternativeReceivers(candidates);
  return candidates.map(candidate => {
    const local = classify(candidate);
    const ambiguous = ambiguousOnly(candidate, alternatives);
    if (local.lane === 'defer') return {candidate, ...local, ambiguous};
    if (ambiguous) {
      const bySite = new Map(candidate.edges.map(edge => [siteId(edge.site), edge.site]));
      const evidence = Array.from(bySite, ([key, site]) => ({
        kind:'multiple_possible_receivers', ...site, receivers:alternatives.get(key).receivers.size
      }));
      return {candidate, lane:'defer', reason:'receiver_binding_needed', evidence, ambiguous};
    }
    return {candidate, ...local, ambiguous};
  });
}

module.exports = {alternativeReceivers, ambiguousOnly, route};
