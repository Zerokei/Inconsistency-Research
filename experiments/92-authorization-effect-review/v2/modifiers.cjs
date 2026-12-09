'use strict';
// Expose lexical placement of checks preceding a direct placeholder. Emit only
// visible lines in a resolved modifier applied to this archived entry.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const experiments = path.resolve(__dirname, '../..');
const {scope, prepare} = require(path.join(experiments, '75-authority-slot-writes/source.cjs'));
const {walk, sha,span} = require(path.join(experiments, '73-smt-path-feasibility/ast.cjs'));
const read = file => JSON.parse(fs.readFileSync(path.join(experiments, file)));
const inventory = read('86-full-detector-e2e/inventory.json');
const baseline = read('90-entry-parameter-taint/manifest.json');
function pinned(file, hash) {
  const raw = fs.readFileSync(path.join(experiments,file));
  assert.equal(sha(raw),hash,file);
  return JSON.parse(raw);
}
const groups = pinned('90-entry-parameter-taint/groups.json',baseline.groups_sha256);
const inputs = pinned('86-full-detector-e2e/inputs.json',baseline.packets_sha256);
const units = scope().units;
const entries = Object.keys(groups);
const notes = {};
for (const hash of new Set(entries.map(k => inventory[k].source))) {
  const src = prepare(units.find(u => u.sha === hash),process.env.AUTHORITY_AST_CACHE);
  const nodes = [...walk(src.tree)];
  const byId = new Map(nodes.map(n => [n.id,n]));
  for (const key of entries.filter(k => inventory[k].source === hash)) {
    notes[key] = [];
    const info = inventory[key];
    const fn = nodes.find(n => n.nodeType === 'FunctionDefinition' &&
      src.lineAt(n) === info.line && n.name === info.name);
    assert(fn,key);
    const file = hash.slice(0,10);
    const doc = inputs[key].documents.find(d => d.file === file);
    const visible = new Set(doc.lines.map(s => Number(s.split(' ',1)[0])));
    const shown = node => Array.from({length:src.lineAt({src:(span(node)[1]-1)+':0:0'})-src.lineAt(node)+1},
      (_,i)=>src.lineAt(node)+i).filter(l=>visible.has(l));
    for (const mod of fn.modifiers) {
      const def = byId.get(mod.modifierName.referencedDeclaration);
      if (def?.nodeType !== 'ModifierDefinition' || !visible.has(src.lineAt(def))) continue;
      const statements = def.body.statements;
      const stop = statements.findIndex(s => s.nodeType === 'PlaceholderStatement');
      if (stop < 0 || !visible.has(src.lineAt(statements[stop]))) continue;
      const prefix = statements.slice(0,stop).map(s => {
        const r = {node:s.nodeType, lines:shown(s)};
        if (s.nodeType === 'IfStatement') {
          r.then_lines=shown(s.trueBody);
          if (s.falseBody) r.else_lines=shown(s.falseBody);
        }
        return r;
      });
      if (!prefix.length || prefix.some(s=>s.lines.length===0)) continue;
      notes[key].push({file, modifier:src.text(mod.modifierName), line:src.lineAt(def),
        top_level_before_placeholder:prefix, placeholder_line:src.lineAt(statements[stop])});
    }
  }
}
const target=path.join(__dirname,'modifiers.json'), bytes=JSON.stringify(notes,null,2)+'\n';
if (fs.existsSync(target)) assert.equal(fs.readFileSync(target,'utf8'),bytes);
else fs.writeFileSync(target,bytes,{flag:'wx'});
console.log(entries.length,'entries;',Object.values(notes).filter(v=>v.length).length,'with visible modifier context');
