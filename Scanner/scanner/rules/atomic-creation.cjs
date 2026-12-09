'use strict';

const {sha} = require('./73-ast.cjs');
const reviewedScopes = require('../config/b3-atomic-creation.json');

// The reviewed creation arguments cover the exact audit scope and build. A
// changed dependency, target selection or compiler requires a fresh review.
function atomicCreationProofs({sources, units, version, auditConfigSha}) {
  const candidates = reviewedScopes.filter(s => s.compiler === version && s.audit_config_sha256 === auditConfigSha);
  const proofs = new Map();
  if (!candidates.length || units.length !== sources.length || units.some(u => u.mode !== 'typed')) return proofs;
  const scopeHash = sha(JSON.stringify(sources.map(s => [s.path,s.unit,s.role,s.sha256])));
  const scope = candidates.find(s => s.source_scope_sha256 === scopeHash);
  if (!scope) return proofs;

  const byPath = new Map(sources.map(s => [s.path,s]));
  for (const {path, contract, line, entry, writes, ...proof} of scope.proofs) {
    if (byPath.get(path)?.role !== 'production') continue;
    const anchors = proof.anchors.map(a => ({...a, sha256:byPath.get(a.path)?.sha256}));
    if (anchors.some(a => !a.sha256)) continue;
    proofs.set(JSON.stringify([path,contract,line,entry]), {
      ...proof, anchors, writes, source_scope_sha256:scopeHash, audit_config_sha256:auditConfigSha,
    });
  }
  return proofs;
}

function atomicCreationProof(proofs, candidate) {
  const proof = proofs.get(JSON.stringify([candidate.path,candidate.contract,candidate.line,candidate.entry]));
  if (!proof) return;
  const order = rows => rows.map(r => JSON.stringify(r)).sort().join('\n');
  if (order(proof.writes) === order(candidate.evidence.map(e => [e.field,e.writeLine]))) return proof;
}

module.exports = {atomicCreationProofs, atomicCreationProof};
