"""Explicitly adopt already independent C01 proofs for seven equivalent C02 claims."""
from collections import Counter
from datetime import datetime, timezone
import copy, hashlib, json, re
from pathlib import Path
CLOSE=Path(__file__).resolve().parents[2];REPO=CLOSE.parents[3]
SUP=CLOSE.parent/'20261023T005540Z-validation-supplement'
OLD=CLOSE.parent/'20261022T143552Z-paired-pilot'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def HS(s):return hashlib.sha256(s.encode()).hexdigest()
def R(p):return json.loads(p.read_text())
def origin(i):
 p=next((OLD/'inputs'/i).glob('origin-v7*.json'));o=R(p)
 assert H(OLD/'inputs'/i/'source.txt')==o['prompt_sha256']
 fm={f['neutral_file']:f for f in o['source_files']}
 for f in fm.values():assert H(REPO/f['source_path'])==f['sha256']
 return p,fm
def func(text,name,kind='function'):
 m=re.search(r'\b'+kind+r'\s+'+re.escape(name)+r'\s*\(',text);assert m
 start=text.index('{',m.start());depth=1;end=start+1
 while depth:
  depth+=(text[end]=='{')-(text[end]=='}');end+=1
 return text[m.start():end],text[:m.start()].count('\n')+1,text[:end].count('\n')+1
prior_path=SUP/'evaluation/reviews/val-supp-c-wave01.second-review.root.v1.json'
prior=R(prior_path);prs={r['root_cause_group']:r for r in prior['reviews'] if r['verdict']=='confirmed_true'}
first_path=SUP/'evaluation/reviews/val-supp-c-wave02.candidate-review.v1.json'
first=R(first_path);frs={r['candidate_id']:r for r in first['reviews']}
decisions=R(SUP/'evaluation/reviews/val-supp-c-wave02.candidate-decisions.v1.json')
selected=[r for r in decisions if r['new_non_GT_true_first_review'] and not r['root_cause_group'].startswith('revert-')]
assert len(selected)==7
reference_input='input-79ada400f758b98255e8'
rp,rfm=origin(reference_input);cp,cfm=origin('input-7e38dbf1b54a40dff13f')
functions={
 'unit_002.sol':['maxTotalRewards','maxProtocolReward','start','_calculateRewards','withdrawRemainingTokens','receiptRedeemers','protocolFee','withdrawFee'],
 'unit_003.sol':['claim','withdrawRemainingTokens'],
 'unit_004.sol':['mintReceipt','getNumberMinted','recoverSigner']}
equivalence=[]
for nf,names in functions.items():
 a=(REPO/rfm[nf]['source_path']).read_text();b=(REPO/cfm[nf]['source_path']).read_text()
 for name in names:
  x,xa,xb=func(a,name);y,ya,yb=func(b,name)
  assert x==y
  equivalence.append(dict(neutral_file=nf,function=name,literal_function_sha256=HS(x),identical_literal_function=True,
   reference=dict(input_id=reference_input,path=rfm[nf]['source_path'],sha256=rfm[nf]['sha256'],line=xa,end_line=xb),
   candidate_version=dict(input_id='input-7e38dbf1b54a40dff13f',path=cfm[nf]['source_path'],sha256=cfm[nf]['sha256'],line=ya,end_line=yb)))
for name in ['onlyAdminWithdrawAfterEnd','onlyStarted','onlyQuestActive']:
 nf='unit_003.sol';a=(REPO/rfm[nf]['source_path']).read_text();b=(REPO/cfm[nf]['source_path']).read_text()
 x,xa,xb=func(a,name,'modifier');y,ya,yb=func(b,name,'modifier');assert x==y
 equivalence.append(dict(neutral_file=nf,modifier=name,literal_function_sha256=HS(x),identical_literal_function=True,
  reference=dict(input_id=reference_input,path=rfm[nf]['source_path'],sha256=rfm[nf]['sha256'],line=xa,end_line=xb),
  candidate_version=dict(input_id='input-7e38dbf1b54a40dff13f',path=cfm[nf]['source_path'],sha256=cfm[nf]['sha256'],line=ya,end_line=yb)))
