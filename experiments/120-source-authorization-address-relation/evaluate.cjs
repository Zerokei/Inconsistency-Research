'use strict';

const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {gunzipSync} = require('node:zlib');

const baseline116 = join(__dirname, '../116-cross-contract-source-authorization');
const baseline117 = join(__dirname, '../117-source-authorization-triage');
const registryVersion = 235;

function sha256(bytes) {
  return createHash('sha256').update(bytes).digest('hex');
}

function readFrozen(directory, manifest, file) {
  const bytes = readFileSync(join(directory, file));
  assert.equal(sha256(bytes), manifest.artifacts_sha256[file], `Frozen file changed: ${file}`);
  const result = JSON.parse(file.endsWith('.gz') ? gunzipSync(bytes) : bytes);
  assert.equal(result.registry_version, registryVersion, `Different registry version: ${file}`);
  return {result, sha256: manifest.artifacts_sha256[file]};
}

function indexRows(rows, field) {
  assert(Array.isArray(rows), `Expected array for rows keyed by ${field}`);
  const indexed = new Map();
  for (const row of rows) {
    const key = row[field];
    assert(key !== undefined && key !== null, `Missing ${field}`);
    assert(!indexed.has(key), `Duplicate ${field}: ${key}`);
    indexed.set(key, row);
  }
  return indexed;
}

function loadTargets() {
  const manifest116 = JSON.parse(readFileSync(join(baseline116, 'manifest.json')));
  const manifest117 = JSON.parse(readFileSync(join(baseline117, 'manifest.json')));
  assert.equal(manifest116.registry_version, registryVersion);
  assert.equal(manifest117.registry_version, registryVersion);
  assert.equal(manifest116.registry_sha256, manifest117.registry_sha256);
  assert.equal(manifest116.inventory_sha256, manifest117.inventory_sha256);

  const evaluation = readFrozen(baseline116, manifest116, 'evaluation-map.json');
  const structural = readFrozen(baseline116, manifest116, 'structural-results.json');
  const build = readFrozen(baseline116, manifest116, 'build-summary.json.gz');
  const routing = readFrozen(baseline117, manifest117, 'routing.json.gz');
  assert.equal(structural.result.evaluation_sha256, evaluation.sha256);
  const findings = indexRows(evaluation.result.findings, 'mechanism_id');
  const structures = indexRows(structural.result.findings, 'mechanism_id');
  const builds = indexRows(build.result.projects, 'project_id');
  const routes = indexRows(routing.result.projects, 'project_id');
  assert.equal(findings.size, 11);
  assert.equal(structures.size, findings.size);

  const targets = [...findings.values()].map(finding => {
    const {mechanism_id, project_id, case_id, finding_id, receiver, signature} = finding;
    const label = `mechanism ${mechanism_id}`;
    const structure = structures.get(mechanism_id);
    assert(structure, `Missing structural record for ${label}`);
    assert.deepEqual(
      [structure.project_id, structure.case_id, structure.finding_id, structure.receiver, structure.signature],
      [project_id, case_id, finding_id, receiver, signature],
      `Changed identity for ${label}`
    );
    assert.equal(structure.matched_tasks.length, 1, `Ambiguous frozen task for ${label}`);
    assert.equal(structure.matched_tasks[0].evidence_delivered, true, `Missing frozen evidence for ${label}`);

    const task_id = structure.matched_tasks[0].task_id;
    const task = builds.get(project_id)?.tasks.find(row => row.id === task_id);
    const route = routes.get(project_id)?.tasks.find(row => row.id === task_id);
    assert(task && route, `Missing frozen task for ${label}`);
    assert.equal(route.sha256, task.packet_sha256, `Frozen packet changed for ${label}`);
    assert.deepEqual([task.receiver, task.signature], [receiver, signature], `Changed entry for ${label}`);

    const production = finding.production_edge;
    const edges = task.edges.filter(({caller, signature, site}) =>
      caller === production.caller && signature === production.signature &&
      site.path === production.site.path && site.startLine <= production.site.line &&
      production.site.line <= site.endLine
    );
    assert.equal(edges.length, 1, `Expected a unique frozen production edge for ${label}`);
    const {caller, site} = edges[0];
    const key = JSON.stringify([site.path, site.startLine]);
    assert.equal(task.edges.filter(edge =>
      JSON.stringify([edge.site.path, edge.site.startLine]) === key
    ).length, 1, `Ambiguous frozen production key for ${label}`);
    return {
      mechanism_id, project_id, case_id, finding_id, task_id, caller, receiver,
      required_edge_key: key,
      baseline_retained: true
    };
  });
  return {
    targets,
    baseline_sha256: {
      '116/evaluation-map.json': evaluation.sha256,
      '116/structural-results.json': structural.sha256,
      '116/build-summary.json.gz': build.sha256,
      '117/routing.json.gz': routing.sha256
    }
  };
}

