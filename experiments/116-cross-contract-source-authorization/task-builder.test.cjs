'use strict';

const assert = require('node:assert/strict');
const { test } = require('node:test');
const { buildTasks, sourceAliases } = require('./task-builder.cjs');

const receiverBody = [
  'function record(uint256 amount) external onlyRegistry {',
  '    _record(amount);',
  '}',
].join('\n');
const guard = 'modifier onlyRegistry() { require(msg.sender == registry); _; }';
const helper = 'function _record(uint256 amount) internal { total += amount; }';
const receiverPath = 'datasets/test_cases/case-label-h01/buggy/Receiver.sol';
const callerPath = 'datasets/test_cases/case-label-h01/buggy/Registry.sol';
const call = 'address(receiver).call(abi.encodeWithSelector(Receiver.record.selector, amount))';
const after = 'emit Receipt(amount);';
const callerLines = [
  'function _notify(uint256 amount) private {',
  '    checkBalance(amount);',
  `    (bool accepted, ) = ${call};`,
  '    require(accepted);',
  `    ${after}`,
  '}',
];
const parent = 'function deposit(uint256 amount) external { _notify(amount); }';
const texts = [
  { path: receiverPath, text: `// 登记 🙂\r\n${receiverBody}\n${guard}\n${helper}` },
  { path: callerPath, text: `// receipt\n${parent}\n${callerLines.join('\n')}` },
];

function place(sources, path, fragment) {
  const { text } = sources.find((source) => source.path === path);
  const start = text.indexOf(fragment);
  assert(start >= 0, fragment);
  return { path, start, end: start + fragment.length };
}

function fixture(sources = texts) {
  const span = (path, fragment) => place(sources, path, fragment);
  return {
    candidates: [{
      receiver: 'Receiver', signature: 'record(uint256)',
      entry: span(receiverPath, receiverBody),
      evaluation: { case_id: 'case-label-h01' },
      edges: [{
        caller: 'Registry', signature: '_notify(uint256)', kind: 'call', selector: '0x12345678',
        callerEntry: span(callerPath, sources[1].text.split('\n').slice(2).join('\n')),
        site: span(callerPath, call),
        ancestors: [{
          receiver: 'Registry', signature: 'deposit(uint256)',
          entry: span(callerPath, parent), site: span(callerPath, '_notify(amount)'),
        }],
        report: 'case-label-h01',
      }],
      dependencies: [
        { receiver: 'Receiver', signature: 'onlyRegistry()', kind: 'modifier', entry: span(receiverPath, guard) },
        { receiver: 'Receiver', signature: '_record(uint256)', kind: 'internal', entry: span(receiverPath, helper) },
      ],
    }],
    unresolved: [{ reason: 'out-of-scope' }],
  };
}

test('assembles exact, neutral and attributable source for both sides of an edge', () => {
  const detection = fixture();
  const [task] = buildTasks(texts, detection);
  const aliases = sourceAliases(texts);
  const evidence = new Map(task.evidence.map((part) => [part.id, part]));
  const fragments = (ref) => ref.evidenceIds.map((id) => evidence.get(id).source).join('\n');

  assert.equal(task.entry.startLine, 2);
  assert.equal(task.entry.endLine, 4);
  assert.equal(task.entry.coverage, 'complete');
  assert.equal(fragments(task.entry), receiverBody);
  assert.equal(task.edges[0].site.coverage, 'complete');
  assert(fragments(task.edges[0].site).includes(call));
  assert(fragments(task.edges[0].callerEntry).includes(after));
  assert(fragments(task.edges[0].ancestors[0].entry).includes(parent));
  assert.equal(fragments(task.dependencies[0].entry), guard);
  assert.equal(fragments(task.dependencies[1].entry), helper);
  assert.equal(task.edges[0].selector, '0x12345678');
  assert.equal(evidence.size, task.evidence.length);
  for (const part of evidence.values()) {
    const original = texts.find((source) => source.path === aliases[part.path]);
    assert.equal(part.source, original.text.slice(part.start, part.end));
  }
  assert.equal(task.coverage.incomplete, false);
  assert.doesNotMatch(JSON.stringify(task), /datasets|case-label-h01|out-of-scope|Receiver\.sol|Registry\.sol/);
  assert.deepEqual(buildTasks([...texts].reverse(), detection), [task]);
  assert.notEqual(buildTasks(texts, detection, { scopeId: 'other' })[0].id, task.id);
});

test('retains the selector and following statements in a long direct frame and marks partial coverage', () => {
  const filler = '    emit Observation("记录🙂");\n'.repeat(90);
  const longCaller = `${callerLines[0]}\n${filler}${callerLines.slice(1, -1).join('\n')}\n${filler}}`;
  const sources = [texts[0], { ...texts[1], text: `// receipt\n${parent}\n${longCaller}` }];
  const [task] = buildTasks(sources, fixture(sources), { maxExcerptChars: 300, contextLines: 3 });

  const edge = task.edges[0];
  assert.equal(edge.site.coverage, 'complete');
  assert.equal(edge.callerEntry.coverage, 'partial');
  const retained = task.evidence.filter(({ id }) => edge.site.evidenceIds.includes(id));
  assert(retained.some(({ source }) => source.includes(call) && source.includes(after)));
  assert(task.evidence.every(({ source }) => source.length <= 300 && Buffer.from(source).toString() === source));
  assert(task.coverage.truncated);
});

