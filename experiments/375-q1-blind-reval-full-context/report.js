// Keep the shared cards and interactive editor. Only the archived source view and cohort summary differ.
const originalPaths = new Map();
const sharedRenderScript = renderScript;
renderScript = function (source, json = false) {
  const raw = originalPaths.get(state.selected);
  sharedRenderScript(json && raw ? pretty(raw) : source, json);
};
renderOverview = function (suite) {
  const bar = $('overview');
  bar.replaceChildren(el('strong', suite.cases.length + ' 项'));
  const byId = new Map(suite.cases.map(row => [row.case_id, row]));
  for (const group of suite.case_groups) {
    for (const [id, original] of Object.entries(group.original_cases || {})) originalPaths.set(id, original);
    const rows = group.case_ids.map(id => byId.get(id));
    const matched = rows.filter(row => baselineMatch(row) === true).length;
    const partial = rows.filter(row => row.extraction_status === 'incomplete').length;
    const text = group.label + ' · ' + rows.length + ' 项' + (partial ? '（部分模型）' : '');
    const metric = el('span', text);
    metric.append(el('strong', matched + '/' + rows.length + ' 与预期一致'));
    bar.append(metric);
  }
  const differences = suite.cases.filter(row => baselineMatch(row) === false).length;
  bar.append(btn('偏差数 ' + differences, () => { $('search').value = ''; setFilter('miss'); }, 'bad'));
  bar.hidden = false;
};
