// The shared report renders executable paths. Delivery-only records have no graph.
const deliveryLabels = {delivered:'正常交付', truncated:'自我截断', refused:'安全拒答', held:'编译暂挂'};
const baseSelectView = selectView;
const baseRenderCases = renderCases;
const baseLoadCase = loadCase;
const emptyMessage = $('emptyReport').textContent;
loadCase = function (data, id) {
  $('emptyReport').textContent = emptyMessage;
  baseLoadCase(data, id);
};
const sharedChoosePath = choosePath;
choosePath = function (id) {
  const entry = state.entries?.find(e => e.paths.some(p => p.id === id));
  const receipt = entry?.paths.find(p => p.id === id);
  if (!receipt?.receipt_only) return sharedChoosePath(id);
  mobilePane('source'); clearResult('');
  state.draft = state.source = null; state.selected = id; $('reset').disabled = true;
  showDetail(false);
  const first = entry.first_attempt;
  const panel = $('emptyReport');
  panel.replaceChildren(el('strong',entry.title),el('p',entry.entry_ref),
    el('pre',entry.entry_lines.join('\n'),'output'),
    el('p',entry.model+' · '+receipt.branch),
    el('p','路径判定 '+receipt.actual+' · 受检资金边 '+receipt.checked_edges+' · 原件标记 '+receipt.extraction_status),
    el('p','首轮 gpt-6.2-astra · '+deliveryLabels[first.status]+' · '+first.path_count+' 条路径'),
    ...(first.model_sha256 ? [el('p','首轮原件 SHA-256 '+first.model_sha256,'caption')] : []),
    el('p','复跑原件 SHA-256 '+receipt.model_sha256,'caption'));
  panel.style.overflowWrap='anywhere';
  renderCases();
};

function inspectDelivery(entry) {
  mobilePane('source');
  if (entry.paths.length) return choosePath(entry.paths[0].id);
  clearResult('');
  state.draft = state.source = null;
  state.selected = entry.id;
  $('reset').disabled = true;
  showDetail(false);
  const panel = $('emptyReport');
  panel.replaceChildren(el('strong',entry.title),el('p',deliveryLabels[entry.status] + ' · 无模型与求解结果'),
    el('span','登记入口 · ' + entry.entry_ref),el('pre',entry.entry_lines.join('\n'),'output'));
  renderCases();
}

renderCases = function (sync = false) {
  if (!['latest','376'].includes(state.view)) return baseRenderCases(sync);
  const entries = state.entries || [];
  const query = $('search').value.toLowerCase().trim();
  const visible = entries.filter(e => {
    const keys = ['all',e.actual,e.status,'category:'+e.group];
    if (!(state.filter === 'miss' ? e.match === false : keys.includes(state.filter))) return false;
    return [e.id,e.package,e.title,...e.paths.map(pathSearch)].join(' ').toLowerCase().includes(query);
  });
  const active = e => e.id === state.selected || e.paths.some(p => p.id === state.selected);
  if (sync && visible.length && !visible.some(active)) {
    const selected = visible[0];
    const hit = selected.paths.find(p => query && pathSearch(p).includes(query));
    return hit ? choosePath(hit.id) : inspectDelivery(selected);
  }
  if (sync && !visible.length) {
    clearResult(''); state.source = state.draft = state.selected = null;
    $('emptyReport').textContent = emptyMessage; showDetail(false);
  }
  $('caseCount').textContent = visible.length === entries.length ? visible.length : visible.length + ' / ' + entries.length;
  const nav = $('cases'); nav.replaceChildren();
  for (const group of new Set(visible.map(e => e.group))) {
    const members = visible.filter(e => e.group === group);
    const section = el('section',null,'case-group'), head = el('h3',categoryLabel(group));
    head.append(el('span',members.length,'count'));
    const list = el('div',null,'case-list');
    for (const e of members) {
      const row = btn('',() => inspectDelivery(e),'case');
      row.title = e.id; row.setAttribute('aria-current',String(active(e)));
      row.append(el('span',e.title,'case-name'));
      const status = state.view === '376' ? e.status : e.stage376;
      const provenance = ['Exp ' + e.run];
      if (e.model) provenance.push(e.model);
      if (status) provenance.push((e.run === '376' ? '' : '376 ') + deliveryLabels[status]);
      if (e.round === 'R2') {
        provenance.push('R2 · '+e.reasoning_effort+' · R1 '+e.r1_result.verdict);
        if (e.r2_attempts.some(a => a.status === 'refused')) provenance.push('R2 astra 拒答（0 路径）');
      } else if (e.model === 'gpt-5.6-sol') provenance.push('首轮 '+deliveryLabels[e.first_attempt.status]);
      row.append(el('span',provenance.join(' · '),'case-id'));
      const meta = el('span',null,'case-meta');
      if (e.actual) meta.append(badge(e.actual,tone(e.actual)));
      if (e.match != null) meta.append(badge(e.match ? '符合预期':'偏差','neutral'));
      else meta.append(badge('未计分','neutral'));
      row.append(meta); list.append(row);
      if (active(e) && e.paths.length) {
        const branches = el('div',null,'case-branches');
        for (const p of e.paths) {
          const b = btn(p.branch,() => {mobilePane('source'); choosePath(p.id);});
          b.title=p.id; b.setAttribute('aria-current',String(p.id === state.selected));
          b.append(' ',badge(p.actual,tone(p.actual))); branches.append(b);
        }
        list.append(branches);
      }
    }
    section.append(head,list); nav.append(section);
  }
};
selectView = function (key) {
  $('emptyReport').textContent = emptyMessage;
  if (key !== '376') return baseSelectView(key);
  state.view=key; state.entries=displayEntries(); state.filter='all'; $('search').value='';
  $('scopeNote').hidden=true;
  renderFilters();
  const entries=state.entries, scored=entries.filter(e => e.match != null), bar=$('overview');
  bar.replaceChildren(el('strong',entries.length+' 个案例'),el('span','符合预期 '+scored.filter(e=>e.match).length+'/'+scored.length+' 个计分案例'));
  for (const key of Object.keys(deliveryLabels).filter(k => entries.some(e => e.status === k))) {
    bar.append(btn(deliveryLabels[key]+' '+entries.filter(e=>e.status===key).length,()=>setFilter(key)));
  }
  const attempts = entries.map(e => e.first_attempt.status);
  bar.append(el('span','首轮拒答 '+attempts.filter(s=>s==='refused').length+' · 首轮截断 '+attempts.filter(s=>s==='truncated').length));
  bar.hidden=false; $('suiteSubtitle').textContent='Exp 376 快照 · 按案例计分';
  inspectDelivery(entries[0]);
};
