'use strict';

const fs = require('node:fs');
const { compile } = require('../../../Scanner/scanner/compiler.cjs');
const { load, select } = require('../../282-scanner-source-intake/compiler.cjs');

const job = JSON.parse(fs.readFileSync(0, 'utf8'));
try {
  const version = select(job.compiler, job.sources);
  const solc = load(version);
  if (job.compiler_identity_only) {
    console.log(JSON.stringify({version, compiler: solc.version(), status: 'unclosed_imports'}));
    process.exit(0);
  }
  const result = compile(job.sources, job.settings, solc);
  for (const view of result.views ?? []) {
    const source = job.sources.find(source => source.path === view.path);
    for (const section of source.target_scope.dependency_only_sections) {
      for (const contract of section.contracts) {
        const node = view.tree.nodes.find(node => node.nodeType === 'ContractDefinition' && node.name === contract);
        if (!node || view.production(node)) throw Error('Auxiliary contract role not applied: ' + contract);
      }
    }
  }
  const output = {
    version,
    compiler: solc.version(),
    errors: result.errors || [],
    ast_sources: result.views?.length ?? 0,
    production_compiled: result.views?.filter(view => job.production.includes(view.path)).map(view => view.path) ?? [],
  };
  console.log(JSON.stringify(output));
} catch (error) {
  console.log(JSON.stringify({ errors: [String(error.message)] }));
}
