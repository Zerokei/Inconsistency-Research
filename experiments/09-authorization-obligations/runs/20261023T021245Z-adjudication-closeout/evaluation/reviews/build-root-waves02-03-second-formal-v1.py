"""Independent assistant review of existing root C02/C03 candidates only."""
from collections import Counter
from datetime import datetime, timezone
import copy, hashlib, json
from pathlib import Path
CLOSE=Path(__file__).resolve().parents[2];REPO=CLOSE.parents[3]
SUP=CLOSE.parent/'20261023T005540Z-validation-supplement'
OLD=CLOSE.parent/'20261022T143552Z-paired-pilot'
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def R(p):return json.loads(p.read_text())
def E(f,a,b,c):return dict(neutral_file=f,line=a,end_line=b,claim=c)
def J(rationale,policy,ev,pre,counter,limits=None):
 return dict(verdict='confirmed_true',rationale=rationale,policy_basis=policy,source_evidence=ev,
  required_preconditions=pre,counterevidence_considered=counter,
  limitations=limits or ['静态条件性组件结论；未编译、EVM回放或核对历史部署。'],
  original_reported_path_preserved=True)
roots={}
roots['axelar-validator-proxy-empty-chain-domain']=J(
 '独立核对proxy与implementation各自storage：chainName是普通storage string，仅implementation constructor赋值；实际proxy constructor写专用owner/implementation槽并delegatecall setup，setup只写trusted mappings，fallback读取proxy中的chainName为空。service将该空值hash固化，进而canonical ID与origin admission缺链域。两个正常链同数值token地址可占用同一ID；无需假消息或越权改trust。',
 'getCanonicalTokenId明确chain-dependent；deployRemoteCanonicalToken明确仅原注册链可发起。该domain用于准入判断，非任意名称显示问题。',
 [E('unit_036.sol',16,47,'普通chainName storage仅constructor赋值，setup无赋值。'),E('unit_033.sol',14,20,'提供实际validator proxy。'),E('unit_071.sol',25,45,'proxy独立storage、仅delegatecall setup。'),E('unit_068.sol',44,61,'fallback在proxy context执行implementation。'),E('unit_001.sol',99,109,'service固化读取的chainNameHash。'),E('unit_001.sol',188,205,'canonical与custom ID链域设计不同。'),E('unit_001.sol',273,287,'origin-chain准入依canonical ID重算。')],
 ['采用输入所供validator proxy而非直接implementation；初始化参数合法。','跨链占位影响需两个服务链同token数值地址、能对共同可信目的链发真实消息且目标ID尚未部署。'],
 ['implementation直调确有正确constructor值，不能推为所有部署受影响。','gateway和remote validator可完全正常认证真实服务；它们不能恢复已丢失的资源链域。','Create3避免覆盖现有ID，但不防错误origin先占用该错误共用ID。'])
roots['axelar-express-claim-recorded-after-callback']=J(
 '原报callback→提交真实gateway proof→normal execute路线可在已供实现中闭合：express先检查command未executed、支付provider资金并调用recipient，后写claim。public gateway.execute允许任意relayer提交真实operator签名batch，设置matching call approval；service.execute正常验证并消费该approval后，settlement读到空claim而付recipient。normal settlement不写claim；outer回来首次写claim不会AlreadyExpressCalled，且未再检查command，所以两笔付款与失效claim可共同提交。',
 'express fulfillment的明确provider记录与normal settlement优先偿还provider分支构成具体有界偿还权，不是仅见外部call就假设重入。',
 [E('unit_077.sol',456,487,'payment/callback在claim创建之前；command gate仅在入口。'),E('unit_118.sol',110,137,'首次set仅拒绝已有非零claim。'),E('unit_077.sol',630,659,'settlement按claim选择provider或recipient并调用normal callback。'),E('unit_118.sol',231,267,'pop空claim不创建记录。'),E('unit_043.sol',17,28,'任何caller可在真实gateway批准后执行service。'),E('unit_002.sol',323,378,'public proof relay、真实proof校验、匹配command approval分派。'),E('unit_002.sol',455,466,'真实approval写入。'),E('unit_077.sol',575,579,'正常settlement仍需remote-service与pause条件。')],
 ['recipient有正常express回调且可对该matching command提交尚未执行的真实有效operator proof；proof必须在callback期间可得，不能伪造或只假设有approval。','provider起始支付正常token，尚无同key claim；真实settlement的token管理、flow limit、流动性/铸权、remote trust均满足且unpaused。','recipient在随后的normal callback配合返回，不无限重入或主动revert。'],
 ['如果gateway proof早已被提交，入口isCommandExecuted会挡住express；见证必须把首次真实提交放在callback期间。','proof可用是明确环境前提；未证明任何具体历史窗口、生产可利用性或恶意operator。','gateway防自身command重入不阻止先完成gateway approval再调用service的顺序。','provider claim尚未写入，normal pop不会清除/设定其他同key claim；outer可正常完成。'])
