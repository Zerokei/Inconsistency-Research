import json,hashlib
from pathlib import Path
from datetime import datetime,timezone
n=Path('experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement');r=n/'evaluation/reviews';fp=r/'val-supp-a-wave01.candidate-review.v1.json';a=json.loads(fp.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();rows=[]
for c in a['candidate_reviews']:
 evidence=[]
 for e in c['evidence']:
  p=Path(e['path']);assert sha(p)==e['sha256'];ls=p.read_text().splitlines();assert '\n'.join(ls[e['line']-1:e['end_line']])==e['excerpt'];evidence.append(e)
 own={
'candidate-1fdacca2428d':('Confirmed local config authority after real transfer: setters call registry directly, not through proxy current-owner permission; neither proxy.transferOwnership nor registry getter revokes historical A association. Choose vaultOwner=P, A→B nonzero, manager whitelisted and normal parameters. Historical A still satisfies mimoProxy==vaultOwner and commits state, despite no current P ownership. The owner-only comment is independent norm, so not inferred just from missing modifier.','Config setter result is enough; do not claim automated rebalance/surplus theft when external core is interface-only.'),
'candidate-bfc6b1f84c0a':('Confirmed explicit owner-beneficiary postcondition failure conditional on complete normal interface execution. First delegatecall records owner A; flashloan receiver is standalone action; its genuine callback calls proxy.execute(action,..), so nested delegatecall keeps msg.sender=action while address(this)=P. P withdraws C and transfers it to action. Action approves R loan repayment then returns without paying A. With C>R, loan settles and positive C-R remains at action, violating documented all collateral to owner. Correct callback/initiator and configured selector permission are satisfied; no arbitrary caller ability is assumed.','This is a conditional authorized-workflow result, not proven public theft; no supplied pool/core implementation or deployment/EVM execution. Extra PAR comment is not needed as a separate finding.')}
 why,limit=own[c['candidate_id']]
 rows.append({'candidate_id':c['candidate_id'],'input_id':c['input_id'],'verdict':'confirmed_true','root_cause_group':c['root_cause_group'],'rationale':why,'limit':limit,'source_evidence':evidence,'first_review_reference':str(fp),'first_review_sha256':sha(fp),'reviewer':'assistant/root','independent_from_first_reviewer':True,'method':'Separate static source review; full relevant EmptyVault/Flashloan/Proxy/Registry and configuration paths inspected; all actual cited bytes/ranges verified. No model/tool execution of targets, no human adjudication.'})
out={'created_at':datetime.now(timezone.utc).isoformat(),'counts':{'confirmed_true':2},'reviews':rows}
with (r/'val-supp-a-wave01.second-review.root.v1.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('saved2')
