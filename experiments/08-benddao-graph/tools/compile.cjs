// Exact-version compiler; install outside the repository, no source rewriting.
const fs = require('fs');
const path = require('path');
const solc = require(process.env.BENDDAO_SOLC_MODULE || '/private/tmp/benddao-solc/node_modules/solc');
if (solc.version() !== '0.8.25+commit.b61c2a91.Emscripten.clang') throw new Error('Frozen compiler version differs');
const root = path.resolve(__dirname, '../../..');
const exp = path.resolve(__dirname, '..');
const file = 'datasets/Code4rena/2024-07-benddao/source_code/IsolateLogic.sol';
const input = {language: 'Solidity', sources: {'source.sol': {content: fs.readFileSync(path.join(root, file), 'utf8')}}, settings: {outputSelection: {'*': {'': ['ast']}}}};
const output = JSON.parse(solc.compile(JSON.stringify(input)));
if ((output.errors || []).some(e => e.severity === 'error')) throw new Error(JSON.stringify(output.errors));
function frozen(relative, text) {
  const target = path.join(exp, relative);
  if (fs.existsSync(target) && fs.readFileSync(target, 'utf8') !== text) throw new Error('Frozen compiler artifact differs: ' + relative);
  fs.writeFileSync(target, text);
}
frozen('inputs/compiler-output.json', JSON.stringify(output));
frozen('provenance/compiler.json', JSON.stringify({version: solc.version(), settings: input.settings, source_name: 'source.sol'}, null, 2) + '\n');
console.log(solc.version());