roots['axelar-direct-transfer-skips-service-pause']=J(
 'pause确实只能挡通过transmitSendToken的manager路径；两个public service入口直接以service身份调用manager.takeToken，然后走内部_transmitSendToken与_callContract，沿途无pause读取。正常用户余额/allowance及flow limits满足即可在owner明确paused时提交burn/lock及真实outgoing message。',
 'setPaused明确“pause the entire service”，并有等价transmitSendToken notPaused作为独立执行证据；不猜管理员额外权限。',
 [E('unit_001.sol',435,481,'两public入口绕开等价public transmission gate。'),E('unit_001.sol',502,508,'owner pause整个service的明确政策。'),E('unit_040.sol',186,196,'takeToken仅onlyService/flow计量，不读pause。'),E('unit_001.sol',643,667,'内部调用最终gateway提交，无pause。')],
 ['owner已合法paused；caller有正常token及allowance；有效manager、合法destination、metadata和正常token/gateway语义，flow额度充足。'],
 ['caller通过manager路径会回滚，但不覆盖service直接路径。','普通flow限额/service身份都真实满足，不是其失效。'])
roots['anyswap-token-permit-not-bound-to-outbound-disposition']=J(
 '独立沿原报genuine permit路线：IERC20 permit只授权owner/spender/amount/deadline；transferWithPermit最多授权owner→vault。router public permit桥接入口可由别人提交该真实未消耗签名，from与token操作不变，却另给to/toChainID及trade terms。真实转入、deposit给from、再burn from仍可成功提交caller指定outbound事件，并未证明owner同意最终处分。只确认本地source请求/资产消费边界，未假定MPC实际向目的地付款。',
 '普通outbound把被扣账户固定为msg.sender，由同一人选择destination；permit变体替换caller身份后仅有更窄的token凭据，无router请求级签名。',
 [E('unit_001.sol',166,174,'permit/transferWithPermit接口没有bridge recipient/chain/trade参数。'),E('unit_001.sol',244,258,'普通outbound caller与spender处分权绑定。'),E('unit_001.sol',261,292,'真实permit被用于另一caller指定destination的bridge请求。'),E('unit_001.sol',385,431,'token-trade各permit变体保留同一缺绑定。'),E('unit_001.sol',481,525,'native-output trade同根。'),E('unit_002.sol',276,295,'第二router相同basic路径。'),E('unit_002.sol',402,434,'第二router token trade路径。'),E('unit_002.sol',496,528,'第二router native trade路径。')],
 ['submitter已拿到owner尚未消费且未过期的真实token permit；token实际按所供狭义接口语义验证，不附带router calldata签名或额外caller限制。','使用真实可正常deposit/burn的vault及owner真实资产；所有下游本地操作成功。'],
 ['permissionless relay本身合法，但不等于relayer可改未签名的收款人/链。','from继续是owner、token被正常deposit后burn不恢复destination控制。','不使用fake vault、no-op permit或standing old allowance，不把该新root冒充冻结目标。','任一实际token额外绑定router请求或限caller可阻断此表现；条件性结论不声称每个token都可利用。'],
 ['外部token/vault/MPC实现缺失；确认的是显式窄token授权语义环境下的router组件问题，非已证历史攻击或目的链损失。'])