assert 'Every receipt minted should still be able to claim rewards (and cannot be withdrawn).' in (REPO/rfm['unit_002.sol']['source_path']).read_text()
assert 'Every receipt minted should still be able to claim rewards (and cannot be withdrawn).' in (REPO/cfm['unit_002.sol']['source_path']).read_text()
rows=[]
for current in selected:
 root=current['root_cause_group'];old=prs[root];fr=frs[current['candidate_id']];op,fm=origin(current['input_id'])
 if root.startswith('reaper-'):
  assert current['input_id']=='input-8b16e0277e0c383ed7a1'
  ev=[]
  for e in old['source_evidence']:
   f=fm[e['file']];assert f['sha256']==e['source_file_sha256']
   ev.append(copy.deepcopy(e))
  proof='同一中性输入、受影响文件完整SHA256相同；source-first与root独立二审原报均为cap check后assets改变的同一路线。'
  checks=[]
 else:
  assert current['input_id'] in {reference_input,'input-7e38dbf1b54a40dff13f'}
  ev=[];checks=[]
  for x in equivalence:
   e=x['reference'] if current['input_id']==reference_input else x['candidate_version']
   ev.append(dict(file=x['neutral_file'],line_start=e['line'],line_end=e['end_line'],source_path=e['path'],source_file_sha256=e['sha256'],
    conclusion='与先前独立二审版本的关键function/modifier逐字节完全相同：'+x.get('function',x.get('modifier',''))))
   checks.append(dict(neutral_file=x['neutral_file'],function=x.get('function'),modifier=x.get('modifier'),literal_function_sha256=x['literal_function_sha256']))
  proof=('同一输入完整相关文件字节相同。' if current['input_id']==reference_input else '完整文件有差异，不能冒称整版本相同；13个关键function和3个modifier的精确源码逐字节相同，实际行号重新绑定。')
  proof+=' 合法current-signer factory mintReceipt路线保留，不借用该版本独立onlyMinter漏洞。constructor/immutable与initializer差异不改变已正确配置状态下上述已核验settlement/fee/claim/issuance逻辑。'
 rows.append(dict(candidate_id=current['candidate_id'],request_id=current['request_id'],finding_id=current['finding_id'],
  input_id=current['input_id'],root_cause_group=root,verdict='confirmed_true',source_first_verdict='confirmed_true',
  rationale='显式采用已独立二审且在本候选精确/等价源码上仍有效的证明。'+proof+' '+old['rationale'],
  required_preconditions=copy.deepcopy(old['preconditions']),source_evidence=ev,
  prior_independent_second_review=dict(path=str(prior_path.relative_to(REPO)),sha256=H(prior_path),candidate_id=old['candidate_id'],reviewer=old['reviewer']),
  source_first_reference=dict(path=str(first_path.relative_to(REPO)),sha256=H(first_path),candidate_id=current['candidate_id']),
  equivalence_scope=proof,equivalence_checks=checks,
  reviewer='formal_models assistant proof-equivalence binding; independent truth proof by assistant/root before this binding, no extra independent vote claimed',
  reviewer_independence='Root prior second reviewer is independent from formal_models C01/C02 first reviewer. This artifact binds prior judgment explicitly; it does not manufacture a second independent review by the first reviewer.',
  no_human_or_EVM_review=True,GT_absence_used_as_false_evidence=False))
out=CLOSE/'evaluation/reviews/val-supp-c-wave02.prior-second-review-bindings.formal-models.v1.json'
result=dict(schema_version='c-wave02.prior-second-review-bindings.v1',created_at=datetime.now(timezone.utc).isoformat(),
 model_or_network_invoked=False,source_or_raw_modified=False,parent_files_modified=False,
 summary=dict(candidates=len(rows),distinct_roots=len({r['root_cause_group'] for r in rows}),verdicts=dict(Counter(r['verdict'] for r in rows))),
 critical_function_equivalence=equivalence,
 full_version_differences='Rabbit snapshots also change Quest constructor/immutable vs initializer setup, factory createQuest machinery and roles; token onlyMinter changes. These are preserved, not dismissed globally. All claimed critical downstream functions/modifiers above are literally identical, and the proof explicitly assumes valid initial configuration/current-signer issuance in both versions.',
 shadow_lock_disagreement='Not included or upgraded. Prior C01 first T/root U remains U because independent no-shortening policy is absent.',reviews=rows)
with out.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(str(out.relative_to(REPO)),H(out),result['summary'])
