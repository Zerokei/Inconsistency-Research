'use strict';
const fs = require('node:fs');
const solc = require(process.argv[2]);
const input = fs.readFileSync(0, 'utf8');
const compile = solc.compileStandardWrapper || solc.compile;
const output = JSON.parse(compile.call(solc, input));
const errors = (output.errors || []).filter(e => e.severity === 'error');
if (errors.length) {
  throw Error(errors.slice(0, 4).map(e => e.formattedMessage).join('\n'));
}
const byId = new Map(Object.entries(output.sources).map(([path, unit]) => [unit.ast.id, path]));
const graph = {};
for (const [path, unit] of Object.entries(output.sources)) {
  const imports = unit.ast.nodes.filter(n => n.nodeType === 'ImportDirective');
  graph[path] = {};
  for (const directive of imports) {
    const target = byId.get(directive.sourceUnit);
    if (target === undefined || target !== directive.absolutePath)
      throw Error('Unbound compiler import in ' + path + ': ' + directive.file);
    graph[path][directive.file] = target;
  }
}
process.stdout.write(JSON.stringify({version: solc.version(), graph}));