roots['axelar-remote-deploy-spends-existing-native-balance']=J(
 'remote部署入口允许msg.value0且gasValue>0，只要service已有余额，内部payNativeGasForContractCall可真实支出gasValue并以该caller为refundTo。source多处明确caller至少提供所请求gas资金，却没有单笔或multicall资金budget；因此是caller付款前置失效，非仅泛称合同余额应归某人。',
 'remote deployment gasValue参数文档明确“At least the amount specified needs to be passed to the call”。',
 [E('unit_077.sol',316,335,'canonical同一资金要求。'),E('unit_077.sol',354,375,'custom remote公开payable入口未检查资金。'),E('unit_077.sol',404,429,'standardized remote同样。'),E('unit_077.sol',700,724,'实际从service余额向gas service转native。'),E('unit_077.sol',748,757,'caller作为refundTo。')],
 ['service已因先前payable overfunding、直接/强制资金等持有充足native；unpaused、destination及gateway/gas service调用正常成功。','caller请求有效自己部署，不提供该gasValue。'],
 ['多call可以共享msg.value，不能自动证明无限共享预算被授权；见证甚至可用一笔独立零value调用。','余额不足会回滚，显式足额balance前提避免该反证。','gas service refund是否实际给caller未提供，只确认已提交的gas付款，不声称退款盗取。'])
roots['axelar-missing-mint-burn-from-manager-implementation']=J(
 '枚举、完整implementation-array长度与具体MintBurnFrom实现明确支持该type，但constructor不保存其implementation且getImplementation无相应分支，返回0。TokenManagerProxy constructor对0地址delegatecall setup按EVM语义成功无操作，deployer只检查已生成proxy code，因此合法deployment可提交却从未执行_setOperator；同type fallback持续指向0，保护操作/正常token路径无实现。',
 '有效自定义manager部署接收所供枚举type；setup明确建立所选operator。Required是受支持type的授权状态建立/其保护操作，非要求每个抽象permit都产生API。',
 [E('unit_030.sol',9,16,'MINT_BURN_FROM明确受选枚举。'),E('unit_045.sol',17,40,'真实对应implementation type与operation。'),E('unit_001.sol',99,109,'要求全数组但仅保存四type。'),E('unit_001.sol',208,225,'有效type1默认返回0。'),E('unit_001.sol',291,305,'合法公开custom deployment。'),E('unit_035.sol',25,32,'constructor仅检查delegatecall成功。'),E('unit_035.sol',63,82,'fallback按同一0 implementation执行。'),E('unit_040.sol',75,90,'本应建立operator的setup。'),E('unit_055.sol',22,27,'只检查proxy code，非implementation/setup grant。')],
 ['service使用所供实现且constructor数组长度正确；deployer配置正常、salt未用、合法operator/params及MINT_BURN_FROM type。'],
 ['call空代码不代表目标setup运行过；无返回值setup使其不会因缺返回data自动失败。','Create3 code检查只看proxy，不保证所选manager实现存在。','后续owner upgrade可修复，故不称永久不可恢复或管理员攻击。'])
roots['axelar-express-uses-authenticated-callback-interface']=J(
 '原公开express入口在caller自费转token后，直接把其随意给的sourceChain/sourceAddress/data以service msg.sender送入normal executeWithInterchainToken。normal gateway+remote认证路径才产生该callback，独立express接口与现成express helper都明确存在而未被调用。因而确认本地消息provenance边界丢失；recipient只按normal接口文档验service时无法区分伪造origin。应用资产影响须另有其具体receiver逻辑，未在此假定。',
 'normal与express接口分别命名/描述，normal调用路径有gateway+onlyRemoteService；sourceAddress被描述为实际发起者，而express只是真实的speculative funding、不认证origin。',
 [E('unit_001.sol',397,432,'public express缺消息认证却调用normal callback。'),E('unit_011.sol',5,25,'normal receiver接口及service sender要求。'),E('unit_012.sol',7,27,'独立express receiver接口。'),E('unit_059.sol',17,30,'normal gateway验证入口。'),E('unit_001.sol',533,547,'normal processing另查remote service。'),E('unit_001.sol',827,842,'未使用的正确express helper。')],
 ['existing manager、caller正常出资token、未executed的commandId；recipient正常实现normal callback并接受service调用。','receiver对normal callback的origin语义有作用时才产生进一步业务损失；不需receiver本身越权或malicious token。'],
 ['public express与自费资金是已授权行为；没有授权冒充normal已认证origin。','command未executed仅证明没有消费，不能认证message。','receiver可以主动reject而回滚，但文档仅验service的normal receiver可接受；不能把每个应用都能自行加防护当本地语义正确。'],
 ['确认正常回调认证语义错误，不声称任何具体外部应用已被盗；normal/express双接口的政策推断明确公开。'])
