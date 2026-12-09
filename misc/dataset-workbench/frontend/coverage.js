'use strict';
const {rows: comparisonRows, columns: frozenColumns, registry: comparisonRegistry, e1_revision: e1,
  groups = [], actaint, trace: traceArms, precision, reviewed_claims = []} = window.COVERAGE;
const trace = traceArms.filter(arm=>arm.show_in_matrix);
const main = document.querySelector('#main');
const params = new URLSearchParams(location.search);
const paper = window.COVERAGE.paper;
const paperTable = paper && (!params.size || params.get('table')==='paper');
const systemTable = params.get('table')==='system' || params.has('detector') || params.has('group') ||
  (e1 && params.get('gt')===e1.row.id) ||
  (!params.has('table') && ['missed','unassigned','uncovered'].includes(params.get('view')));
const rows = systemTable && e1 ? [...comparisonRows, e1.row] : comparisonRows;
const columns = systemTable && e1 ? frozenColumns.map(c=>c.key===e1.column.key?e1.column:c) : frozenColumns;
const registry = systemTable && e1 ? e1.registry : comparisonRegistry;
const esc = value => String(value).replace(/[&<>"']/g, ch => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[ch]));
const url = (type, id) => 'coverage.html?' + new URLSearchParams({[type]:id});
const statuses = {target:'● 目标命中', discovery:'● 补录 GT 命中', other:'◐ 非目标命中', fn:'目标漏报', miss:'— 未命中', outside:'· 目标集外', untested:'未评测'};
function cellStatus(r,c) {
  if (r.hits[c.key]) return r.hits[c.key][0];
  if (r.evaluated && !r.evaluated.includes(c.key)) return 'untested';
  if (c.targets.includes(r.id)) return 'fn';
  return c.cohort ? 'outside' : 'miss';
}
function rowStatus(r) {
  if (Object.keys(r.hits).length) return 'covered';
  return columns.some(c=>c.targets.includes(r.id)) ? 'missed' : 'unassigned';
}
function comparisonStatus(r) {
  const scanner = Object.keys(r.hits).length > 0;
  if (r.actaint.hit) return scanner ? 'both' : 'actaint-only';
  return scanner ? 'scanner-only' : 'neither';
}
const comparisonLabels = {'both':'双方命中', 'scanner-only':'仅 Scanner 命中', 'actaint-only':'仅 ACTaint 命中', 'neither':'双方均未命中'};
const comparisonCounts = Object.fromEntries(Object.keys(comparisonLabels).map(k => [k, comparisonRows.filter(r=>comparisonStatus(r)===k).length]));
const metrics = ['#TP', '#Other_TP', '#FP', '#FN', 'Precision', 'Recall'];
const shortId = row => /^\d+$/.test(row.id) ? '#' + row.id : row.items[0].finding;
const link = (path, label) => '<a href="' + esc(path) + '">' + esc(label) + '</a>';
const gtUrl = r => url('gt',r.id)+(systemTable?'&table=system':'');
const gtLink = r => link(gtUrl(r), shortId(r) + ' · ' + r.items[0].project);
const detectorLink = c => link(url('detector',c.key),c.title);
const groupTitle = g => g.code ? g.code+' '+g.title : g.title;
function fraction(n, d) {
  return d === 0 ? '— (0/0)' : Number((100*n/d).toFixed(2)) + '% (' + n + '/' + d + ')';
}
function values(c) {
  const precision = c.fp === null ? '待核' : fraction(c.tp,c.tp+c.fp);
  const pending = c.alarm_counts?.pending || c.reassessment?.some(item=>item.status==='pending');
  return [c.tp, c.other, c.fp ?? '待核', c.fn, pending ? '暂定 '+precision : precision, fraction(c.targets.length-c.fn,c.targets.length)];
}
const reviewedLabels = {fp:'按本轮评估计 FP', pending:'待裁', existing_gt:'已登记 GT', extra_confirmed:'GT 外确证', registered_tp:'已补录 GT · TP'};
function reviewDetails() {
  const tools = {scanner:'Scanner', ...Object.fromEntries(trace.map(a=>[a.key,'TRACE · '+a.title]))};
  detail('报警复核','<p>同一主张跨工具合并展示，各工具分别计分。补录 GT 按实际命中计入 Precision。</p>'+
    reviewed_claims.map(item=>'<section><h2>'+esc(item.project)+' · '+esc(reviewedLabels[item.status])+'</h2>'+
      '<p>'+esc(item.claim)+'</p><p>'+esc(item.reason)+'</p>'+(item.root?link(url('gt',item.root),'查看该 GT'):'')+'<small>'+esc(item.arms.map(arm=>tools[arm]).join('、'))+'</small></section>').join(''));
}
function overallValues(key) {
  const {tp,fp,pending} = precision[key];
  const estimate = fraction(tp,tp+fp)+(pending ? '<small>暂定</small>' : '');
  return [tp,link('coverage/precision-'+key+'.html',fp),rows.length-tp,pending,estimate,fraction(tp,rows.length)];
}
function precisionDetail(key) {
  const {tp,fp,pending} = precision[key];
  return '<p>归并后有 '+link('coverage/precision-'+key+'.html',fp+' 个独立误报')+'，已裁决 Precision 为 '+
    fraction(tp,tp+fp)+'。'+(pending ? '另有 '+pending+' 组待裁。' : '')+'</p>';
}
function systemHeader() {
  let top = '<th class="axis" scope="col" rowspan="2">指标 / GT</th>', lower = '';
  let colgroups = '<colgroup class="axis-width"><col></colgroup>';
  for (const c of columns) {
    const group = groups.find(g => g.members.includes(c.key));
    const label = detectorLink(c) + '<small>' + esc(c.version) + '</small>';
    if (!group) {
      top += '<th scope="col" rowspan="2">'+label+'</th>';
      colgroups += '<colgroup span="1"></colgroup>';
      continue;
    }
    if (group.members[0] === c.key) {
      const span = group.members.length;
      top += '<th class="family" scope="colgroup" colspan="'+span+'">'+link(url('group',group.key),groupTitle(group))+'</th>';
      colgroups += '<colgroup span="'+span+'"></colgroup>';
    }
    lower += '<th class="subtype" scope="col">'+label+'</th>';
  }
  return colgroups+'<thead><tr>'+top+'</tr><tr>'+lower+'</tr></thead>';
}
function comparisonHeader() {
  return '<colgroup class="axis-width"><col></colgroup><thead><tr><th scope="col" class="axis">指标 / GT</th>'+
    '<th scope="col">'+link(url('table','system'),'Scanner')+'<small>系统整体</small></th>'+
    '<th scope="col">'+link(url('comparison','actaint'),'ACTaint')+'</th>'+
    trace.map(arm=>'<th scope="col">'+link(url('comparison',arm.key),'TRACE · '+arm.title)+'</th>').join('')+'</tr></thead>';
}
function scoreRows(labels, byColumn) {
  return labels.map((name,i)=>'<tr class="score"><th scope="row">'+name+'</th>'+byColumn.map(col=>'<td>'+col[i]+'</td>').join('')+'</tr>').join('');
}
function comparisonCell(index, key, title, hit, item) {
  const label = hit ? '● 命中' : '— 未命中';
  return '<td class="comparison"><button data-row="'+index+'" data-col="'+esc(key)+'" class="state '+(hit?'target':'miss')+'" aria-label="'+esc(item.project+' '+item.finding+'，'+title+'，'+label)+'">'+label+'</button></td>';
}
function comparisonCells(row, i) {
  const item=row.items[0];
  return comparisonCell(i,'scanner','Scanner 整体',Object.keys(row.hits).length>0,item)+
    comparisonCell(i,'actaint','ACTaint',row.actaint.hit,item)+
    trace.map(arm=>comparisonCell(i,arm.key,'TRACE '+arm.title,row.trace[arm.key].hit,item)).join('');
}
function systemCells(row, i) {
  const item=row.items[0];
  return columns.map(c=>{
    const status=cellStatus(row,c);
    return '<td><button data-row="'+i+'" data-col="'+esc(c.key)+'" class="state '+status+'" aria-label="'+esc(item.project+' '+item.finding+'，'+c.title+'，'+statuses[status])+'">'+statuses[status]+'</button></td>';
  }).join('');
}
function tableNav() {
  const supplements=(window.COVERAGE.case_supplements || []).map(s=>
    '<a href="'+esc(s.href)+'">单案补测 · '+esc(s.title)+'</a>').join('');
  const tabs = [...(paper ? [['paper','论文评测']] : []), ['overall','原全库对比'], ['system','全库 Detector 明细']];
  const current = paperTable ? 'paper' : systemTable ? 'system' : 'overall';
  return '<nav class="matrix-nav" aria-label="覆盖表">'+tabs.map(([key,label])=>
    '<a href="'+url('table',key)+'"'+(key===current?' aria-current="page"':'')+'>'+label+'</a>').join('')+supplements+'</nav>';
}
function paperOverview() {
  const metric = value => value ? fraction(...value) : '—';
  function scoreTable(headers, records) {
    const head = headers.map(h=>'<th scope="col">'+h+'</th>').join('');
    const body = records.map(([title,...cells])=>'<tr><th scope="row">'+title+'</th>'+
      cells.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('');
    return '<div class="paper-scores"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>';
  }
  const tools = Object.values(paper.tools).map(t=>[esc(t.title), t.tp, t.fp, t.fn, metric(t.precision), metric(t.recall)]);
  const detectors = Object.values(paper.detectors).map(d=>[esc(d.title),d.targets,d.target_tp,d.discovery_tp,d.other_tp,
    d.fp,d.fn,metric(d.precision),metric(d.recall)]);
  const catalog = new Map([...comparisonRows,...(e1?[e1.row]:[])].map(r=>[r.id,r]));
  function list(hits) {
    return '<ul>'+Object.entries(paper.roots).filter(([,r])=>r.hit_by.includes('scanner')===hits).map(([id,r])=>{
      const entry = catalog.get(id), item = entry.items[0];
      const title = shortId(entry)+' · '+item.project+' · '+(item.title || item.finding);
      const tools = r.hit_by.map(key=>paper.tools[key].title).join('、') || '无';
      return '<li>'+link(url('gt',id)+'&table=system',title)+' · 命中工具 '+esc(tools)+'</li>';
    }).join('')+'</ul>';
  }
  const counts = paper.counts;
  main.innerHTML=tableNav()+'<section class="intro"><div><h1>操作级越权评测</h1><p>Registry '+paper.registry_version+
    ' · '+counts.included_cases+' 个案例 · '+counts.included_findings+' 条 finding · '+paper.count+' 个独立根因</p></div></section>'+
    '<h2>工具对比</h2>'+scoreTable(['工具','TP','FP','FN','Precision','Recall'],tools)+
    '<p>所有工具共用论文根因清单。FP 只计纳入案例上观察到的独立误报。Scanner 有 '+paper.tools.scanner.removed_hit_ids.length+
    ' 个原命中落在论文范围外，ACTaint 有 '+paper.tools.actaint.removed_hit_ids.length+' 个，均单列。Bean 的 Scanner 补测覆盖 E1 入口和 E3 静态筛选。</p>'+
    '<h2>Detector 目标集</h2>'+scoreTable(['Detector','目标数','目标 TP','补录 TP','其他 GT 命中','FP','FN','Precision','目标 Recall'],detectors)+
    '<p>各 Detector 按论文范围内的家族目标计算 Recall。补录 TP 计入 Precision。E1 包含实验 277 命中后归类的 Bean V-1。</p>'+
    '<h2>逐项结果</h2><details><summary>Scanner 未覆盖（'+paper.tools.scanner.fn+'）</summary>'+list(false)+'</details>'+
    '<details><summary>Scanner 已覆盖（'+paper.tools.scanner.tp+'）</summary>'+list(true)+'</details>';
  document.title='操作级越权评测 · Scanner';
}
function overview() {
  const counts = {covered:0, missed:0, unassigned:0};
  rows.forEach(r=>counts[rowStatus(r)]++);
  const count = counts.covered;
  const scores = systemTable ? scoreRows(metrics,columns.map(values)) :
    scoreRows(['命中根因（TP）','独立误报（FP）','未观察到命中的根因','待裁主张','已裁决 Precision','Recall'],
      ['scanner','actaint',...trace.map(arm=>arm.key)].map(overallValues));
  const body = rows.map((r,i) => {
    const f = r.items[0];
    const title = f.title || f.description.split(/[。；\n]/)[0];
    const state = rowStatus(r);
    return '<tr data-coverage="'+state+'" data-index="'+i+'"><th scope="row"><a href="'+esc(gtUrl(r))+'"><small>'+esc(shortId(r)+' · '+f.project+' · '+f.finding)+(systemTable && state==='missed'?' · 已归类漏报':'')+'</small><span class="caption" title="'+esc(title)+'">'+esc(title)+'</span></a></th>'+
      (systemTable ? systemCells(r,i) : comparisonCells(r,i))+'</tr>';
  }).join('');
  const comparisonOptions = Object.entries(comparisonLabels).map(([key,label])=>'<option value="'+key+'">'+label+'（'+comparisonCounts[key]+'）</option>').join('');
  const traceOptions = trace.map(arm=>'<option value="'+esc(arm.key)+'">'+esc(arm.title)+' 命中（'+arm.tp+'）</option>').join('');
  const heading=systemTable?'系统效果详情':'整体对比';
  const description=systemTable ? 'Scanner 选定版 · Registry '+registry+' · '+groups.length+' 组 / '+columns.length+' 个 Detector' :
    'Registry '+registry+' · '+rows.length+' 个独立 GT 根因。各工具分别归并重复报警。Precision = TP / (TP + 独立 FP)，待裁主张另列。点击 FP 数可查看归并依据。';
  const filters=systemTable ?
    '<option value="covered">系统已覆盖（'+count+'）</option><option value="uncovered">全部未覆盖（'+(counts.missed+counts.unassigned)+'）</option><option value="unassigned">未覆盖 · 未归类（'+counts.unassigned+'）</option><option value="missed">未覆盖 · 已归类漏报（'+counts.missed+'）</option>' :
    '<optgroup label="按工具命中"><option value="covered">Scanner 命中（'+count+'）</option><option value="actaint">ACTaint 命中（'+actaint.tp+'）</option>'+traceOptions+'</optgroup><optgroup label="Scanner 与 ACTaint">'+comparisonOptions+'</optgroup>';
  const legend=systemTable?'<div class="legend"><span class="target">● 目标命中</span><span class="discovery">● 补录 GT 命中</span><span class="other">◐ 非目标命中</span><span class="fn">目标漏报</span><span>— 未命中</span><span>· 目标集外</span></div>':'';
  const reviewLink = !systemTable && reviewed_claims.length ? ' '+link(url('view','precision-review'),'查看 '+reviewed_claims.length+' 项报警复核') : '';
  main.innerHTML = tableNav()+'<section class="intro"><div><h1>'+heading+'</h1><p>'+description+reviewLink+'</p></div>'+
    (systemTable?'<div class="total"><strong>'+count+' / '+rows.length+'</strong><span>Scanner 覆盖根因</span></div>':'')+'</section>'+
    '<div class="tools"><label for="filter">查看 GT</label><select id="filter"><option value="all">全部</option>'+filters+'</select><span id="visible" aria-live="polite"></span>'+legend+'</div>'+
    '<div class="scroll '+(systemTable?'system-table':'overall-table')+'" role="region" tabindex="0" aria-label="'+heading+'"><table aria-label="'+heading+'">'+(systemTable?systemHeader():comparisonHeader())+'<tbody>'+scores+body+'</tbody></table></div>';
  const filter = main.querySelector('#filter');
  function show() {
    let visible=0;
    main.querySelectorAll('tr[data-coverage]').forEach(tr=>{
      const state=tr.dataset.coverage;
      const r=rows[Number(tr.dataset.index)];
      const matchesTool = !systemTable && (filter.value===comparisonStatus(r) ||
        (filter.value==='actaint' && r.actaint.hit) || r.trace[filter.value]?.hit);
      tr.hidden=!(filter.value==='all' || filter.value===state || matchesTool || (filter.value==='uncovered' && state!=='covered'));
      if (!tr.hidden) visible++;
    });
    main.querySelector('#visible').textContent='显示 '+visible+' 项';
  }
  filter.value=params.get('view') || 'all';
  if (!filter.value) filter.value='all';
  filter.onchange=()=>{
    const current=new URL(location.href);
    current.searchParams.set('table',systemTable?'system':'overall');
    if (filter.value==='all') current.searchParams.delete('view');
    else current.searchParams.set('view',filter.value);
    history.replaceState(null,'',current);
    show();
  };
  show();
  main.querySelector('table').onclick=e=>{
    const btn=e.target.closest('button[data-row]');
    if (!btn) return;
    const r=rows[Number(btn.dataset.row)];
    if (btn.dataset.col==='scanner') {
      const hits=columns.filter(c=>r.hits[c.key]);
      const evidence=hits.length?'<ul>'+hits.map(c=>'<li>'+detectorLink(c)+' · '+esc(statuses[r.hits[c.key][0]])+'</li>').join('')+'</ul>':'<p>选定版本中没有 Detector 命中此根因。</p>';
      document.querySelector('#cell-body').innerHTML='<h2>Scanner 整体 · '+(hits.length?'命中':'未命中')+'</h2><p>'+gtLink(r)+'</p>'+evidence+link(url('gt',r.id)+'&table=system','查看该 GT 的系统效果详情');
      document.querySelector('#cell').showModal();
      return;
    }
    const arm=trace.find(arm=>arm.key===btn.dataset.col);
    if (arm) {
      document.querySelector('#cell-body').innerHTML='<h2>TRACE '+esc(arm.title)+' · '+(r.trace[arm.key].hit?'命中':'未命中')+'</h2><p>'+gtLink(r)+'</p>'+traceEvidence(r,arm)+link(url('comparison',arm.key),'查看本组结果');
      document.querySelector('#cell').showModal();
      return;
    }
    if (btn.dataset.col==='actaint') {
      document.querySelector('#cell-body').innerHTML='<h2>ACTaint · '+(r.actaint.hit?'命中':'未命中')+'</h2><p>'+gtLink(r)+'</p>'+actaintEvidence(r)+link(url('comparison','actaint'),'查看对照结果');
      document.querySelector('#cell').showModal();
      return;
    }
    const c=columns.find(x=>x.key===btn.dataset.col), hit=r.hits[c.key];
    const reason=hit?.[1] || r.notes?.[c.key] || (cellStatus(r,c)==='untested' ? '本案补测未运行该 Detector。' :
      c.targets.includes(r.id) ? '属于该版冻结目标，尚无匹配此根因的确认裁决，计入 FN。' : '未列入该版冻结目标，已归档的裁决中没有对应该根因的确认。');
    document.querySelector('#cell-body').innerHTML='<h2>'+esc(statuses[cellStatus(r,c)])+'</h2><p>'+gtLink(r)+' · '+detectorLink(c)+'</p><p>'+esc(reason)+'</p>'+link('coverage/'+c.key+'.html','查看冻结实验记录');
    document.querySelector('#cell').showModal();
  };
}
function actaintEvidence(r) {
  return r.actaint.evidence.map(e=>{
    const blocks = e.blocks.length ? ' · '+e.blocks.join('、') : '';
    return '<p><strong>'+esc(e.case+' / '+e.finding)+'</strong><br>'+esc(e.reason)+'<small>实验 11'+esc(blocks)+'</small></p>';
  }).join('');
}
function traceEvidence(r, arm) {
  return r.trace[arm.key].evidence.map(e=>{
    let outcome = e.hit ? e.matches+' 条报警经复核命中该根因。' : e.entry ? '报警定位到入口，复核未确认该根因。' : '没有经复核命中该根因的报警。';
    if (e.coverage==='partial') outcome += '本案例有输入或候选未取得有效判定。';
    return '<p><strong>'+esc(e.case+' / '+e.finding)+'</strong><br>'+esc(outcome)+'</p>';
  }).join('');
}
function traceDetail(arm) {
  const protocol=arm.key==='trace-luna-json' ? '复用原始 Luna 识别回执，兼容裸 JSON 后继续补全和静态分析。' :
    arm.key==='trace-luna' ? '163 份文件输入对应的识别答复均为裸 JSON。作者解析器要求 JSON 围栏，没有候选进入静态分析。' : '使用 GPT-4o 和作者原始解析器。';
  detail('TRACE · '+arm.title,'<p>'+protocol+'</p><p>Registry '+arm.registry+' · '+arm.cases+' 案。命中 '+arm.tp+' / '+rows.length+' 个独立 GT 根因，Recall 为 '+fraction(arm.tp,rows.length)+'。</p><p>逐案展开后有 '+arm.warnings+' 条报警。'+arm.partial+' 案存在运行缺口，均保留在覆盖分母中。</p>'+(arm.show_in_matrix ? precisionDetail(arm.key)+link(url('view',arm.key),'在矩阵中查看本组命中的 GT') : ''));
}
function comparisonDetail() {
  const groups = Object.entries(comparisonLabels).map(([key,label])=>'<li>'+link(url('view',key),label+'（'+comparisonCounts[key]+'）')+'</li>').join('');
  detail('ACTaint 对照','<p>用 Registry '+actaint.registry+' 的 '+actaint.findings+' 条案例级 GT 复核实验 11 在 '+actaint.cases+' 个案例上的冻结报告。按覆盖矩阵合并同根记录后，ACTaint 命中 '+actaint.tp+' 个根因，未命中 '+actaint.fn+' 个，Recall 为 '+fraction(actaint.tp,rows.length)+'。</p>'+precisionDetail('actaint')+'<ul>'+groups+'</ul><p>报告须指出登记 GT 的授权缺口。仅提到同一函数或相似后果，记为未命中。打开矩阵单元格可查看逐案理由和原报告块编号。</p>');
}
function detail(title,content) {
  main.className='detail';
  main.innerHTML=link(url('table',systemTable?'system':'overall'),systemTable?'返回系统效果详情':'返回整体对比')+'<h1>'+esc(title)+'</h1>'+content;
  document.title=title+' · GT 覆盖矩阵';
}
function detector(c) {
  const vals=values(c);
  const group=groups.find(g=>g.members.includes(c.key));
  const list=rows.filter(r=>r.hits[c.key]||c.targets.includes(r.id)).map(r=>'<li>'+gtLink(r)+' <span class="'+cellStatus(r,c)+'">'+esc(statuses[cellStatus(r,c)])+'</span></li>').join('');
  let review='';
  if (c.alarm_counts) {
    const a=c.alarm_counts, total=Object.values(a).reduce((sum,n)=>sum+n,0);
    const exceptionLabels = {FP:'误报', pending:'待定', external:'GT 外确证', discovery:'补录 GT 命中'};
    const exceptions=c.unmatched.map(e=>'<li><strong>'+esc(e.entry)+'</strong> · '+esc(exceptionLabels[e.status])+'。'+esc(e.reason)+'</li>').join('');
    review='<h2>'+total+' 条报警的复核结果</h2><p>'+a.target+' 条目标报警（'+(c.targets.length-c.fn)+' 个根因），'+(a.discovery?a.discovery+' 条补录 GT 命中，':'')+a.Other_TP+' 条非目标命中，'+a.FP+' 条误报，'+(a.external?a.external+' 条 GT 外确证，':'')+a.pending+' 条待定。'+(a.pending?'待定报警暂不计入 Precision。':'')+'</p><ul>'+exceptions+'</ul>';
  } else if (c.reassessment) {
    review='<h2>本轮复核</h2><ul>'+c.reassessment.map(item=>'<li>'+esc(item.entry)+' · '+esc(reviewedLabels[item.status])+'。'+esc(item.reason)+'</li>').join('')+'</ul>';
  }
  const groupInfo = group ? '<p>'+link(url('group',group.key),groupTitle(group))+(c.cohort?' · '+esc(c.cohort):'')+'</p>' : '';
  const cohortRegistry = e1 && c.key===e1.column.key ? e1.registry : comparisonRegistry;
  detail(c.title,groupInfo+'<p>'+esc(c.question)+'</p><p>选定版本 '+esc(c.version)+' · Registry '+cohortRegistry+'</p><dl>'+metrics.map((m,i)=>'<div><dt>'+m+'</dt><dd>'+vals[i]+'</dd></div>').join('')+'</dl>'+
    '<p>目标命中按根因去重。'+(c.other-(c.external_other||0))+' 个已登记非目标命中计入总覆盖。Precision = TP / (TP + FP)，Recall 按该版目标集计算。</p><p>'+esc(c.note)+'</p>'+
    (c.fp===null?'<p>现有裁决未给出完整的独立误报根因计数，主表 FP 和 Precision 待核。</p>':'')+
    review+link('coverage/'+c.key+'.html','查看冻结实验记录')+'<h2>目标与额外命中</h2><ul>'+list+'</ul>');
}
function finding(r) {
  const missed=columns.filter(c=>cellStatus(r,c)==='fn');
  detail(shortId(r)+' · '+r.items[0].project,r.items.map(f=>'<article><h2>'+esc(f.project+' · '+f.finding)+'</h2><p>'+esc(f.description)+'</p>'+link('cases/'+encodeURIComponent(f.case)+'.html','查看完整案例')+(f.original_report?' · '+link(f.original_report,'原始审计报告'):'')+'</article>').join('')+
    (systemTable?'':'<h2>ACTaint 对照</h2><details><summary>'+(r.actaint.hit?'命中':'未命中')+'</summary>'+actaintEvidence(r)+'</details>'+
    '<h2>TRACE 对照</h2>'+trace.map(arm=>'<details><summary>'+esc(arm.title)+' · '+(r.trace[arm.key].hit?'命中':'未命中')+'</summary>'+traceEvidence(r,arm)+'</details>').join(''))+
    '<h2>已确认的 Detector</h2>'+ (columns.filter(c=>r.hits[c.key]).map(c=>'<details><summary>'+detectorLink(c)+' · '+statuses[r.hits[c.key][0]]+'</summary><p>'+esc(r.hits[c.key][1])+'</p></details>').join('') || '<p>暂无命中记录。</p>')+
    (missed.length ? '<h2>目标漏报</h2><ul>'+missed.map(c=>'<li>'+detectorLink(c)+(r.notes?.[c.key]?' · '+esc(r.notes[c.key]):'')+'</li>').join('')+'</ul>' : ''));
}
const c=columns.find(x=>x.key===params.get('detector'));
const r=rows.find(x=>x.id===params.get('gt'));
const groupKey=params.get('group');
const group=groups.find(g=>g.key===groupKey||g.aliases?.includes(groupKey));
const traceArm=traceArms.find(arm=>arm.key===params.get('comparison') || (!arm.show_in_matrix && arm.key===params.get('view')));
if (paperTable) paperOverview();
else if (params.get('view') === 'precision-review') reviewDetails();
else if (params.get('comparison') === 'actaint') comparisonDetail();
else if (traceArm) traceDetail(traceArm);
else if (c) detector(c);
else if (r) finding(r);
else if (group) {
  const children=columns.filter(c=>group.members.includes(c.key));
  const hits=new Set(rows.filter(r=>children.some(c=>r.hits[c.key]?.[0]==='target')).map(r=>r.id));
  const targets=new Set(children.flatMap(c=>c.targets));
  const list = children.map(c=>{
    const falsePositives = c.fp === null ? '误报待核' : c.fp+' 个已核误报';
    const pending = c.alarm_counts ? '，'+c.alarm_counts.pending+' 条待裁报警' : '';
    return '<li>'+detectorLink(c)+' · '+(c.targets.length-c.fn)+'/'+c.targets.length+' 个目标根因，'+(c.discoveries?c.discoveries+' 个补录 GT 命中，':'')+falsePositives+pending+
      ' · '+link('coverage/'+c.key+'.html','冻结实验记录')+'</li>';
  }).join('');
  detail(groupTitle(group),'<p>'+esc(group.note)+'</p><h2>目标根因 '+hits.size+' / '+targets.size+'</h2><ul>'+list+'</ul>');
}
else overview();
document.querySelector('#close').onclick=()=>document.querySelector('#cell').close();
