'use strict';
const BASE = document.body.dataset.base || './';
const PAGE = document.body.dataset.page || 'index';
const CURRENT = document.body.dataset.current || '';
const {cases, catalog, patterns, formalization = null, updatedAt, preparedReports = [], reports = preparedReports, reportBatches = [], entries = []} = window.ATLAS;
const main = document.getElementById('main');
const patternById = new Map(patterns.map(p => [p.id, p]));
const statusNames = {classified: '已分类', difficult: '疑难', excluded: '已剔除', unclassified: '未分类'};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const inline = s => String(s ?? '').split(/(`[^`]+`|\*\*[^*]+\*\*)/g).map(t => t.startsWith('`') ? `<code>${esc(t.slice(1,-1))}</code>` : t.startsWith('**') ? `<strong>${esc(t.slice(2,-2))}</strong>` : esc(t)).join('');
const name = c => `${c.displayProject} ${c.displayRef}`;
const caseURL = c => `${BASE}cases/${c.id}.html`;
const patternURL = p => `${BASE}patterns/${p.id}.html`;
const groupCases = p => cases.filter(c => window.ATLAS_DATABASE.hasPattern(c.classification, p.id));
const preparedById = new Map(preparedReports.map(report => [report.id, report]));
const preparedTag = '<span class="source-tag prepared">报告已准备</span>';
const preparedRecordTag = report => report?.recordType === 'source-review' ? '<span class="source-tag prepared">源码复核记录</span>' : preparedTag;
const icons = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  list: '<path d="M9 5h12M9 12h12M9 19h12M3 5h.01M3 12h.01M3 19h.01"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  archive: '<rect x="3" y="3" width="18" height="5" rx="1"/><path d="M5 8v13h14V8m-10 5h6"/>',
  external: '<path d="M14 3h7v7m0-7-11 11M9 4H4v16h16v-5"/>',
  file: '<path d="M14 2H5v20h14V7l-5-5Zm0 0v6h5M8 12h8M8 16h8"/>'
};
const icon = (id, cls='') => `<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[id] || icons.file}</svg>`;
const statusTag = status => `<span class="status-tag ${status}"><span></span>${statusNames[status]}</span>`;
function sourceTags(c, detailed=false) {
  if (c.sourceType === 'audit') return `<span class="source-tag audit">${esc(c.dataset || 'Code4rena')}</span><span class="severity ${c.severity === 'H' ? 'high' : c.severity === 'M' ? 'medium' : 'info'}">${c.recordType === 'source-review' || c.classification?.status === 'excluded' || c.classificationStatus === 'excluded' ? '原报告 ' : ''}${esc(({H: 'H · 高危', M: 'M · 中危'})[c.severity] || c.severity)}</span>`;
  return `<span class="source-tag ${c.sourceType}">${c.sourceType === 'cve' ? 'CVE 案例' : '攻击事件'}</span>${detailed && c.sourceType === 'incident' ? '<span class="default-risk">按最高风险处理 · 不另分级</span>' : ''}`;
}

function renderNav() {
  const c = cases.find(c => c.id === CURRENT);
  const returningTo = new URLSearchParams(location.search).get('return') || '';
  const patternActive = PAGE === 'index' || PAGE === 'pattern' || PAGE === 'case' && (returningTo.startsWith('index.html') || c?.classification.status === 'classified' && !returningTo.startsWith('entries'));
  document.getElementById('nav').innerHTML = `<a href="${BASE}index.html" ${patternActive ? 'aria-current="page"' : ''}>Pattern 列表</a><a href="${BASE}entries.html" ${!patternActive ? 'aria-current="page"' : ''}>漏洞条目</a>`;
  if (window.ATLAS.coveragePage) {
    const coverage = document.createElement('a');
    coverage.href = BASE + window.ATLAS.coveragePage;
    coverage.textContent = '检测结果';
    document.getElementById('nav').append(coverage);
  }
}

