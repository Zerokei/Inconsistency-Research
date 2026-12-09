'use strict';

const {parseSources} = require('../116-cross-contract-source-authorization/source-ast.cjs');
const {makeForward} = require('./forward.cjs');
const {makeReverse} = require('./reverse.cjs');

// An entry is reviewed once. Keep all of its original callers in its task even
// when only one call site supplied the address evidence.
function classify(sources, candidates) {
  if (!candidates.length) return [];
  const {views} = parseSources(sources);
  const forward = makeForward(views);
  const reverse = makeReverse(views);
  return candidates.map(candidate => {
    const edge_keys = [];
    const matched_edges = [];
    for (const edge of candidate.edges) {
      const key = JSON.stringify([edge.site.path, edge.site.startLine]);
      edge_keys.push(key);
      const f = forward(candidate, edge);
      const r = reverse(candidate, edge);
      if (!f && !r) continue;
      matched_edges.push({
        key, start:edge.site.start, end:edge.site.end,
        forward:f?.kind ?? null, reverse:r?.kind ?? null,
        strong_forward:f?.strength === 'bound', strong_reverse:r?.confirmed === true,
        forward_evidence:f, reverse_evidence:r,
      });
    }
    return {retained:matched_edges.length > 0,
      strong:matched_edges.some(e => e.strong_forward || e.strong_reverse), edge_keys, matched_edges};
  });
}

module.exports = {classify};
