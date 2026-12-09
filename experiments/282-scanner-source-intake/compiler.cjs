'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {createRequire} = require('node:module');
const root = path.resolve(__dirname, '../..');
const scanner = createRequire(path.join(root, 'Scanner/package.json'));
const semver = scanner('semver');
const releases = require('./compilers.json').releases;
const historic = require('../73-smt-path-feasibility/ast.cjs');
const local = new Set();
for (const dir of ['16-gt-evidence-sufficiency-audit','17-generic-expansion-validation']) {
  const base = path.join(root, 'experiments', dir, 'environment/solcjs/node_modules');
  for (const name of fs.readdirSync(base)) {
    const m = name.match(/^solc-(\d+)-(\d+)-(\d+)(?:-exact)?$/);
    if (m) local.add(m.slice(1).join('.'));
  }
}
function load(version) {
  if (version === '0.8.1')
    return require('../17-generic-expansion-validation/environment/solcjs-exact/0.8.1');
  if (local.has(version)) return historic.compiler(version);
  const release = releases[version];
  if (!release) throw Error('No pinned compiler ' + version);
  const file = path.join(root,'misc/.cache/scanner-source-intake/solc',release.path);
  const hash = createHash('sha256').update(fs.readFileSync(file)).digest('hex');
  if ('0x'+hash !== release.sha256) throw Error('Compiler checksum mismatch ' + version);
  return scanner('solc/wrapper')(require(file));
}
function select(requested, sources) {
  if (requested) {
    const version = semver.valid(String(requested).replace(/^v/,'')) || semver.coerce(requested)?.version;
    if (!version) throw Error('Invalid requested compiler '+requested);
    return version.split('+')[0];
  }
  const ranges = sources.flatMap(s => {
    const code = s.text.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g,' ');
    return [...code.matchAll(/\bpragma\s+solidity\s+([^;]+);/g)].map(m=>m[1].trim());
  });
  const choices = ['0.8.25', ...[...new Set([...local, ...Object.keys(releases)])].sort(semver.rcompare)];
  const match = choices.find(v=>ranges.every(r=>semver.satisfies(v,r)));
  if (!match) throw Error('No compatible pinned compiler for '+[...new Set(ranges)].join(', '));
  return match;
}
module.exports = {load, select};