function scoreTarget(target, item) {
  const key = target.required_edge_key;
  const retained = item?.retained ?? false;
  const requiredKeyCount = item?.edge_keys.filter(candidateKey => candidateKey === key).length ?? 0;
  const matchedEdges = item?.matched_edges ?? [];
  const originalMatches = matchedEdges.filter(edge => edge.key === key);
  const original = requiredKeyCount === 1 && originalMatches.length === 1 ? originalMatches[0] : null;
  const forward = original?.forward ?? null;
  const reverse = original?.reverse ?? null;
  const strongForward = original?.strong_forward === true;
  const strongReverse = original?.strong_reverse === true;
  const hasStrongEdge = edge => edge.strong_forward === true || edge.strong_reverse === true;
  const otherEdgeKeys = matchedEdges
    .filter(edge => edge.key !== key && (edge.forward !== null || edge.reverse !== null))
    .map(edge => edge.key);
  return {
    ...target,
    task_present: Boolean(item),
    retained,
    task_has_forward_evidence: matchedEdges.some(edge => edge.forward !== null),
    task_has_reverse_evidence: matchedEdges.some(edge => edge.reverse !== null),
    strong_annotations_present: typeof item?.strong === 'boolean' ||
      matchedEdges.some(edge => edge.strong_forward !== undefined || edge.strong_reverse !== undefined),
    strong_retained: item?.strong ?? matchedEdges.some(hasStrongEdge),
    required_edge_present: requiredKeyCount > 0,
    required_edge_ambiguous: requiredKeyCount > 1 || originalMatches.length > 1,
    required_edge_with_address_evidence: forward !== null || reverse !== null,
    required_edge_with_strong_address_evidence: strongForward || strongReverse,
    forward,
    reverse,
    strong_forward: strongForward,
    strong_reverse: strongReverse,
    other_matched_edge_keys: [...new Set(otherEdgeKeys)]
  };
}

function indexItems(project) {
  const items = indexRows(project.items, 'id');
  for (const item of items.values()) {
    assert.equal(typeof item.retained, 'boolean', `Invalid retained value for ${item.id}`);
    if (item.strong !== undefined) assert.equal(typeof item.strong, 'boolean', `Invalid strong value for ${item.id}`);
    assert(Array.isArray(item.edge_keys), `Missing edge keys for ${item.id}`);
    assert(item.edge_keys.every(key => typeof key === 'string'), `Invalid edge key for ${item.id}`);
    const edgeKeys = new Set(item.edge_keys);
    assert(Array.isArray(item.matched_edges), `Missing matched edges for ${item.id}`);
    for (const edge of item.matched_edges) {
      assert(edgeKeys.has(edge.key), `Matched edge is absent from ${item.id}: ${edge.key}`);
      for (const direction of ['forward', 'reverse']) {
        const value = edge[direction];
        const strong = edge[`strong_${direction}`];
        assert(value === null || (typeof value === 'string' && value.length > 0),
          `Invalid ${direction} evidence for ${item.id}`);
        assert(strong === undefined || strong === false || (strong === true && value !== null),
          `Invalid strong ${direction} evidence for ${item.id}`);
      }
    }
  }
  return items;
}

