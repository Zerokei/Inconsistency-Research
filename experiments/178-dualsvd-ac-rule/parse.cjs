// Read one source file from stdin. No case IDs or GT labels enter the parser.
'use strict';
const fs = require('node:fs');
const parser = require(process.argv[2]);
const source = fs.readFileSync(0, 'utf8');
process.stdout.write(JSON.stringify(parser.parse(source, { loc: true })));
