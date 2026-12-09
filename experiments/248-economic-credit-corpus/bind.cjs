'use strict';
const fs = require('node:fs');
const {sourceView, withFunctionDeclarations} = require('../_shared/src/detection/function_declarations.cjs');
const {sources,packets} = JSON.parse(fs.readFileSync(0,'utf8'));
const index = new Map(Object.entries(sources).map(([key,base]) => [key,{
  view:sourceView(fs.readFileSync(base+'.sol')), index:JSON.parse(fs.readFileSync(base+'.index'))
}]));
process.stdout.write(JSON.stringify(packets.map(packet => {
  try { return {packet:withFunctionDeclarations(packet,index)}; }
  catch (error) { return {error:error.message}; }
})));
