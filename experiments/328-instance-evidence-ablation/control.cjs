'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const solc = require('../../Scanner/node_modules/solc');
const {compile} = require('../../Scanner/scanner/compiler.cjs');
const {build} = require('../../Scanner/scanner/authorization/frontend.cjs');
const text = fs.readFileSync(0, 'utf8');
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
const path = 'Input.sol';
const file = {path, unit:path, text, target_scope:{dependency_only_sections:[]}, role:'production', sha256:sha(text)};
const binary = JSON.parse(solc.compile(JSON.stringify({language:'Solidity',
  sources:{[path]:{content:text}}, settings:{outputSelection:{'*':{'*':['evm.bytecode.object']}}}})));
if (binary.errors?.some(e => e.severity === 'error')) throw Error(JSON.stringify(binary.errors));
const ctx = compile([file], {}, solc);
if (ctx.errors) throw Error(ctx.errors.join('\n'));
const {rows,state} = build(ctx,false);
for (const row of rows) {
  if (!row.ir) throw Error(row.error);
  row.entry.ir = sha(JSON.stringify(row.ir));
  row.entry.codegen = !!binary.contracts[path][row.entry.host].evm.bytecode.object;
}
process.stdout.write(JSON.stringify({rows,state,compiler:solc.version(),source_sha256:file.sha256}));