test('distinguishes omitted excerpts and clipped frames from unavailable source ranges', () => {
  const detection = fixture();
  detection.candidates[0].edges[0].callerEntry = { path: 'unregistered.sol', start: 0, end: 1 };
  const limits = { maxEvidenceChars: 20, maxEvidenceItems: 1, maxAncestorsPerEdge: 0, maxDependencies: 0 };
  const [task] = buildTasks(texts, detection, limits);

  assert.equal(task.entry.coverage, 'partial');
  assert.equal(task.edges[0].site.coverage, 'omitted');
  assert.equal(task.edges[0].callerEntry, null);
  assert.deepEqual(task.coverage.ancestors, { total: 1, included: 0 });
  assert.deepEqual(task.coverage.dependencies, { total: 2, included: 0 });
  assert.deepEqual(task.coverage.locations, { complete: 0, partial: 1, omitted: 1, unavailable: 1 });
  assert(task.coverage.truncated);
  assert(task.coverage.evidenceChars <= limits.maxEvidenceChars);
  assert(task.coverage.evidenceItems <= limits.maxEvidenceItems);
});

test('keeps per-edge bindings, constructor allocations and downstream invocation sites attributable', () => {
  const suffix = '\ncontract CustomReceiver is Receiver { function quote() external {} }';
  const configuration = '\nconstructor() { receiver = new CustomReceiver(); }';
  const sources = [
    { ...texts[0], text: texts[0].text + suffix },
    { ...texts[1], text: texts[1].text + configuration },
  ];
  const detection = fixture();
  const candidate = detection.candidates[0];
  const edge = candidate.edges[0];
  const downstream = candidate.dependencies[1];
  candidate.receiver = 'CustomReceiver';
  candidate.declaration = 'Receiver';
  candidate.receiverDeclaration = place(sources, receiverPath, suffix.slice(1));
  edge.mechanism = 'call';
  edge.resolution = 'construction_origin';
  edge.receiverExpression = 'address(receiver)';
  edge.allocation = place(sources, callerPath, 'new CustomReceiver()');
  edge.dependencies = [{
    receiver: 'Registry', signature: 'constructor()', kind: 'configuration_assignment',
    entry: place(sources, callerPath, configuration.slice(1)), site: edge.allocation,
  }];
  downstream.from = { receiver: 'Receiver', signature: candidate.signature, entry: candidate.entry,
    site: place(sources, receiverPath, '_record(amount)') };

  const [task] = buildTasks(sources, detection);
  const retained = new Map(task.evidence.map(({ id, source }) => [id, source]));
  const textAt = (ref) => retained.get(ref.evidenceIds[0]);
  const record = task.edges[0];
  const binding = task.dependencies.find(({ id }) => id === record.dependencyIds[0]);
  const internal = task.dependencies.find(({ kind }) => kind === 'internal');
  assert.equal(task.declaration, 'Receiver');
  assert.equal(textAt(task.receiverDeclaration), 'contract CustomReceiver is Receiver {');
  assert.equal(record.mechanism, 'call');
  assert.equal(record.resolution, 'construction_origin');
  assert.equal(record.receiverExpression, 'address(receiver)');
  assert(textAt(record.allocation).includes('new CustomReceiver()'));
  assert.equal(record.dependencyCount, 1);
  assert.equal(binding.kind, 'configuration_assignment');
  assert(textAt(binding.entry).includes(configuration.slice(1)));
  assert(textAt(internal.from.site).includes('_record(amount)'));
});

test('prioritizes distinct production sites when resolution alternatives exceed the edge cap', () => {
  const detection = fixture();
  const { edges } = detection.candidates[0];
  const alternateSite = place(texts, callerPath, '_notify(amount)');
  edges.push({ ...edges[0], resolution: 'alternative' }, { ...edges[0], site: alternateSite });
  const [task] = buildTasks(texts, detection, { maxEdges: 2 });

  assert.deepEqual(task.edges.map(({ site }) => site.start), [edges[0].site.start, alternateSite.start]);
  assert.deepEqual(task.coverage.edges, { total: 3, included: 2 });
  assert(task.coverage.truncated);
});

test('keeps modifier and binding dependencies ahead of deeper calls under a dependency cap', () => {
  const detection = fixture();
  const candidate = detection.candidates[0];
  const [modifier, helper] = candidate.dependencies;
  candidate.dependencies = [helper, modifier];
  candidate.edges[0].dependencies = [{ ...helper, kind: 'selector_declaration' }];
  const [task] = buildTasks(texts, detection, { maxDependencies: 2 });

  assert.deepEqual(task.dependencies.map(({ kind }) => kind), ['modifier', 'selector_declaration']);
  assert.deepEqual(task.edges[0].dependencyIds, [task.dependencies[1].id]);
  assert.deepEqual(task.coverage.dependencies, { total: 3, included: 2 });
});
