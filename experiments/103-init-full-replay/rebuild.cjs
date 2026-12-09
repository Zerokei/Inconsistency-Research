// Provide registry 213 to the archived read-only byte-for-byte reconstruction.
const fs = require('node:fs');
const path = require('node:path');
const zlib = require('node:zlib');
const original = fs.readFileSync;
const registry = path.resolve(__dirname, '../../datasets/manifest.json');
const archived = zlib.gunzipSync(original(path.resolve(__dirname,'../99-initialization-audit/registry-213.json.gz')));
fs.readFileSync = function (file, ...args) {
  return file === registry ? archived : original.call(this,file,...args);
};
require('../99-initialization-audit/rebuild_check.cjs');
