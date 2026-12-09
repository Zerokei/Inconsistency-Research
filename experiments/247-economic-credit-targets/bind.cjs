'use strict';
const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
const {sourceView, withFunctionDeclarations} = require('../_shared/src/detection/function_declarations.cjs');
const {packet, source} = JSON.parse(fs.readFileSync(0, 'utf8'));
const index = JSON.parse(execFileSync(process.execPath, [require.resolve('../231-taint-function-declarations/compile.cjs')], {
  input: JSON.stringify(source), maxBuffer: 32 * 1024 * 1024
}));
const file = index.source_sha256.slice(0, 12);
const sources = new Map([[file, {index, view: sourceView(fs.readFileSync(source.path))}]]);
process.stdout.write(JSON.stringify(withFunctionDeclarations(packet, sources)));