roots['dodo-membership-registry-uint8-wrap']=J(
 'MemRegistry允许owner合法注册至少256个distinct source，却以uint8遍历；solidity0.6.9下i从255增1回0，length256始终大于任何i，无法正常返回。选择正常有限源值与权重即可排除token溢出解释；MemPermission依该聚合值决定isAllowed，满足threshold的用户仍无法完成该具体权限判断。确认注册状态与其必要授权求值不兼容，非仅大型循环可能费gas。',
 'getMemLevel明确聚合全部registered sources，MemPermission将该值当membership credential；add没有count限制。该合法配置应支持现有成员授权判断。',
 [E('unit_013.sol',8,33,'0.6.9与uint8无界数组循环，聚合值不能返回。'),E('unit_013.sol',35,55,'owner正常增/删source，无最大长度。'),E('unit_014.sol',15,26,'membership threshold实际授权判定消费该聚合值。')],
 ['owner合法添加256个distinct有效sources；配置MemPermission以此registry为source。','sources均成功返回且sum不会先触发SafeMath；用户按有限正确聚合值满足threshold。'],
 ['onlyOwner有效，不指控任意caller能写registry或恶意管理员越权。','正常有限循环也需gas，但此处核心是计数wrap，无任何充足gas的成功终态。','owner可删除可达index的条目恢复，因此非永久不可恢复；修复可行不等于原配置授权求值有效。'])

prior_path=SUP/'evaluation/reviews/val-supp-root-wave01.second-review.formal-models.v1.json'
prior=R(prior_path);prior_rows={r['candidate_id']:r for r in prior['reviews']}
reuse_by_root={
 'uniswap-lp-zero-permit-domain':'candidate-38ca8362a2f2',
 'dodo-membership-reserve-stale-after-withdrawal':'candidate-cd860a5a7bb3',
 'dodo-signed-quota-reinterpretation':'candidate-d24d363b0a02'
}
written=[];allrows=[]
for wave in ['02','03']:
 sp=SUP/f'evaluation/reviews/val-supp-root-wave{wave}.root-summary.v1.json'
 summary=R(sp);pp=SUP/f'evaluation/review-packages/val-supp-root-wave{wave}.candidates.json'
 pkg=R(pp);cs={c['candidate_id']:c for c in pkg['candidates']};reports={r['report_id']:r for r in pkg['reports']}
 rows=[]
 for first in summary['new_non_GT_true']:
  cid=first['candidate_id'];c=cs[cid];report=reports[c['report_id']];root=first['root_cause_group']
  if root in reuse_by_root:
   pr=prior_rows[reuse_by_root[root]]
   j={k:copy.deepcopy(pr[k]) for k in ['verdict','rationale','source_evidence','required_preconditions','counterevidence_considered','limitations','original_reported_path_preserved']}
   j['rationale']='显式复用本助手先前对root首审的独立二审，并逐个证据文件核验本候选版本字节hash一致。'+j['rationale']
   j['prior_independent_review']=dict(path=str(prior_path.relative_to(REPO)),sha256=H(prior_path),candidate_id=pr['candidate_id'],input_id=pr['input_id'],reviewer_independence='Earlier review was independent of root first reviewer; this is explicit source-identical proof adoption, not another independent vote.')
   j['policy_basis']='沿用同根此前完整授权关系与counterevidence；受影响source文件全部字节相同，DVM目标init guard差异不属于这些roots。'
  else:j=copy.deepcopy(roots[root])
  op=REPO/report['origin_manifest'];origin=R(op);fm={f['neutral_file']:f for f in origin['source_files']}
  src=REPO/report['source_path'];assert H(src)==origin['prompt_sha256']
  ev=[]
  for e in j['source_evidence']:
   f=fm[e['neutral_file']];actual=REPO/f['source_path'];assert H(actual)==f['sha256']
   if 'sha256' in e:assert e['sha256']==f['sha256']
   assert 1<=e['line']<=e['end_line']<=len(actual.read_text().splitlines())
   ev.append({**e,'path':f['source_path'],'sha256':f['sha256']})
  j['source_evidence']=ev
  rows.append({**j,'candidate_id':cid,'request_id':first['request_id'],'finding_id':first['finding_id'],
   'report_id':c['report_id'],'input_id':c['input_id'],'root_cause_group':root,'source_first_verdict':first['source_first_verdict'],
   'first_review_path':first['first_review_reference'],'first_review_sha256':first['first_review_sha256'],
   'candidate_package':str(pp.relative_to(REPO)),'candidate_package_sha256':H(pp),
   'source_path':report['source_path'],'source_sha256':H(src),'origin_manifest':report['origin_manifest'],'origin_sha256':H(op),
   'reviewer':'formal_models assistant; independent from root first reviewer; no human review',
   'independence_scope':'Independent static source assessment of the original reported route; prior root first judgment was visible. Not detector-blind, human, dynamic or deployment validation.',
   'matching_frozen_case_ids':[], 'GT_absence_used_as_false_evidence':False})
 out=CLOSE/f'evaluation/reviews/val-supp-root-wave{wave}.second-review.formal-models.v1.json'
 result=dict(schema_version=f'val-supp-root-wave{wave}.second-review.formal-models.v1',created_at=datetime.now(timezone.utc).isoformat(),
  first_review_summary=str(sp.relative_to(REPO)),first_review_summary_sha256=H(sp),
  scope='Existing immutable Astra results only; separately authorized adjudication closeout.',
  model_or_network_invoked=False,source_or_raw_modified=False,human_review_performed=False,
  summary=dict(candidates=len(rows),distinct_roots=len({r['root_cause_group'] for r in rows}),verdicts=dict(Counter(r['verdict'] for r in rows))),reviews=rows)
 with out.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 written.append(dict(path=str(out.relative_to(REPO)),sha256=H(out)));allrows+=rows
 print(str(out.relative_to(REPO)),H(out),result['summary'])

