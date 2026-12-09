// Rebuild the frozen arrays into memory and compare their exact bytes.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const dir = path.join(__dirname, 'syntax-fix');
const names = new Set(['scope.json', 'entries.json', 'inputs.json']);
const write = fs.writeFileSync;
fs.writeFileSync = function (file, contents, ...rest) {
  if (typeof file === 'string' && path.dirname(file) === dir) {
    const name = path.basename(file);
    assert.ok(names.delete(name), 'Unexpected artifact ' + name);
    assert.ok(fs.readFileSync(file).equals(Buffer.from(contents)), name + ' changed');
    return;
  }
  return write.call(fs, file, contents, ...rest);
};
try {
  require('./syntax-fix/build.cjs');
  assert.equal(names.size, 0);
} finally {
  fs.writeFileSync = write;
}
