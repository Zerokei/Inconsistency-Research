'use strict';
const fs = require('node:fs');
const {compile} = require('../../Scanner/scanner/compiler.cjs');
const {build} = require('../../Scanner/scanner/authorization/frontend.cjs');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const ctx = compile(input.files, input.settings, require(input.compiler));
if (ctx.errors) throw new Error(ctx.errors.join('\n'));
const {rows, state} = build(ctx);
process.stdout.write(JSON.stringify({rows, state}));
