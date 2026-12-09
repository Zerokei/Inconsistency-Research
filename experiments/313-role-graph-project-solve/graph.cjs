'use strict';
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const {input, unitsFor, entryList, irFor, model, sha} = require('./frontend.cjs');
const {compact, declarations} = require('./effects.cjs');
const [job, number, folder] = process.argv.slice(2);
const {profile, receipt} = input(job, Number(number));
const out = {groups: [], uncompiled: receipt.uncompiled};
fs.mkdirSync(path.join(folder, 'ir'), {recursive: true});
for (const group of receipt.groups) {
  const stats = {ast_sha256: group.ast_sha256, production: group.production, entries: [], mode: group.mode};
  out.groups.push(stats);
  if (group.mode === 'legacy') {
    stats.issue = 'Legacy compiler AST lacks typed declaration references';
    continue;
  }
  const units = unitsFor(profile, group, folder);
  const {entries, m} = entryList(units);
  const names = new Map(units.map(u => [u.sha, u.path]));
  stats.state = declarations(m, new Set(entries.map(e => e.host)));
  for (const row of entries) {
    const unit = m.source(row.fn), loc = unit.location(row.fn);
    const item = {host: row.host.name, host_file: row.u.path, owner: row.decl.name, file: unit.path, signature: model.signature(row.fn),
      kind: row.fn.kind || 'function', line: loc.startLine, end: loc.endLine, codegen: row.emitted};
    stats.entries.push(item);
    try {
      const ir = irFor(units, row);
      const packed = compact(ir, m, names);
      const bytes = Buffer.from(JSON.stringify(packed)), h = sha(bytes);
      const dest = path.join(folder, 'ir', h + '.json.gz');
      if (!fs.existsSync(dest)) {
        const temp = dest + '.' + process.pid + '.tmp';
        fs.writeFileSync(temp, zlib.gzipSync(bytes, {level: 1}));
        fs.renameSync(temp, dest);
      }
      item.ir = h;
      item.bounded = ir.bounds.truncated;
    } catch (error) { item.error = error.message.slice(0, 300); }
  }
}
process.stdout.write(zlib.gzipSync(JSON.stringify(out), {level: 1}));