function summarizePairs(rows) {
  const pairs = new Map();
  for (const row of rows) {
    const key = JSON.stringify([row.project_id, row.caller, row.receiver]);
    if (!pairs.has(key)) pairs.set(key, []);
    pairs.get(key).push(row);
  }
  assert.equal(pairs.size, 8);
  return [...pairs.values()].map(pair => {
    const [{project_id, caller, receiver}] = pair;
    return {
      project_id, caller, receiver,
      mechanisms: pair.map(row => row.mechanism_id),
      mechanisms_retained: pair.filter(row => row.retained).map(row => row.mechanism_id),
      mechanisms_with_required_edge_evidence: pair
        .filter(row => row.required_edge_with_address_evidence).map(row => row.mechanism_id)
    };
  });
}

function evaluate(run) {
  if (run.registry_version !== undefined) assert.equal(run.registry_version, registryVersion);
  const projects = indexRows(run.projects, 'project_id');
  const itemsByProject = new Map([...projects].map(([id, project]) => [id, indexItems(project)]));
  const {targets, baseline_sha256} = loadTargets();
  const findings = targets.map(target =>
    scoreTarget(target, itemsByProject.get(target.project_id)?.get(target.task_id))
  );
  const pairs = summarizePairs(findings);
  const differences = findings.filter(row => row.retained !== row.required_edge_with_address_evidence);
  const strongDifferences = findings.filter(row => row.strong_retained !== row.required_edge_with_strong_address_evidence);
  const missing = field => findings.filter(row => !row[field]).map(row => row.mechanism_id);

  return {
    experiment: 120,
    registry_version: registryVersion,
    baseline_sha256,
    totals: {
      development_mechanisms: findings.length,
      baseline_retained_tasks: findings.filter(row => row.baseline_retained).length,
      tasks_present: findings.filter(row => row.task_present).length,
      retained_tasks: findings.filter(row => row.retained).length,
      tasks_with_forward_evidence: findings.filter(row => row.task_has_forward_evidence).length,
      tasks_with_reverse_evidence: findings.filter(row => row.task_has_reverse_evidence).length,
      strong_annotated_tasks: findings.filter(row => row.strong_annotations_present).length,
      strong_retained_tasks: findings.filter(row => row.strong_retained).length,
      required_edges_present: findings.filter(row => row.required_edge_present).length,
      required_edges_ambiguous: findings.filter(row => row.required_edge_ambiguous).length,
      required_edges_with_address_evidence: findings.filter(row => row.required_edge_with_address_evidence).length,
      required_edges_with_forward_evidence: findings.filter(row => row.forward !== null).length,
      required_edges_with_reverse_evidence: findings.filter(row => row.reverse !== null).length,
      required_edges_with_strong_address_evidence: findings.filter(row => row.required_edge_with_strong_address_evidence).length,
      retention_evidence_differences: differences.length,
      strong_retention_evidence_differences: strongDifferences.length,
      development_pairs: pairs.length,
      pairs_with_any_required_edge_evidence: pairs
        .filter(pair => pair.mechanisms_with_required_edge_evidence.length > 0).length,
      pairs_with_all_required_edges_evidenced: pairs
        .filter(pair => pair.mechanisms_with_required_edge_evidence.length === pair.mechanisms.length).length
    },
    missing_mechanisms: {
      primary_task: missing('retained'),
      primary_required_edge: missing('required_edge_with_address_evidence'),
      strong_task: missing('strong_retained'),
      strong_required_edge: missing('required_edge_with_strong_address_evidence')
    },
    differences: differences.map(row => ({
      mechanism_id: row.mechanism_id,
      task_id: row.task_id,
      retained: row.retained,
      required_edge_present: row.required_edge_present,
      required_edge_ambiguous: row.required_edge_ambiguous,
      required_edge_with_address_evidence: row.required_edge_with_address_evidence,
      other_matched_edge_keys: row.other_matched_edge_keys
    })),
    strong_difference_mechanisms: strongDifferences.map(row => row.mechanism_id),
    findings,
    pairs
  };
}

if (require.main === module) {
  if (process.argv.length !== 3) throw Error('Usage: node evaluate.cjs RESULTS.json');
  const bytes = readFileSync(process.argv[2]);
  const result = evaluate(JSON.parse(bytes));
  process.stdout.write(JSON.stringify({...result, results_sha256: sha256(bytes)}, null, 2) + '\n');
}

module.exports = {evaluate};
