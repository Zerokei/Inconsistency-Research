'use strict';
const fs = require('fs');
const {compiler, input, root} = JSON.parse(fs.readFileSync(0, 'utf8'));
const wrapper = require('../../Scanner/node_modules/solc/wrapper');
const solc = wrapper(require(compiler));
const files = input.sources;
input.sources = {[root]: files[root]};
const output = JSON.parse(solc.compile(JSON.stringify(input), {import: path =>
  Object.hasOwn(files, path) ? {contents: files[path].content} : {error: 'Missing registered import: '+path}
}));
const errors = (output.errors || []).filter(e => e.severity === 'error');
if (errors.length) throw Error(errors.map(e => e.formattedMessage).join('\n'));
process.stdout.write(JSON.stringify(Object.fromEntries(
  Object.entries(output.sources).map(([path, source]) => [path, source.ast])
)));
