'use strict';
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { loadSources } = require('../116-cross-contract-source-authorization/build.cjs');
const { parseSources } = require('../116-cross-contract-source-authorization/source-ast.cjs');
const { walk } = require('../73-smt-path-feasibility/ast.cjs');
const inventoryFile = require.resolve('../119-source-authorization-workload/inventory.json');
const bytes = fs.readFileSync(inventoryFile);
assert.equal(createHash('sha256').update(bytes).digest('hex'), require('./manifest.json').inventory_sha256);
const { projects } = JSON.parse(bytes);
const helpers = new Set(['_msgSender', 'msgSender']);

function count(project) {
  const files = loadSources(project);
  const possible = files.filter(f => /\b_?msgSender\b/.test(f.text) && /\bmsg\b/.test(f.text) && /\bsender\b/.test(f.text));
  const result = { mixedBodies: 0, mixedContracts: 0, unresolved: 0, possibleFiles: possible.length };
  if (!possible.length) return result;
  const { views, unresolved } = parseSources(possible);
  result.unresolved = unresolved.length;
  for (const view of views) {
    for (const contract of view.tree.nodes.filter(n => n.nodeType === 'ContractDefinition')) {
      let contractRaw = false, contractHelper = false;
      for (const fn of contract.nodes) {
        if (!['FunctionDefinition', 'ModifierDefinition'].includes(fn.nodeType) ||
            !fn.body || helpers.has(fn.name) || !view.production(fn)) continue;
        let raw = false, helper = false;
        for (const node of walk(fn.body)) {
          if (node.nodeType === 'MemberAccess' && node.memberName === 'sender' &&
              node.expression.name === 'msg') raw = true;
          if (node.nodeType === 'FunctionCall' && helpers.has(node.expression.name) &&
              node.expression.nodeType === 'Identifier' && node.arguments.length === 0) helper = true;
        }
        if (raw && helper) result.mixedBodies++;
        contractRaw ||= raw;
        contractHelper ||= helper;
      }
      if (contractRaw && contractHelper) result.mixedContracts++;
    }
  }
  return result;
}

if (process.argv[2]) {
  console.log(JSON.stringify(count(projects.find(p => p.project_id === process.argv[2]))));
} else {
  const results = projects.map(p => JSON.parse(execFileSync(process.execPath,
    [__filename, p.project_id], { encoding: 'utf8' })));
  const sum = key => results.reduce((total, r) => total + r[key], 0);
  const packages = key => results.filter(r => r[key] > 0).length;
  console.log(JSON.stringify({ totalPackages: results.length, possibleFiles: sum('possibleFiles'),
    unresolvedFiles: sum('unresolved'), unresolvedPackages: packages('unresolved'),
    mixedBodies: sum('mixedBodies'), packagesMixingInBody: packages('mixedBodies'),
    mixedContracts: sum('mixedContracts'), packagesMixingInContract: packages('mixedContracts') }, null, 2));
}
