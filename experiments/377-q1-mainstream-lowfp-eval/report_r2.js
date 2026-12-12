// The reviewed endpoint accepts only the ID of an archived original.
const priorApi377 = api;
api = function(path, options) {
  if (path.startsWith('/api/analyze') && options?.body && !state.forceTrial) {
    const input = JSON.parse(options.body);
    const row = state.rowMap?.get(input.case_id);
    if (row?.case_id?.startsWith('r2_m') &&
        JSON.stringify(input) === JSON.stringify({...row.case, disabled_fact_indices:[], disabled_constraint_indices:[]})) {
      return priorApi377('/api/r2-original/' + encodeURIComponent(row.case_id), {signal:options.signal});
    }
  }
  return priorApi377(path,options);
};
const priorRender377 = renderResult;
renderResult = function(data, input) {
  priorRender377(data,input);
  $('review377')?.remove();
  const path = currentPath();
  if (!path?.use_review) return;
  const panel = document.createElement('details');
  panel.id = 'review377';
  panel.className = 'fold';
  panel.style.overflowWrap = 'anywhere';
  const n = path.use_review.length;
  panel.append(el('summary', data.reviewed_original
    ? (n ? '独立源码核验 · '+n+' 项回执' : '原件未提交委托回执')
    : '交互试算 · 原件核验仅供对照'));
  for (const r of path.use_review) {
    panel.append(el('strong',r.proof+' · '+(r.decision === 'verified' ? '已核验' : '拒认')),
      el('p',r.asset+' → '+r.target+' · '+r.version), el('p',r.grant_and_check+' '+r.version_evidence),
      el('p',[...r.grant_refs,...r.check_refs,...r.target_refs].join(' · '),'caption'));
  }
  $('sourceDetails').after(panel);
};
const priorLoad377 = loadCase;
loadCase = function(data,id) { $('review377')?.remove(); return priorLoad377(data,id); };
const priorBoot377 = boot;
boot = async function() {
  await priorBoot377();
  const oldOption = $('reportView').querySelector('option[value="377"]');
  if (oldOption) oldOption.textContent = oldOption.textContent.replace('377 快照','377 R1 快照');
};
