(function () {
  'use strict';
  function mount(mode, ctx) {
    const {base, main, rows, cases, patterns, defaultStatus = '', prefixHtml = '', esc, inline, icon, sourceTags} = ctx;
    const db = window.ATLAS_DATABASE;
    const isPatterns = mode === 'patterns';
    const patternById = new Map(patterns.map(p => [p.id, p]));
    const caseById = new Map(cases.map(c => [c.id, c]));
    const totals = db.progress(rows);
    const state = db.readState(new URLSearchParams(location.search), isPatterns ? 'classified' : defaultStatus);
    const completedStatuses = ['classified', 'difficult', 'excluded'];
    if (isPatterns) state.status = [...completedStatuses];
    const statusLabels = {unclassified: '未分类', classified: '已归入 Pattern', difficult: '疑难', excluded: '已剔除'};
    const columns = {project: '项目', status: '分类状态', pattern: 'Pattern', report: '报告状态', source: '来源', severity: '风险等级'};
    const projects = [...new Set(rows.filter(row => !isPatterns || completedStatuses.includes(row.classificationStatus)).map(row => row.project))].sort(new Intl.Collator('zh-CN', {numeric: true}).compare);
    const properties = [
      {key: 'status', label: '分类状态', values: Object.entries(statusLabels)},
      {key: 'pattern', label: 'Pattern', values: patterns.map(p => [p.id, p.name])},
      {key: 'source', label: '来源', values: [['audit', 'Code4rena'], ['secure3', 'Secure3'], ['incident', '攻击事件'], ['cve', 'CVE 案例']]},
      {key: 'severity', label: '风险等级', values: [['H', 'High'], ['M', 'Medium'], ['Informational', 'Informational'], ['highest', '最高（攻击事件）'], ['none', '不适用']]},
      {key: 'project', label: '项目', values: projects.map(p => [p, p])},
      {key: 'report', label: '报告状态', values: [['complete', '完整'], ['review', '待复核']]},
    ].filter(p => !isPatterns || !['status', 'report'].includes(p.key));
    const labels = new Map(properties.flatMap(p => p.values.map(([value, label]) => [p.key + ':' + value, label])));
    const sortOptions = [['original', '默认顺序'], ['project-asc', '项目 A → Z'], ['project-desc', '项目 Z → A'], ['title-asc', '漏洞名称'], ['severity-desc', '风险等级 ↓'], ['pattern-asc', 'Pattern 顺序'], ['status-asc', '分类状态']];
    const total = totals.classified + totals.unclassified;
    const percent = (total ? totals.classified / total * 100 : 0).toFixed(1);
    const completedQuery = completedStatuses.map(status => 'status=' + status).join('&amp;');
    const progress = `<div class="classification-progress" title="已分类包含已归入 Pattern、疑难和已剔除"><div class="progress-summary"><a href="${base}entries.html?${completedQuery}"><span>已分类</span><strong>${totals.classified}</strong></a><a href="${base}entries.html?status=unclassified"><span>未分类</span><strong>${totals.unclassified}</strong></a><span class="progress-percent">${percent}%</span></div><progress value="${totals.classified}" max="${total || 1}" aria-label="分类进度：已分类 ${totals.classified} / ${total}，含已归入 Pattern、疑难和已剔除">${percent}%</progress></div>`;
    const filters = properties.map(p => `<fieldset><legend>${esc(p.label)}</legend><div class="filter-options">${p.values.map(([value, label]) => `<label><input type="checkbox" data-filter="${p.key}" value="${esc(value)}"${state[p.key].includes(value) ? ' checked' : ''}><span>${esc(label)}</span></label>`).join('')}</div></fieldset>`).join('');
    main.innerHTML = `${isPatterns ? prefixHtml : ''}<header class="workbench-heading"><div><h1>${isPatterns ? 'Pattern 列表' : '漏洞条目'}</h1></div>${progress}</header>
      <div class="db-toolbar"><label class="db-search">${icon('search')}<span class="sr-only">搜索漏洞</span><input type="search" id="db-search" aria-label="搜索漏洞" placeholder="搜索漏洞、项目、函数或地址" autocomplete="off" value="${esc(state.q)}"></label>
      <details class="db-popover" id="db-filters"><summary>${icon('layers')} 筛选 <span id="filter-count"></span></summary><div class="filter-panel"><button type="button" class="filter-close" id="db-filters-close">完成筛选</button>${filters}<p class="filter-help">同一属性可多选，Pattern 匹配任一所选标签；不同属性组合筛选。同一漏洞可有多个标签，进度按独立漏洞计数，含疑难和已剔除。</p></div></details>
      <label class="db-sort"><span>排序</span><select id="db-sort" aria-label="排序方式">${sortOptions.map(([value, label]) => `<option value="${value}"${state.sort === value ? ' selected' : ''}>${label}</option>`).join('')}</select></label>
      ${isPatterns ? '' : `<details class="db-popover" id="db-properties"><summary>${icon('grid')} 属性</summary><div class="property-panel">${Object.entries(columns).map(([key, label]) => `<label><input type="checkbox" data-column="${key}"${state.columns.includes(key) ? ' checked' : ''}><span>${label}</span></label>`).join('')}</div></details>`}
      <button class="db-clear" type="button" id="db-clear">清除筛选</button></div>
      <div id="db-chips" class="db-chips" aria-label="当前筛选条件"></div><p id="db-count" class="db-count" role="status" aria-live="polite"></p><div id="db-results"></div>`;

    function queryString() {
      const params = db.paramsFor(state);
      return params.size ? '?' + params.toString() : '';
    }
    function rowURL(row, anchor) {
      const returnTo = (isPatterns ? 'index.html' : 'entries.html') + queryString() + (anchor ? '#' + anchor : '');
      return base + row.url + '?return=' + encodeURIComponent(returnTo);
    }
    function cell(row, key) {
      if (key === 'project') return `<span class="db-project">${esc(row.project)}</span>`;
      if (key === 'status') return `<span class="db-tag status-${row.classificationStatus}">${statusLabels[row.classificationStatus]}</span>`;
      if (key === 'pattern') return db.patternIds(row).length ? `<div class="db-patterns">${db.patternIds(row).map(id => `<a class="db-pattern-link" href="${base}patterns/${id}.html">${esc(patternById.get(id).name)}</a>`).join('')}</div>` : '<span class="db-empty">—</span>';
      if (key === 'report') return `<span class="db-tag report-${row.reportStatus}">${row.reportStatus === 'complete' ? '完整' : '待复核'}</span>${row.reportReason ? `<details class="db-reason"><summary>查看原因</summary><p>${esc(row.reportReason)}</p></details>` : ''}`;
      if (key === 'source') return `<span class="db-tag source-${row.sourceType}">${esc(row.sourceType === 'audit' ? row.dataset || 'Code4rena' : {incident: '攻击事件', cve: 'CVE 案例'}[row.sourceType])}</span>`;
      const level = db.severity(row);
      return level === 'none' ? '<span class="db-empty">—</span>' : `<span class="db-tag risk-${level}">${{H: 'High', M: 'Medium', Informational: 'Informational', highest: '最高'}[level]}</span>`;
    }
    function renderTable(list) {
      const shown = db.columnKeys.filter(key => state.columns.includes(key));
      const headerSorts = {project: 'project-asc', status: 'status-asc', pattern: 'pattern-asc', severity: 'severity-desc'};
      const widths = {project: 140, status: 100, pattern: 220, report: 140, source: 110, severity: 90};
      return `<div class="database-scroll" role="region" aria-label="漏洞条目表格" tabindex="0"><table class="database-table" style="min-width:${350 + shown.reduce((sum, key) => sum + widths[key], 0)}px"><caption class="sr-only">漏洞条目；点击漏洞名称查看报告，当前显示 ${list.length} 条。</caption><thead><tr><th scope="col" class="db-name-column" aria-sort="${state.sort === 'title-asc' ? 'ascending' : 'none'}"><button type="button" data-sort="title-asc">漏洞 ${icon('arrow')}</button></th>${shown.map(key => `<th scope="col" class="db-col-${key}"${headerSorts[key] ? ` aria-sort="${state.sort === headerSorts[key] || key === 'project' && state.sort === 'project-desc' ? state.sort.endsWith('desc') ? 'descending' : 'ascending' : 'none'}"` : ''}>${headerSorts[key] ? `<button type="button" data-sort="${headerSorts[key]}">${columns[key]} ${icon('arrow')}</button>` : columns[key]}</th>`).join('')}</tr></thead><tbody>${list.length ? list.map(row => `<tr data-entry-id="${esc(row.id)}"><th scope="row" class="db-name-column"><a class="db-row-link" href="${rowURL(row)}"><span class="db-ref">${esc(row.ref)}</span><span class="db-row-title">${esc(row.title)}</span></a>${row.candidateKeys.length > 1 ? `<small class="db-merged">合并 ${row.candidateKeys.length} 条候选记录</small>` : ''}</th>${shown.map(key => `<td class="db-col-${key}">${cell(row, key)}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${shown.length + 1}" class="db-no-results">没有匹配的条目，请调整筛选条件。</td></tr>`}</tbody></table></div>`;
    }
    function renderPatterns(list) {
      function caseList(group, anchor, patternId) {
        return `<ul class="group-cases">${group.map(row => {
          const c = caseById.get(row.id);
          return `<li><a class="case-list-item" href="${rowURL(row, anchor)}"><div class="case-list-top"><h3>${esc(c.displayProject + ' ' + c.displayRef)}</h3><div class="tags">${sourceTags(c)}</div>${icon('arrow')}</div><p>${inline(db.patternSummary(c, patternId))}</p></a></li>`;
        }).join('')}</ul>`;
      }
      const triageGroups = [
        {status: 'difficult', title: '疑难问题', description: '已完成复核，暂不归入现有 Pattern，计入已分类进度。'},
        {status: 'excluded', title: '已剔除出访问控制 GroundTruth', description: '已完成复核并决定剔除，计入已分类进度；保留原始来源、评级和剔除依据，方便追溯。'},
      ];
      return `<div class="pattern-list">${db.groupByPattern(list, patterns).filter(({pattern}) => !state.pattern.length || state.pattern.includes(pattern.id)).map(({pattern: p, rows: group}) => {
        return `<section class="pattern-group" id="pattern-${p.id}">${(p.aliases || []).map(alias => `<span id="pattern-${esc(alias)}" aria-hidden="true"></span>`).join('')}<header class="pattern-list-heading"><span class="group-number">${String(p.number).padStart(2, '0')}</span><h2><a href="${base}patterns/${p.id}.html">${esc(p.name)}</a></h2><span class="group-count">${group.length} 例</span></header><p class="pattern-definition">${esc(p.definition)}</p>${caseList(group, 'pattern-' + p.id, p.id)}</section>`;
      }).join('')}${triageGroups.map(group => {
        const matched = list.filter(row => row.classificationStatus === group.status);
        return matched.length ? `<section class="pattern-group triage-group ${group.status}-group" id="${group.status}"><header class="pattern-list-heading"><h2>${group.title}</h2><span class="group-count">${matched.length} 例</span></header><p class="pattern-definition">${group.description}</p>${caseList(matched, group.status)}</section>` : '';
      }).join('')}</div>${list.length ? '' : '<p class="db-no-results">没有匹配的案例，请调整筛选条件。</p>'}`;
    }
    function update() {
      const list = db.sortRows(db.filterRows(rows, state, patterns), state.sort, patterns);
      const chips = [];
      for (const key of db.keys) {
        if (isPatterns && key === 'status') continue;
        for (const value of state[key]) chips.push(`<button type="button" data-remove="${key}" data-value="${esc(value)}"><span>${esc(properties.find(p => p.key === key)?.label || '批次')}：${esc(labels.get(key + ':' + value) || value)}</span><span aria-hidden="true">×</span><span class="sr-only">移除此筛选</span></button>`);
      }
      document.getElementById('db-chips').innerHTML = chips.join('');
      document.getElementById('filter-count').textContent = chips.length ? String(chips.length) : '';
      document.getElementById('db-count').textContent = `显示 ${list.length} ${isPatterns ? '个独立已分类案例；多标签案例会出现在各所属分组' : '条'}`;
      document.getElementById('db-results').innerHTML = isPatterns ? renderPatterns(list) : renderTable(list);
      history.replaceState(null, '', location.pathname + queryString() + location.hash);
      document.querySelectorAll('[data-remove]').forEach(button => button.addEventListener('click', () => {
        state[button.dataset.remove] = state[button.dataset.remove].filter(value => value !== button.dataset.value);
        syncControls(); update();
      }));
      document.querySelectorAll('[data-sort]').forEach(button => button.addEventListener('click', () => {
        state.sort = button.dataset.sort === 'project-asc' && state.sort === 'project-asc' ? 'project-desc' : button.dataset.sort;
        document.getElementById('db-sort').value = state.sort; update();
      }));
    }
    function syncControls() {
      document.querySelectorAll('[data-filter]').forEach(input => {input.checked = state[input.dataset.filter].includes(input.value);});
      document.getElementById('db-search').value = state.q;
    }
    document.getElementById('db-search').addEventListener('input', event => {state.q = event.target.value; update();});
    document.getElementById('db-sort').addEventListener('change', event => {state.sort = event.target.value; update();});
    document.getElementById('db-filters-close').addEventListener('click', () => {
      document.getElementById('db-filters').open = false;
      document.querySelector('#db-filters > summary').focus();
    });
    document.querySelectorAll('[data-filter]').forEach(input => input.addEventListener('change', () => {
      const key = input.dataset.filter;
      state[key] = [...document.querySelectorAll(`[data-filter="${key}"]:checked`)].map(value => value.value);
      update();
    }));
    document.querySelectorAll('[data-column]').forEach(input => input.addEventListener('change', () => {
      state.columns = db.columnKeys.filter(key => document.querySelector(`[data-column="${key}"]`).checked); update();
    }));
    document.getElementById('db-clear').addEventListener('click', () => {
      state.q = ''; for (const key of db.keys) state[key] = [];
      if (isPatterns) state.status = [...completedStatuses];
      syncControls(); update();
    });
    document.addEventListener('click', event => {
      document.querySelectorAll('.db-popover[open]').forEach(detail => {if (!detail.contains(event.target)) detail.open = false;});
    }, {signal: ctx.signal});
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') document.querySelectorAll('.db-popover[open]').forEach(detail => {detail.open = false; detail.querySelector('summary').focus();});
    }, {signal: ctx.signal});
    update();
  }
  window.ATLAS_WORKBENCH = {mount};
})();
