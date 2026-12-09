(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.ATLAS_DATABASE = api;
})(typeof window === 'undefined' ? globalThis : window, function () {
  'use strict';
  const keys = ['status', 'pattern', 'source', 'severity', 'project', 'report', 'batch'];
  const columnKeys = ['project', 'status', 'pattern', 'report', 'source', 'severity'];
  const sorts = ['original', 'project-asc', 'project-desc', 'title-asc', 'severity-desc', 'pattern-asc', 'status-asc'];
  const collator = new Intl.Collator('zh-CN', {numeric: true, sensitivity: 'base'});
  const severity = row => row.sourceType === 'incident' ? 'highest' : ['H', 'M', 'Informational'].includes(row.severity) ? row.severity : 'none';
  const patternIds = row => row.patternIds || (row.patternId ? [row.patternId] : []);
  const hasPattern = (row, id) => patternIds(row).includes(id);
  function patternSummary(record, id) {
    const decision = record.classification || record;
    return decision.patternSummaries?.[id] || decision.summary || record.shortDescription || '';
  }
  const groupByPattern = (rows, patterns) => patterns.map(pattern => ({pattern, rows: rows.filter(row => hasPattern(row, pattern.id))})).filter(group => group.rows.length);
  function progress(rows) {
    return {classified: rows.filter(row => ['classified', 'difficult', 'excluded'].includes(row.classificationStatus)).length,
      unclassified: rows.filter(row => row.classificationStatus === 'unclassified').length};
  }
  function readState(params, defaultStatus = 'unclassified') {
    const state = {q: params.get('q') || '', sort: sorts.includes(params.get('sort')) ? params.get('sort') : 'original'};
    for (const key of keys) state[key] = [...new Set(params.getAll(key).filter(value => value && value !== 'all'))];
    if (!params.has('status')) state.status = defaultStatus ? [defaultStatus] : [];
    if (!params.has('status') && params.has('review')) state.status = params.get('review') === 'pending' ? ['unclassified'] : params.get('review') === 'reviewed' ? ['classified', 'difficult', 'excluded'] : [];
    state.columns = params.has('columns') ? params.get('columns').split(',').filter(value => columnKeys.includes(value)) : [...columnKeys];
    return state;
  }
  function paramsFor(state) {
    const params = new URLSearchParams();
    if (state.q.trim()) params.set('q', state.q.trim());
    for (const key of keys) for (const value of state[key] || []) params.append(key, value);
    if (!state.status?.length) params.set('status', 'all');
    if (state.sort !== 'original') params.set('sort', state.sort);
    if (state.columns.join(',') !== columnKeys.join(',')) params.set('columns', state.columns.join(','));
    return params;
  }
  function filterRows(rows, state, patterns = []) {
    const patternNames = new Map(patterns.map(p => [p.id, p.name]));
    const words = state.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const selected = (key, value) => !state[key]?.length || state[key].includes(value);
    return rows.filter(row => {
      if (!selected('status', row.classificationStatus)) return false;
      if (state.pattern?.length && !state.pattern.some(id => hasPattern(row, id))) return false;
      if (!selected('source', row.dataset === 'Secure3' ? 'secure3' : row.sourceType) || !selected('severity', severity(row)) || !selected('project', row.project) || !selected('report', row.reportStatus) || !selected('batch', row.batchId)) return false;
      const compactRef = row.ref.replace(/^([HM])-?0*(\d+)$/, (_, tier, n) => tier + Number(n));
      const text = [row.title, row.project, row.ref, compactRef, row.ref.replace('-', ''), row.function, row.audit, row.verifiedAddress, row.summary, row.reportReason, ...patternIds(row).map(id => patternNames.get(id)), ...row.candidateKeys].join(' ').toLowerCase();
      return words.every(word => text.includes(word));
    });
  }
  function sortRows(rows, sort, patterns = []) {
    const numbers = new Map(patterns.map(p => [p.id, p.number]));
    const statusOrder = {unclassified: 0, difficult: 1, classified: 2, excluded: 3};
    const severityOrder = {highest: 0, H: 1, M: 2, Informational: 3, none: 4};
    const patternNumber = row => Math.min(999, ...patternIds(row).map(id => numbers.get(id) || 999));
    return [...rows].sort((a, b) => {
      let result = 0;
      if (sort === 'project-asc' || sort === 'project-desc') result = collator.compare(a.project, b.project) * (sort === 'project-desc' ? -1 : 1);
      if (sort === 'title-asc') result = collator.compare(a.title, b.title);
      if (sort === 'severity-desc') result = severityOrder[severity(a)] - severityOrder[severity(b)];
      if (sort === 'pattern-asc') result = patternNumber(a) - patternNumber(b);
      if (sort === 'status-asc') result = statusOrder[a.classificationStatus] - statusOrder[b.classificationStatus];
      return result || a.order - b.order;
    });
  }
  return {keys, columnKeys, sorts, severity, patternIds, hasPattern, patternSummary, groupByPattern, progress, readState, paramsFor, filterRows, sortRows};
});
