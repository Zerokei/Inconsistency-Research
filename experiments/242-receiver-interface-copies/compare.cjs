'use strict';
const {loadSources} = require('../116-cross-contract-source-authorization/build.cjs');
const inventory = require('../119-source-authorization-workload/inventory.json');
const {original, repaired, screen, packets} = require('./build.cjs');
const {isDeepStrictEqual} = require('node:util');

const [projectId, focusReceiver, focusSignature] = process.argv.slice(2);
const sources = loadSources(inventory.projects.find(p => p.project_id === projectId));
const current = repaired.detect(sources).candidates;
const rows = screen(sources, current);
if (focusReceiver) {
  const found = rows.filter(r => r.candidate.receiver === focusReceiver && r.candidate.signature === focusSignature);
  if (found.length !== 1) throw new Error('Expected one evaluation entry');
  const {candidate, stage} = found[0];
  const [packet] = packets(projectId, sources, [candidate]);
  console.log(JSON.stringify({stage, packet}));
} else {
  const previous = original.detect(sources).candidates;
  const old = isDeepStrictEqual(current, previous) ? rows : screen(sources, previous);
  const summarize = list => list.map(({candidate: c, stage}) => ({
    id: [c.receiver,c.signature,c.entry.path,c.entry.start], stage,
    edges: c.edges.map(e => [e.caller,e.signature,e.site.path,e.site.start,e.site.end]),
  }));
  console.log(JSON.stringify({project: projectId, before: summarize(old), after: summarize(rows)}));
}
