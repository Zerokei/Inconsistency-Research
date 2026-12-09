const {createHash} = require('node:crypto');
const sha = (data) => createHash('sha256').update(data).digest('hex');
const nodes = (n) =>
  Object.values(n)
    .flat()
    .filter((c) => c && typeof c === 'object' && c.nodeType);
function* walk(n) {
  if (!n?.nodeType) return;
  yield n;
  for (const c of nodes(n)) yield* walk(c);
}
function span(n) {
  const [start, length] = n.src.split(':').map(Number);
  return [start, start + length];
}
function inside(n, pos) {
  const [a, b] = span(n);
  return a <= pos && pos < b;
}
function callable(call) {
  const expr = call.expression;
  return expr.nodeType === 'FunctionCallOptions' ? expr.expression : expr;
}

class Source {
  constructor(text, ast, digest, version) {
    this.text = text;
    this.raw = Buffer.from(text);
    this.sha = digest;
    this.version = version;
    this.byId = new Map([...walk(ast)].map((n) => [n.id, n]));
    this.contracts = ast.nodes.filter((n) => n.nodeType === 'ContractDefinition');
    this.spots = new Map();
    this.characters = Array.from(text);
    this.byteOffsets = new Map();
  }
  byteOffset(index) {
    if (!this.byteOffsets.has(index))
      this.byteOffsets.set(index, Buffer.byteLength(this.characters.slice(0, index).join('')));
    return this.byteOffsets.get(index);
  }
  literal(n) {
    const [a, b] = span(n);
    return this.raw.subarray(a, b).toString('utf8');
  }
  ref(n) {
    const [a, b] = span(n);
    return {
      sha: this.sha,
      byte: a,
      length: b - a,
      line: this.raw.subarray(0, a).toString('utf8').split('\n').length,
    };
  }
  locate(frame, terminal) {
    const cacheKey = [frame.start_offset, frame.declaration, frame.function, terminal].join('|');
    if (this.spots.has(cacheKey)) return { ...this.spots.get(cacheKey), frame };
    const pos = this.byteOffset(frame.start_offset),
      name = frame.function.split('(')[0];
    const owner = this.contracts.find((n) => n.name === frame.declaration && inside(n, pos));
    const func = owner?.nodes.find(
      (n) => n.nodeType === 'FunctionDefinition' && n.name === name && inside(n, pos)
    );
    if (!func?.body) throw Error('source_function_unresolved');
    const matches = [];
    for (const n of walk(func.body)) {
      if (n.nodeType !== 'FunctionCall' || !inside(n, pos)) continue;
      const head = callable(n);
      const member = head.memberName || head.name;
      if (!member || (terminal && member !== 'call')) continue;
      const [a, b] = span(head);
      const marker =
        head.nodeType === 'Identifier'
          ? a
          : head.memberLocation
            ? Number(head.memberLocation.split(':')[0])
            : b - Buffer.byteLength(member);
      if (
        marker === pos &&
        this.raw.subarray(marker, marker + Buffer.byteLength(member)).toString() === member
      )
        matches.push(n);
    }
    if (matches.length !== 1) throw Error('source_callsite_unresolved');
    const spot = { ctx: this, owner, func, site: matches[0], pos };
    this.spots.set(cacheKey, spot);
    return { ...spot, frame };
  }
}
function compiler(v) { const solc=require('solc'); if (!solc.version().startsWith(v+'+')) throw Error('Missing solver compiler '+v); return solc; }
module.exports={sha,nodes,walk,span,inside,callable,Source,compiler};
