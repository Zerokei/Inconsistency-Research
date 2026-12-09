'use strict';
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');

// Use the exact raw bytes solc used; offsets in src are UTF-8 bytes.
function sourceView(raw) {
  const starts = [0];
  for (let i = 0; i < raw.length; i++) if (raw[i] === 10) starts.push(i + 1);
  function lineAt(pos) {
    let lo = 0, hi = starts.length;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (starts[mid] <= pos) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }
  return {raw, starts, lineAt, sha256:createHash('sha256').update(raw).digest('hex')};
}

function declarationIndex(tree, raw, compiler) {
  assert.equal(tree.nodeType, 'SourceUnit');
  const view = sourceView(raw);
  const functions = [];
  function record(fn, owner) {
    let kind = fn.kind;
    if (!kind) {
      // Compact AST before "kind": isConstructor is supplied by solc.
      assert.equal(typeof fn.isConstructor, 'boolean', 'unsupported function AST');
      kind = fn.isConstructor ? 'constructor' : (fn.name ? 'function' : 'fallback');
    }
    const isConstructor = kind === 'constructor';
    if (typeof fn.isConstructor === 'boolean') assert.equal(fn.isConstructor, isConstructor);
    assert.ok(['public','private','external','internal'].includes(fn.visibility));
    const [start,length] = fn.src.split(':').map(Number);
    assert.ok(length > 0 && start >= 0 && start + length <= raw.length);
    const types = fn.parameters.parameters.map(p =>
      p.typeDescriptions.typeString.replace(/ (memory|storage|calldata)( ref| pointer)?/g, ''));
    functions.push({declaring_contract:owner, signature:(fn.name || kind)+'('+types.join(',')+')',
      start_byte:start, end_byte:start+length, start_line:view.lineAt(start),
      end_line:view.lineAt(start+length-1), kind, isConstructor, visibility:fn.visibility});
  }
  for (const node of tree.nodes) {
    if (node.nodeType === 'FunctionDefinition') record(node, null);
    if (node.nodeType === 'ContractDefinition') {
      for (const fn of node.nodes) if (fn.nodeType === 'FunctionDefinition') record(fn, node.name);
    }
  }
  return {source_sha256:view.sha256, compiler, functions};
}

// The hash identifies the compiled source. A fragment can occupy part of one line;
// use its actual text to avoid attributing adjacent declarations to it.
function visibleRanges(doc, view) {
  const numbered = doc.lines.map(s => {
    const m = /^(\d+) (.*)$/s.exec(s);
    assert.ok(m, 'invalid numbered source');
    const line = Number(m[1]);
    assert.ok(line > 0 && line <= view.starts.length, 'line outside compiled source');
    return {line, text:m[2]};
  });
  if (!doc.fragment) {
    return numbered.filter(l => l.text.trim()).map(l =>
      [view.starts[l.line-1], view.starts[l.line] ?? view.raw.length]);
  }
  assert.ok(numbered.length && numbered.every((l,i) => l.line === numbered[0].line + i));
  const first = view.starts[numbered[0].line-1];
  const last = view.starts[numbered.at(-1).line] ?? view.raw.length;
  const window = view.raw.subarray(first,last);
  // Preserve each source line's original terminator, including mixed LF/CRLF.
  const needle = Buffer.from(numbered.map(({line,text},i) => {
    if (i === numbered.length-1) return text;
    return text + (view.raw[view.starts[line]-2] === 13 ? '\r\n' : '\n');
  }).join(''));
  const pos = window.indexOf(needle);
  assert.ok(pos >= 0 && window.indexOf(needle,pos+1) < 0, 'unbound or ambiguous source fragment');
  return [[first+pos, first+pos+needle.length]];
}

function withFunctionDeclarations(packet, sources) {
  const visible = new Map();
  for (const doc of packet.documents) {
    const source = sources.get(doc.file);
    assert.ok(source && source.index.source_sha256.startsWith(doc.file) &&
      source.view.sha256 === source.index.source_sha256, 'unknown document source');
    const ranges = visible.get(doc.file) || [];
    ranges.push(...visibleRanges(doc, source.view));
    visible.set(doc.file, ranges);
  }
  const [entryFile,entryLine,entrySignature] = packet.observations.entry;
  const files = [];
  const normalized = s => s.replace(/\baddress payable\b/g,'address');
  const entries = [];
  for (const [file,ranges] of visible) {
    const {index} = sources.get(file);
    const functions = index.functions.filter(f =>
      ranges.some(([start,end]) => start < f.end_byte && f.start_byte < end));
    for (const f of functions) {
      if (file === entryFile && f.start_line === entryLine &&
          normalized(f.signature) === normalized(entrySignature)) entries.push({file, start_byte:f.start_byte});
    }
    files.push({file, source_sha256:index.source_sha256, compiler:index.compiler, functions});
  }
  assert.equal(entries.length, 1, 'entry not uniquely bound to a visible compiled declaration');
  return {...packet, observations:{...packet.observations, compiler_declarations:{entry:entries[0],files}}};
}
module.exports = {sourceView, declarationIndex, withFunctionDeclarations};