function databaseReturnURL() {
  const value = new URLSearchParams(location.search).get('return');
  return value && /^(entries|index|catalog|pending)\.html(?:[?#].*)?$/.test(value) ? BASE + value : null;
}

function mountWorkbench(mode, defaultStatus, prefixHtml = '') {
  document.body.classList.toggle('database-view', mode === 'entries');
  document.getElementById('page-label').textContent = mode === 'patterns' ? 'Pattern 列表' : '漏洞条目';
  window.ATLAS_WORKBENCH.mount(mode, {base: BASE, main, rows: entries, cases, patterns, defaultStatus, prefixHtml, esc, inline, icon, sourceTags});
}

function renderFormalization() {
  if (!formalization?.majorPatterns?.length) return '';
  const mappedCategoryIds = new Set(formalization.majorPatterns.flatMap(major => major.minorPatterns.flatMap(minor => minor.sourceCategoryIds)));
  const relatedCategoryIds = new Set(formalization.majorPatterns.flatMap(major => major.relatedCategoryIds || []));
  const pendingPatterns = patterns.filter(pattern => !mappedCategoryIds.has(pattern.id));
  const caseById = new Map(cases.map(value => [value.id, value]));
  const stats = formalization.stats;
  const essenceDefinition = formalization.essenceDefinition ? `<section class="formal-essence" aria-labelledby="formal-essence-title"><span class="formal-kicker">ESSENCE DEFINITION</span><h2 id="formal-essence-title">权限控制的本质</h2><p>${esc(formalization.essenceDefinition)}</p></section>` : '';
  const majorSections = formalization.majorPatterns.map((major, majorIndex) => {
    const minorCards = major.minorPatterns.map((minor, minorIndex) => {
      const sources = minor.sourceCategories.map(category => `<a class="formal-source" href="${patternURL(category)}"><span>旧分类 · ${esc(category.label)}</span><b>${category.caseCount} 例</b>${icon('arrow')}</a>`).join('');
      const witnessFormula = minor.witnessFormula ? `<div class="formal-witness-formula"><span>对应见证子集</span><code>${esc(minor.witnessFormula)}</code></div>` : '';
      return `<article class="formal-minor"><div class="formal-card-index">小类 ${majorIndex + 1}.${minorIndex + 1}</div><p class="formal-discriminant">${esc(minor.discriminant)}</p><h3>${esc(minor.name)}</h3><code class="formal-formula">${esc(minor.formula)}</code>${witnessFormula}<p>${esc(minor.description)}</p><div class="formal-sources"><span>由旧分类迁入</span>${sources}</div></article>`;
    }).join('');
    const attributes = (major.attributes || []).map(attribute => `<div class="formal-attribute"><b>${esc(attribute.name)}</b><div>${attribute.values.map(value => `<span>${esc(value)}</span>`).join('')}</div></div>`).join('');
    const renderSymbols = values => values.map(symbol => `<div><code>${esc(symbol.symbol)}</code><span>${esc(symbol.meaning)}</span></div>`).join('');
    const symbols = renderSymbols(major.symbols || []);
    const expandedSymbols = renderSymbols(major.expandedSymbols || []);
    const witness = major.witnessModel || {};
    const witnessSets = (witness.sets || []).map(value => `<div class="formal-witness-set"><b>${esc(value.symbol)}</b><code>${esc(value.formula)}</code><span>${esc(value.meaning)}</span></div>`).join('');
    const witnessSymbols = renderSymbols(witness.symbols || []);
    const related = (major.relatedCategories || []).map(category => `<a href="${patternURL(category)}">${esc(category.label)} <span>${category.caseCount} 例</span></a>`).join('');
    const reviewed = (major.reviewedCaseIds || []).map(caseId => {
      const item = caseById.get(caseId);
      return item ? `<a href="${caseURL(item)}">${esc(name(item))}</a>` : `<span>${esc(caseId)}</span>`;
    }).join('');
    return `<section class="formal-major" aria-labelledby="formal-major-${esc(major.id)}">
      <div class="formal-major-card">
        <div class="formal-major-top"><div><span class="formal-kicker">大类 ${String(majorIndex + 1).padStart(2, '0')}</span><h2 id="formal-major-${esc(major.id)}">${esc(major.name)}</h2><p class="formal-english">${esc(major.englishName)}</p></div><span class="formal-state">形式化草案</span></div>
        <p class="formal-major-description">${esc(major.description)}</p>
        <div class="formal-layer-grid formal-layer-single">
          <article class="formal-layer formal-semantic"><span class="formal-layer-kicker">SEMANTIC DEFINITION</span><h3>事件级漏洞定义</h3><code class="formal-formula formal-formula-major">${esc(major.formula)}</code><p class="formal-plain-definition">${esc(major.plainDefinition || '')}</p><details class="formal-expansion"><summary>查看完整语义展开</summary><div><span>事件组成</span><code>${esc(major.eventDefinition || '')}</code></div><code class="formal-formula">${esc(major.expandedFormula || '')}</code></details></article>
        </div>
        <details class="formal-symbols" open><summary>主公式符号 <span>${(major.symbols || []).length} 项</span></summary><div class="formal-symbol-list">${symbols}</div></details>
        <details class="formal-symbols formal-expanded-symbols"><summary>完整展开式符号 <span>${(major.expandedSymbols || []).length} 项</span></summary><div class="formal-symbol-list">${expandedSymbols}</div></details>
        <div class="formal-major-stats"><span><b>${major.mappedMembershipCount}</b> 个旧标签落点</span><span><b>${major.candidateCaseCount}</b> 个候选案例载体</span><span><b>${major.reviewedCaseCount}</b> 个已逐案复核</span></div>
      </div>
      <section class="formal-witness-model"><div class="formal-section-heading"><div><span class="formal-kicker">WITNESS SET PARTITION</span><h3>${esc(witness.title || '见证集合划分')}</h3></div><p>${esc(witness.description || '')}</p></div><div class="formal-witness-formulas"><code class="formal-formula">${esc(witness.formula || '')}</code><code class="formal-formula">${esc(witness.partitionFormula || '')}</code></div><div class="formal-witness-grid">${witnessSets}</div><details class="formal-symbols formal-witness-symbols"><summary>finding 与见证集合符号 <span>${(witness.symbols || []).length} 项</span></summary><div class="formal-symbol-list">${witnessSymbols}</div></details></section>
      <div class="formal-split"><span>在 finding 层按 W₁(v) 是否为空划分</span></div>
      <div class="formal-minor-grid">${minorCards}</div>
      <aside class="formal-partition"><b>互斥与完备：</b><span>${esc(witness.partitionRule || '')}</span></aside>
      <section class="formal-attributes"><div class="formal-section-heading"><div><span class="formal-kicker">ATTRIBUTES</span><h3>风险差异保留为属性，不继续拆成小类</h3></div><p>例如“一次性”与“可反复”影响风险高低，但不改变状态转换缺少授权这一共同结构。</p></div><div class="formal-attribute-grid">${attributes}</div></section>
      <aside class="formal-related"><div><span class="formal-kicker">RELATED, NOT MERGED YET</span><h3>相关旧分类暂不删除</h3><p>“共享实现初始化未锁定”目前可解释为目标上下文为共享实现的候选属性，但在逐案验证完成前仍保留为独立旧分类。</p></div><div class="formal-related-links">${related}</div></aside>
      <div class="formal-review"><div><span>${icon('check')} 已检查案例</span>${reviewed}</div><p>${esc(major.reviewStatus)}</p></div>
    </section>`;
  }).join('');
  const pendingCards = pendingPatterns.map(pattern => `<a class="formal-pending-card" href="${patternURL(pattern)}"><span class="formal-pending-top"><b>${String(pattern.number).padStart(2, '0')}</b>${relatedCategoryIds.has(pattern.id) ? '<em>相关属性候选</em>' : '<em>待形式化</em>'}</span><strong>${esc(pattern.label)}</strong><small>${esc(pattern.name)}</small><span class="formal-pending-count">${groupCases(pattern).length} 例 ${icon('arrow')}</span></a>`).join('');
  return `<section class="formalization-hub" aria-labelledby="formalization-title"><header class="formal-hero"><div><span class="formal-kicker">FORMALIZATION MIGRATION · V${esc(formalization.formalizationVersion || '0.1')}</span><h1 id="formalization-title">${esc(formalization.title)}</h1><p>${esc(formalization.subtitle)}</p></div><span class="formal-draft">草案 · 逐案验证中</span></header>${essenceDefinition}<div class="formal-notice">${icon('layers')}<p><b>${esc(formalization.notice)}</b><span>${esc(formalization.principle)} 迁移判断单位为 <code>${esc(formalization.classificationUnit)}</code>。</span></p></div><div class="formal-metrics"><div><b>${stats.majorPatternCount}</b><span>个新形式化大类</span></div><div><b>${stats.mappedCategoryCount}<small> / ${stats.totalCategoryCount}</small></b><span>旧分类完成结构映射</span></div><div><b>${stats.candidateCaseCount}</b><span>个候选案例载体</span></div><div><b>${stats.reviewedCaseCount}<small> / ${stats.candidateCaseCount}</small></b><span>候选案例已逐案检查</span></div></div>${majorSections}<details class="formal-pending" open><summary><span><span class="formal-kicker">MIGRATION QUEUE</span><strong>尚未形式化的旧分类</strong></span><b>${pendingPatterns.length} 个</b></summary><p>这些分类的名称、定义、案例与旧工作台入口均保持原状；后续只在完成谓词与逐案验证后再迁移。</p><div class="formal-pending-grid">${pendingCards}</div></details><div class="formal-legacy-divider" id="legacy-taxonomy"><div><span class="formal-kicker">LEGACY TAXONOMY</span><h2>完整旧分类工作台</h2><p>以下列表继续作为当前 Ground Truth 的正式浏览入口。</p></div><a href="#formalization-title">返回形式化迁移视图 ↑</a></div></section>`;
}

function renderList() {
  mountWorkbench('patterns', 'classified', renderFormalization());
}

function renderCatalog() {
  mountWorkbench('entries', PAGE === 'pending' ? 'unclassified' : '');
}

function renderCandidate() {
  const entry = catalog.find(value=>value.id === CURRENT);
  if (!entry || entry.reviewStatus !== 'pending') {main.innerHTML='<h1>未找到待复核候选</h1>';return;}
  if (entry.reportId) { renderCase(preparedById.get(entry.reportId)); return; }
  const databaseRow = entries.find(row => row.candidateKeys.includes(entry.key));
  const returnURL = databaseReturnURL() || BASE + 'entries.html';
  const links = entry.originalSources.map(source=>`<a href="${esc(source.url)}" target="_blank" rel="noopener"><span>${esc(source.label)} ${icon('external')}</span><small>${esc(new URL(source.url).hostname)}</small></a>`).join('');
  document.getElementById('page-label').textContent = '待复核候选';
  main.innerHTML = `<a class="back-link" href="${esc(returnURL)}">← 返回漏洞条目</a><header class="case-head candidate-head"><div class="case-heading-top"><span class="case-id">${esc(entry.ref)} · 候选记录</span><div class="tags">${statusTag('unclassified')}<span class="db-tag report-review">报告待复核</span>${sourceTags(entry)}</div></div><h1>${esc(databaseRow?.project || entry.project)}</h1><p class="candidate-function">数据集记录函数：<code>${esc(entry.function || '未登记')}</code></p><p class="candidate-notice">${entry.reportPreparation === 'held' ? esc(databaseRow?.reportReason || '关键材料待补充，暂缓生成报告。') : '本候选等待逐例复核，可从以下原始资料和对应源码开始。'}</p></header><section class="candidate-materials"><h2>原始来源与源码</h2><div class="source-links">${links}</div><ul class="candidate-source-files">${entry.sourceFiles.map(source=>`<li><a href="${BASE+source.localUrl}" target="_blank" rel="noopener">${icon('file')} ${esc(source.file)} ${icon('external')}</a>${source.url?`<a class="upstream-source" href="${esc(source.url)}" target="_blank" rel="noopener">上游源码 ${icon('external')}</a>`:''}</li>`).join('')}</ul></section><section class="candidate-record"><h2>候选标识</h2><dl class="role-list"><div><dt>稳定路径标识</dt><dd><code>${esc(entry.key)}</code></dd></div><div><dt>数据集目录</dt><dd><code>datasets/${esc(entry.audit)}</code></dd></div><div><dt>数据集登记编号</dt><dd>${esc(entry.ref)}</dd></div><div><dt>报告状态</dt><dd>待复核</dd></div><div><dt>分类状态</dt><dd>未分类</dd></div></dl></section><details class="case-sources candidate-history"><summary>历史辅助材料</summary><div class="source-group"><p>数据集历史标注由模型生成，供复核时对照。</p><a class="text-link" href="${BASE+entry.annotationUrl}" target="_blank" rel="noopener">查看项目历史标注 ${icon('external')}</a></div></details>`;
}

function renderPreparedList() {
  const params = new URLSearchParams(location.search);
  const batch = reportBatches.find(value=>value.id === params.get('batch'));
  const selectedIds = batch ? new Set(batch.reportIds) : null;
  const visibleReports = selectedIds ? reports.filter(report=>selectedIds.has(report.id)) : reports;
  const groups = new Map();
  for (const report of visibleReports) {
    if (!groups.has(report.audit)) groups.set(report.audit, []);
    groups.get(report.audit).push(report);
  }
  const covered = new Set(visibleReports.flatMap(report=>report.candidateKeys)).size;
  const preparedCount = visibleReports.filter(report=>report.reportState === 'prepared').length;
  const sourceReviewCount = visibleReports.filter(report=>report.recordType === 'source-review').length;
  const batchTitle = batch ? batch.title : reportBatches.map(value=>value.title).join('；');
  const selector = reportBatches.length > 1 ? `<form class="catalog-filters" role="search" aria-label="筛选报告批次"><label>报告批次<select id="report-batch"><option value="all">全部批次</option>${reportBatches.map(value=>`<option value="${esc(value.id)}">${esc(value.title)}</option>`).join('')}</select></label></form>` : '';
  const sections = [...groups.values()].map(group=>`<section class="catalog-project"><header><h2>${esc(group[0].project)}</h2><span>${group.length} 份</span></header><p class="catalog-project-path">${esc(group[0].audit)}</p><ul class="prepared-report-list">${group.map(report=>`<li><a class="case-list-item" href="${BASE+report.url}"><div class="case-list-top"><h3>${esc(name(report))} · ${esc(report.title)}</h3><div class="tags">${report.reportState==='reviewed'?statusTag(report.classification.status):preparedRecordTag(report)}${sourceTags(report)}</div>${icon('arrow')}</div><p>${inline(report.shortDescription)}</p></a></li>`).join('')}</ul></section>`).join('');
  document.getElementById('page-label').textContent = '复核报告';
  main.innerHTML = `<a class="back-link" href="${BASE}pending.html">← 返回待复核清单</a><header class="index-heading"><h1>复核报告</h1><p class="progress-line"><strong>${visibleReports.length} 份${sourceReviewCount ? '资料' : '报告'}</strong><span>·</span>${groups.size} 个项目<span>·</span>覆盖 ${covered} 条候选<span>·</span>${visibleReports.length-preparedCount} 已复核<span>·</span>${preparedCount} 待复核</p><p class="index-note">${esc(batchTitle)}。报告按原始资料整理，已确认的案例同步显示归类状态。${sourceReviewCount ? `含 ${sourceReviewCount} 份独立源码复核记录，不作为漏洞成立结论。` : ''}</p></header>${selector}<div id="report-results">${sections}</div>`;
  const select = document.getElementById('report-batch');
  if (select) {
    select.value = batch?.id || 'all';
    select.addEventListener('change',()=>{
      const url = new URL(location.href);
      if (select.value === 'all') url.searchParams.delete('batch');
      else url.searchParams.set('batch',select.value);
      history.replaceState(null,'',url);
      renderPreparedList();
    });
  }
}

function renderPattern() {
  const p = patternById.get(CURRENT);
  if (!p) { main.innerHTML = '<h1>未找到该分类</h1>'; return; }
  const list = groupCases(p);
  document.getElementById('page-label').textContent = 'Pattern 详情';
  main.innerHTML = `<a class="back-link" href="${BASE}index.html#pattern-${p.id}">← 返回 Pattern 列表</a><header class="pattern-page-heading"><div class="eyebrow">PATTERN ${String(p.number).padStart(2,'0')} <span>/ ${String(patterns.length).padStart(2,'0')}</span></div><h1>${esc(p.name)}</h1><p class="pattern-page-label">${esc(p.label)}</p><div class="tags"><span class="source-tag pattern">${list.length} 个已归类案例</span>${[...new Set(list.filter(c=>c.sourceType==='audit').map(c=>c.dataset || 'Code4rena'))].map(name=>`<span class="source-tag audit">${esc(name)}</span>`).join('')}${list.some(c=>c.sourceType==='incident')?'<span class="source-tag incident">攻击事件</span>':''}</div></header><section class="definition-panel"><span class="section-kicker">PATTERN DEFINITION</span><h2>模式定义</h2><p>${esc(p.definition)}</p></section><section><div class="section-title"><div><h2>对应案例 <span class="heading-count">${list.length}</span></h2><p>从具体问题返回抽象模式。</p></div></div><div class="pattern-cases">${list.map(c=>`<article class="pattern-case"><div class="pattern-case-top"><a href="${caseURL(c)}"><h3>${esc(name(c))}</h3></a><div class="tags">${sourceTags(c)}</div></div><p>${inline(window.ATLAS_DATABASE.patternSummary(c, p.id))}</p><div class="pattern-case-bottom">${statusTag('classified')}<a class="text-link" href="${caseURL(c)}">查看漏洞与源码 ${icon('arrow')}</a></div></article>`).join('')}</div></section><nav class="pager" aria-label="分类翻页">${p.number>1 ? `<a href="${patternURL(patterns[p.number-2])}"><small>上一个 Pattern</small><b>${esc(patterns[p.number-2].label)}</b></a>` : '<span></span>'}${p.number<patterns.length ? `<a class="next" href="${patternURL(patterns[p.number])}"><small>下一个 Pattern</small><b>${esc(patterns[p.number].label)}</b></a>` : `<a class="next" href="${BASE}index.html"><small>分类列表</small><b>返回列表</b></a>`}</nav>`;
}

function syntax(line) {
  return line.split(/(\/\/.*$|"[^"\n]*"|'[^'\n]*'|\b(?:function|modifier|external|public|private|internal|returns|return|if|else|require|revert|address|bool|uint\d*|bytes\d*|true|false|emit|override|view|payable|constructor|for|interface|contract|pragma)\b)/g).map(t=>t.startsWith('//')?`<span class="comment">${esc(t)}</span>`:/^['"]/.test(t)?`<span class="string">${esc(t)}</span>`:/^(function|modifier|external|public|private|internal|returns|return|if|else|require|revert|address|bool|uint\d*|bytes\d*|true|false|emit|override|view|payable|constructor|for|interface|contract|pragma)$/.test(t)?`<span class="keyword">${esc(t)}</span>`:esc(t)).join('');
}
function code(s,j) {
  return `<section class="snippet" aria-label="${esc(s.file)}"><div class="filebar"><span>${icon('file')}<b>${esc(s.contract || s.file)}</b>${s.contract ? `<small>${esc(s.file)}</small>` : ''}</span><a href="${BASE+s.source}#L${s.start}" target="_blank" rel="noopener">${s.provenance === 'report-excerpt' ? '查看报告摘录' : s.provenance === 'reconstructed' ? '查看还原代码' : '完整源码'} ${icon('external')}</a></div><div class="code-provenance ${s.provenance === 'reconstructed' ? 'reconstructed' : ''}">${esc(s.provenanceLabel)} · L${s.start}–${s.start+s.lines.length-1}</div><div class="code-layout"><div class="code-scroll" tabindex="0" aria-label="源码"><pre><code>${s.lines.map((line,k)=>{const n=s.start+k; const a=s.notes.findIndex(v=>n>=v.from&&n<=(v.to||v.from));return `<span class="code-line ${a>=0?'marked':''}" id="s${j}-L${n}" data-note="${j}-${a}"><a class="line-number" href="#s${j}-L${n}" aria-label="第 ${n} 行">${n}</a><span class="code-text">${syntax(line)}</span>${a>=0&&n===s.notes[a].from?`<span class="line-pin">${a+1}</span>`:''}</span>`;}).join('')}</code></pre></div><aside class="annotations" aria-label="代码注释">${s.notes.map((n,k)=>`<button class="annotation" data-focus="${j}-${k}" data-target="s${j}-L${n.from}" aria-pressed="false"><span class="note-heading"><i>${k+1}</i><b>${esc(n.title)}</b></span><span class="note-range">L${n.from}${n.to&&n.to!==n.from?'–'+n.to:''}</span><span>${inline(n.text)}</span></button>`).join('')}</aside></div></section>`;
}

function operationComparison(value) {
  if (!value) return '';
  const rows = value.rows.map(row => `<tr>${row.values.map((cell, index) => index === 0 ? `<th scope="row">${inline(cell)}</th>` : `<td>${inline(cell)}</td>`).join('')}<td>${row.evidence.map(ref => `<a href="#s${Number(ref.snippet)}-L${Number(ref.line)}">${esc(ref.label)}</a>`).join(' · ')}</td></tr>`).join('');
  return `<section class="operation-comparison" aria-labelledby="operation-comparison-title"><h3 id="operation-comparison-title">${esc(value.title)}</h3><p>${inline(value.context)}</p><div class="comparison-scroll" role="region" aria-label="${esc(value.title)}" tabindex="0"><table><caption class="sr-only">${esc(value.title)}</caption><thead><tr>${value.columns.map(column => `<th scope="col">${esc(column)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div></section>`;
}

function classificationPanel(decision, assignedPatterns) {
  if (!decision) return '';
  const summary = String(decision.summary || '').trim();
  const reason = String(decision.reason || '').trim();
  const patternSummaries = decision.patternSummaries && typeof decision.patternSummaries === 'object'
    ? decision.patternSummaries
    : {};
  const perPattern = assignedPatterns.map(pattern => ({
    pattern,
    summary: String(patternSummaries[pattern.id] || '').trim()
  })).filter(item => item.summary && (assignedPatterns.length > 1 || item.summary !== summary));
  if (!summary && !reason && !perPattern.length) return '';
  const reasonMarkup = reason.length > 320
    ? `<details class="classification-reason"><summary>分类理由（展开）</summary><p class="decision-reason">${inline(reason)}</p></details>`
    : reason ? `<p class="decision-reason"><strong>分类理由：</strong>${inline(reason)}</p>` : '';
  return `<section class="classification-panel ${esc(decision.status || '')}" aria-label="当前分类依据"><div class="classification-heading"><span class="section-kicker">当前分类依据</span></div>${summary ? `<div class="case-classification-summary"><small>总体摘要</small><p>${inline(summary)}</p></div>` : ''}${perPattern.map(({pattern, summary: text}) => `<div class="case-classification-summary pattern-classification-summary"><small>${esc(pattern.name)} · 标签摘要</small><p>${inline(text)}</p></div>`).join('')}${reasonMarkup}</section>`;
}

function supplementalContent(html) {
  if (!html || !String(html).trim()) return '';
  const template = document.createElement('template');
  template.innerHTML = String(html);
  for (const element of template.content.querySelectorAll('[href], [src]')) {
    for (const attribute of ['href', 'src']) {
      const value = element.getAttribute(attribute);
      if (!value) continue;
      const trimmed = value.trim();
      if (!trimmed || trimmed.startsWith('#') || trimmed.startsWith('//') || /^[a-z][a-z\d+.-]*:/i.test(trimmed)) continue;
      if (/^(?:\/?)(?:cases|sources|assets)\//.test(trimmed)) {
        element.setAttribute(attribute, BASE + trimmed.replace(/^\//, ''));
      }
    }
  }
  template.content.querySelectorAll('details').forEach(detail => { detail.open = false; });
  return `<section class="supplemental-content" aria-label="补充详情">${template.innerHTML}</section>`;
}

function renderCase(preparedReport = null) {
  const c = preparedReport || cases.find(c=>c.id === CURRENT);
  if (!c) {main.innerHTML='<h1>未找到该案例</h1>';return;}
  const isPrepared = !!preparedReport;
  const isSourceReview = c.recordType === 'source-review';
  const batch = reportBatches.find(value=>value.reportIds.includes(c.id));
  const reportListURL = BASE+'reports.html'+(batch ? '?batch='+encodeURIComponent(batch.id) : '');
  const d=c.classification || {status:'unclassified',patternIds:[]}, assignedPatterns=window.ATLAS_DATABASE.patternIds(d).map(id => patternById.get(id)), p=assignedPatterns.length === 1 ? assignedPatterns[0] : null, idx=cases.indexOf(c), detail=c.detail;
  const reportIndex = preparedReports.indexOf(c);
  const fromDatabase = databaseReturnURL();
  const backURL = fromDatabase || (d.status === 'classified' ? BASE + 'index.html' + (p ? '#pattern-' + p.id : '') : BASE + 'entries.html' + (isPrepared ? '' : '?status=' + d.status));
  const backLabel = fromDatabase?.includes('index.html') || !fromDatabase && d.status === 'classified' ? '返回 Pattern 列表' : '返回漏洞条目';
  const paragraphs = values => values.map(value=>`<p>${inline(value)}</p>`).join('');
  const relatedCases = (detail.relatedCases || []).map(id => cases.find(value => value.id === id)).filter(Boolean);
  const relatedLinks = relatedCases.length ? `<nav aria-label="关联案例"><p>关联案例：${relatedCases.map(value => `<a href="${esc(caseURL(value))}">${esc(name(value))} · ${esc(value.title)}</a>`).join('；')}</p></nav>` : '';
  const sourceLinks = values => values.filter(source => source.url && String(source.url).trim()).map(source=>`<a href="${source.local?BASE:''}${esc(source.url)}" target="_blank" rel="noopener"><span>${esc(source.label)} ${icon('external')}</span><small>${esc(source.detail||'查看来源')}</small></a>`).join('');
  const primary = c.sources.filter(source=>source.kind === 'primary' && source.url && String(source.url).trim());
  const codeSources = c.sources.filter(source=>source.kind === 'code' || source.kind === 'evidence');
  const historical = c.sources.filter(source=>source.kind === 'model');
  const verifiedContractInfo = c.verifiedContract ? `<p class="candidate-function">核验合约：<a href="${esc(c.verifiedContract.url)}" target="_blank" rel="noopener"><code>${esc(c.verifiedContract.address)}</code> ${icon('external')}</a> · 函数：<code>${esc(c.functionDisplay || '')}</code></p><p class="candidate-notice">原数据集地址 <code>${esc(c.verifiedContract.originalAddress)}</code> 对应另一同名部署，已按原始披露纠正；旧标识保留用于追溯。</p>` : '';
  document.getElementById('page-label').textContent = name(c);
  const supplemental = supplementalContent(c.supplementalHtml);
  const classification = isPrepared ? '' : classificationPanel(d, assignedPatterns);
  const primaryLink = primary[0] ? `<a class="primary-link" href="${esc(primary[0].local ? BASE + primary[0].url : primary[0].url)}" target="_blank" rel="noopener">${c.sourceType==='audit'?'原始审计报告':c.sourceType==='incident'?'事件原始资料':'原始披露记录'} ${icon('external')}</a>` : '';
  main.innerHTML = `<a class="back-link" href="${esc(backURL)}">← ${backLabel}</a><header class="case-head"><div class="case-heading-top"><span class="case-id">${esc(name(c))}</span><div class="tags">${isPrepared ? '<span class="db-tag report-complete">报告完整</span>'+statusTag('unclassified') : statusTag(d.status)}${sourceTags(c,true)}</div></div><h1>${esc(c.title)}</h1>${verifiedContractInfo}<div class="case-context">${isPrepared?`<span class="case-decision">${isSourceReview ? '独立源码核对记录，等待分类' : '报告完整，等待分类'}</span>`:assignedPatterns.length?`<div class="case-patterns" aria-label="Pattern 标签">${assignedPatterns.map(pattern => `<a class="case-pattern" href="${patternURL(pattern)}"><span>Pattern ${String(pattern.number).padStart(2,'0')}</span>${esc(pattern.name)}</a>`).join('')}</div>`:`<span class="case-decision">${d.status === 'difficult' ? '归类：疑难问题' : d.status === 'excluded' ? '归类：已剔除出访问控制 GroundTruth' : '归类：待分类'}</span>`}${primaryLink}${c.markdownUrl?`<a class="primary-link" href="${BASE+c.markdownUrl}" download>${isSourceReview ? '下载复核记录' : '下载报告'} ${icon('download')}</a>`:''}</div>${c.candidateKeys?.length>1?`<p class="report-coverage">同一 ${esc(c.displayRef)} finding 的 ${c.candidateKeys.length} 条候选记录合并讲解。</p>`:''}<nav class="case-outline" aria-label="本页目录"><a href="#background">1. 背景</a><a href="#description">2. ${isSourceReview ? '源码核对与代码' : '漏洞描述与代码'}</a><a href="#repair">3. ${isSourceReview ? '修复与验证建议' : '修复方案'}</a></nav></header>${classification}
    <section class="detail-section" id="background"><h2><span>1.</span> 背景：正常规则与角色关系</h2><div class="prose">${paragraphs(detail.background)}${relatedLinks}</div><dl class="role-list" aria-label="角色关系">${detail.roles.map(role=>`<div><dt>${inline(role.actor)}</dt><dd>${inline(role.role)}</dd></div>`).join('')}</dl></section>
    <section class="detail-section" id="description"><h2><span>2.</span> ${isSourceReview ? '源码核对：执行路径与回滚行为' : '漏洞描述：触发过程与关键代码'}</h2>${operationComparison(detail.operationComparison)}<div class="prose">${paragraphs(detail.description)}</div><ol class="trigger-steps" aria-label="触发过程">${detail.steps.map(step=>`<li>${inline(step)}</li>`).join('')}</ol>${c.snippets.length ? '<p class="code-help">关键位置已高亮，点击注释可定位对应代码。</p>' : '<p class="code-help">本案例未登记可展示的漏洞源码，具体依据见当前分类与来源资料。</p>'}${c.snippets.map(code).join('')}</section>
    <section class="detail-section repair-section" id="repair"><h2><span>3.</span> ${isSourceReview ? '防御性修复与验证建议' : '修复方案'}</h2><div class="prose">${paragraphs(detail.fix)}</div>${detail.fixCode?`<div class="fix-code"><small>修复思路示例 · 非原始漏洞代码</small><pre><code>${esc(detail.fixCode)}</code></pre></div>`:''}</section>
    ${supplemental}<details class="case-sources" id="sources"><summary>来源与原文 <span>原始资料 ${primary.length} · 源码与证据 ${codeSources.length}</span></summary><div class="source-group"><h3>原始报告与事件资料</h3><div class="source-links">${sourceLinks(primary)}</div></div><div class="source-group"><h3>对应源码与补充证据</h3><div class="source-links">${sourceLinks(codeSources)}</div></div><details class="historical-sources"><summary>数据集历史标注（模型生成）</summary><p>历史辅助材料，不作为本页漏洞结论的优先依据。</p><div class="source-links">${sourceLinks(historical)}</div></details><p class="source-path">${c.verifiedContract ? '冻结数据索引（原错配地址，仅供追溯）：' : ''}${esc(c.audit)} — ${esc(c.displayRef)}</p></details>
    ${isPrepared?`<nav class="pager" aria-label="报告翻页">${reportIndex>0?`<a href="${BASE+preparedReports[reportIndex-1].url}"><small>上一份</small><b>${esc(name(preparedReports[reportIndex-1]))}</b></a>`:`<a href="${reportListURL}"><small>本批报告</small><b>返回列表</b></a>`}${reportIndex<preparedReports.length-1?`<a class="next" href="${BASE+preparedReports[reportIndex+1].url}"><small>下一份</small><b>${esc(name(preparedReports[reportIndex+1]))}</b></a>`:`<a class="next" href="${reportListURL}"><small>本批报告</small><b>返回列表</b></a>`}</nav>`:`<nav class="pager" aria-label="漏洞翻页">${idx>0?`<a href="${caseURL(cases[idx-1])}"><small>上一例</small><b>${esc(name(cases[idx-1]))}</b></a>`:`<a href="${BASE}index.html"><small>分类列表</small><b>返回列表</b></a>`}${idx<cases.length-1?`<a class="next" href="${caseURL(cases[idx+1])}"><small>下一例</small><b>${esc(name(cases[idx+1]))}</b></a>`:`<a class="next" href="${BASE}index.html"><small>分类列表</small><b>返回列表</b></a>`}</nav>`}`;
  document.querySelectorAll('[data-focus]').forEach(b=>b.addEventListener('click',()=>{
    document.querySelectorAll('.annotation.active,.code-line.active').forEach(x=>{x.classList.remove('active');if(x.classList.contains('annotation'))x.setAttribute('aria-pressed','false');});
    b.classList.add('active');b.setAttribute('aria-pressed','true');
    document.querySelectorAll(`.code-line[data-note="${b.dataset.focus}"]`).forEach(x=>x.classList.add('active'));
    document.getElementById(b.dataset.target).scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
    history.replaceState(null,'','#'+b.dataset.target);
  }));
}

function scrollToHash() {
  if (location.hash) requestAnimationFrame(() => document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView({block: 'start'}));
}
renderNav();
document.getElementById('footer-note').textContent = `更新于 ${updatedAt}`;
if (PAGE === 'index') renderList(); else if (PAGE === 'pattern') renderPattern(); else if (['entries', 'catalog', 'pending'].includes(PAGE)) renderCatalog(); else if (PAGE === 'candidate') renderCandidate(); else if (PAGE === 'reports') renderPreparedList(); else if (PAGE === 'prepared') renderCase(preparedById.get(CURRENT)); else renderCase();
scrollToHash();
window.addEventListener('hashchange', scrollToHash);