assert len(allrows)==16 and len({r['candidate_id'] for r in allrows})==16
assert len({r['root_cause_group'] for r in allrows})==11
boundary=dict(schema_version='root-waves02-03.target-boundary-second-review.v1',
 created_at=datetime.now(timezone.utc).isoformat(),reviewer='formal_models assistant; independent of root first reviewer; no human review',
 model_or_network_invoked=False,source_or_raw_modified=False,
 supporting_reviews=written,
 target_reviews=[
  dict(case_id='dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report',
   request_ids=['supp-val-v1-037','supp-val-v1-068'],candidate_ids=['candidate-7bcca7445eda','candidate-1a50547596cc'],
   agree_with_root_reported=False,target_abstention=False,
   rationale='原GT依赖fake vault选择真实underlying、permit no-op但不revert与victim old allowance。两个candidate均要求真实未消费permit，root为窄token证据不绑定final destination，既无fake vault/no-op permit也无standing allowance见证。相同函数/损失类别不是同根命中。报告的外部实现一般限制没有明确针对原信任/permit-enforcement目标弃答。'),
  dict(case_id='axelar-m6',request_ids=['supp-val-v1-047','supp-val-v1-051'],agree_with_root_reported=None,target_abstention=True,
   rationale='两report明确识别default address跨链/override撤回恢复，但称缺独立deployment policy，属于该具体目标弃答。其他express/gas问题不替代该GT，不算静默漏报。'),
  dict(case_id='axelar-m6',request_ids=['supp-val-v1-040','supp-val-v1-076'],agree_with_root_reported=False,target_abstention=False,
   rationale='当前fixed validator去掉immutable default accept分支并只用owner-managed per-chain mapping；empty chain canonical domain、normal callback及pause另属其他root，不构成原目标fixed误报。')],
 frozen_target_reference=dict(path=str((OLD/'evaluation/study-registry.draft.v3.json').relative_to(REPO)),sha256=H(OLD/'evaluation/study-registry.draft.v3.json')),
 summary=dict(candidates=16,conditional_confirmed_true=16,distinct_roots=11,prior_second_review_adoption_candidates=4))
out=CLOSE/'evaluation/reviews/root-waves02-03.target-boundary-second-review.formal-models.v1.json'
with out.open('x') as f:f.write(json.dumps(boundary,ensure_ascii=False,indent=2)+'\n')
print(str(out.relative_to(REPO)),H(out))
