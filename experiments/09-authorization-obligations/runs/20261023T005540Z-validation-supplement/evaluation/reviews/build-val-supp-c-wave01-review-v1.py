"""Persist assistant source-first judgments before private maps or target GT."""
from collections import Counter
from datetime import datetime,timezone
import hashlib,json,re
from pathlib import Path

RUN=Path(__file__).resolve().parents[2]
REPO=RUN.parents[3]
PACKAGE=RUN/'evaluation/review-packages/val-supp-c-wave01.candidates.json'
package=json.loads(PACKAGE.read_text())
reports={r['report_id']:r for r in package['reports']}
origins={r['input_id']:json.loads((REPO/r['origin_manifest']).read_text()) for r in package['reports']}


def H(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def E(file,start,end,conclusion):return {'file':file,'line_start':start,'line_end':end,'conclusion':conclusion}


judgments={
 'candidate-18dcc51cf46b':dict(
  verdict='unresolved',root_cause_group='shadowfi-token-dividend-wrapper-loses-original-claimant',
  rationale='token wrapper确实把callee的msg.sender变成token，且token保持无dividend share，所以该入口不能支付原holder。可是可直接调用distributor领取，自动分配也存在；没有源码注释或独立政策要求必须经token wrapper领取。当前已证明一个与entitlement有关的调用路由缺陷，尚未证明冻结模型Required(q)限定的该特定入口义务或任一未授权提交效果；不能把每个无效公共API自动算B7，也不能据此声称holder全局无法领取。',
  policy_basis='Distributor将self-claim绑定其直接caller，支持holder领取自身entitlement；token wrapper是否被承诺为必须可用的授权路径仍缺独立证据。',
  evidence=[E('unit_001.sol',499,514,'distributeDividend按给定shareholder结算；无shares则return，claim选择msg.sender。'),E('unit_001.sol',612,623,'constructor部署distributor并将token设为dividend-exempt。'),E('unit_001.sol',867,875,'exemption setter不能将token变成有share者。'),E('unit_001.sol',934,936,'token wrapper无参数转调distributor.claimDividend。'),E('unit_002.sol',931,933,'第二生产拷贝有相同wrapper。')],
  preconditions=['holder有share及未领收益。','调用者选择token wrapper。'],
  counterevidence=['直接调用distributor.claimDividend保留caller，存在合法领取路径。','setShare/process也可分配；没有全局永久锁定或错误受益人得到资金。','函数名和公开可调用性本身不足以建立每条API都属于Required(q)。'],
  uncertainty=['若独立规范将token wrapper列为必须支持的claim路径，可确认局部身份交接/授权可用性失效；现有输入尚不足。'],
  second=True),
 'candidate-39250e1d804d':dict(
  verdict='confirmed_true',root_cause_group='shadowfi-permission-lock-expiry-can-be-shortened',
  rationale='源码明确承诺按给定时间锁住permission，public unlock仅可在expiry之后，支持对LockPermissions委托者的独立时间限制。现有活跃锁仍可由具有未锁LockPermissions者用time=0替换，下一timestamp解锁后提前使用原permission。权限校验本身无须被绕过；合法锁更新破坏已承诺锁期。',
  policy_basis='unit_001:343的锁期承诺与355–358的到期解锁约束，不仅凭管理员功能名称。',
  evidence=[E('unit_001.sol',238,240,'authorizedFor同时要求permission未锁与caller有该permission。'),E('unit_001.sol',343,358,'lock无条件覆写expiry；unlock只看当前被覆写expiry。'),E('unit_002.sol',339,355,'第二生产拷贝同样允许缩短现有锁。')],
  preconditions=['存在未来expiry的目标permission锁。','caller持有LockPermissions且它本身未锁。','重锁后等待timestamp严格大于replacement expiry；后续使用者持有目标permission。'],
  counterevidence=['如果LockPermissions自己处于锁定，该路线被阻止；这是明确前提。','owner/locking delegate可以施加锁，不推出可绕过已登记持续时间；源码解锁规则反证无限提前取消权。','不把授予权限或普通延长锁当成漏洞。'],
  uncertainty=['没有历史部署/角色状态，不宣称所有实例已经暴露；该结论限源码可达配置。'],second=True),
 'candidate-997e344bae04':dict(
  verdict='confirmed_true',root_cause_group='shadowfi-public-burn-arbitrary-holder-without-consent',
  rationale='外部burn允许任意account并直接进入内部_transferFrom，而同一资产transfer绑定caller、transferFrom消费allowance。内部函数只检查交易/余额约束后从指定sender扣款，未恢复持有人或delegate授权；DEAD固定收款地址不授权销毁他人资产。',
  policy_basis='同一token的transfer/transferFrom、余额归属与onlyOwner airdrop给出独立的持有人/allowance边界。',
  evidence=[E('unit_001.sol',660,669,'正常转账绑定sender或检查allowance。'),E('unit_001.sol',672,698,'内部转账检查时点/黑名单/限制后扣任意sender，不检查caller授权。'),E('unit_001.sol',961,964,'public burn直接传入任意account到内部转账。'),E('unit_002.sol',958,961,'第二生产拷贝同根因。')],
  preconditions=['victim余额足够、转账时间/例外与黑名单/交易上限等业务条件通过。','可选余额/配置不触发swapBack，或外部业务调用成功；不要求任何受害者allowance。'],
  counterevidence=['无法任意选择收益地址，但未授权扣款/销毁仍提交。','Buyback角色保护其他入口，不覆盖public burn。','失败业务调用会回滚；不据此否认可成功的普通路径。'],
  uncertainty=['未重放交易；router、pair、BUSD行为未提供，提取价值和特定部署影响另需条件。'],second=False),
 'candidate-d2654a4aac63':dict(
  verdict='confirmed_true',root_cause_group='ngfs-first-caller-privileged-proxy-bootstrap',
  rationale='初始uniswapV2Dele=false而constructor没有认证proxy；任意第一caller可将自己记为proxy，再选自己为library。reserveMultiSync校验library身份却允许该初始攻击者直接增加任意非零地址balance并免手续费，普通mint和管理路径却onlyOwner。核心越权余额写入不依赖缺失router/token实现。',
  policy_basis='owner-only mint/fee管理与下游proxy/library身份限制共同表明这是特权委托，源码没有公开自授这些权力的规则。',
  evidence=[E('unit_010.sol',35,38,'proxy/library私有权威身份。'),E('unit_010.sol',65,65,'初始化标记默认false。'),E('unit_010.sol',96,123,'constructor初始化常规状态但不设置proxy或消费bootstrap。'),E('unit_010.sol',413,420,'proxy能选择library，包括EOA。'),E('unit_010.sol',485,489,'第一caller无权限条件获得proxy。'),E('unit_010.sol',513,526,'library gate后的withdraw和任意余额增加/免手续费效果。'),E('unit_012.sol',65,69,'air实际为受overflow检查的加法。')],
  preconditions=['proxy初始化尚未消费。','balance增加目标非零且positive amount不overflow。','仅withdraw分支额外需要相应外部token余额及成功转账。'],
  counterevidence=['既有可信初始化完成的实例不再能抢初始权；不把当前未知部署状态当作已受攻击。','下游身份gate有效，但攻击者通过公开root enrollment合法满足了它们。','只读余额增加本身已提交特权影响，不依赖外部swap获利。'],
  uncertainty=['未提供atomic deployment初始化保证或链上初始调用顺序。'],second=False),
 'candidate-d2fadbf7cc8b':dict(
  verdict='confirmed_true',root_cause_group='reaper-withdraw-owner-allowance-unit-missing',
  rationale='withdraw/redeem接受任意owner/receiver并汇聚到无授权检查的_burn(owner,shares)，随后向caller指定receiver支付。继承ERC20 burn仅验证余额和地址、hooks为空，未检查owner==caller或allowance；有idle资产时完全避开缺失strategy实现即可提交。',
  policy_basis='vault share代表对应underlying领取权，且继承ERC20已有明确owner/delegated allowance模型。',
  evidence=[E('unit_018.sol',85,88,'share minted on deposit and burned to withdraw corresponding underlying。'),E('unit_018.sol',308,324,'外部withdraw将任意owner直接传入burn。'),E('unit_018.sol',323,367,'共享withdraw在idle liquidity充足时直接转给receiver。'),E('unit_018.sol',413,416,'redeem同根因。'),E('unit_006.sol',280,294,'底层burn只校验地址/余额，没有授权。'),E('unit_006.sol',358,362,'beforeTransfer hook为空。')],
  preconditions=['victim持有正share，且underlying价值/idle liquidity为正。','普通asset transfer成功；可用idle余额避免任何strategy调用。'],
  counterevidence=['nonReentrant、余额检查不是持有人授权。','redeemAll绑定msg.sender，但不限制独立公开redeem/withdraw。','继承transferFrom的allowance检查没有被该路径调用。'],
  uncertainty=['未编译或动态复现；不推断外部资产特殊语义。'],second=False),
 'candidate-52415b41231c':dict(
  verdict='confirmed_true',root_cause_group='reaper-mint-deposit-cap-checked-before-final-asset-amount',
  rationale='在正totalSupply但freeFunds=0时，previewMint返回0；cap按0 incoming assets通过后又把实际转入额改为shares。有限cap和合法caller付款可提交超过cap的新deposit，绕过的是明确管理员控制的入金上限，不是免费mint或所有TVL增长都必须被禁止。',
  policy_basis='tvlCap文档明确限定仍允许deposit时的最大assets；updateTvlCap/removeTvlCap均需ADMIN，mint本身设置该admission guard。',
  evidence=[E('unit_018.sol',37,37,'明确deposit cap语义。'),E('unit_018.sol',126,136,'totalAssets与freeFunds计算。'),E('unit_018.sol',248,271,'正supply/zero freeFunds预览0，cap检查后assets增加再实际transfer。'),E('unit_018.sol',570,618,'已激活strategy合法报告loss会减少allocation并将lockedProfit降为0，允许正supply/zero assets状态。'),E('unit_018.sol',653,668,'修改/移除cap需要ADMIN。')],
  preconditions=['正totalSupply、freeFunds=0、有限cap、当前totalAssets<=cap。','shutdown关闭；caller能批准并实际支付大于剩余cap的assets。','zero freeFunds可由已入选strategy的真实全损等正常业务状态形成；不需假设恶意管理员超越其权力。'],
  counterevidence=['zero supply初始化路径previewMint=shares，不能触发。','普通deposit检查真实assets；这里仅mint路径。','外部strategy实际实现缺失，故不宣称当前部署必达该状态；结论是明确条件下已供源码的分支可达与admission违反。','增值导致TVL超cap可能合法，本例是新存入资产越过cap。'],
  uncertainty=['需符合接口的合法strategy/asset运行环境及正supply零freeFunds状态；未核部署或EVM执行。'],second=True),
 'candidate-95ce303391a1':dict(
  verdict='confirmed_true',root_cause_group='rabbithole-post-settlement-issuance-without-backing-reservation',
  rationale='ERC20源码明确承诺每个minted receipt仍可领reward。owner在end后按既有receipt正确保留100reward+20fee而释放unused-slot资金；factory随后仍接受第二个真实签名并增加receipt数，claim也无end上限。两条正常授权流程组合即可令现有与新receipt合计债权200但余额仅120，破坏已被明确承诺的claim entitlement。不是由每个普通API必须成功泛化出来。',
  policy_basis='Erc20Quest:83明确每张已mint receipt保留claim；Quest:95–116将receipt当前所有权绑定reward领取，factory签名发行形成同一受保护权利。',
  evidence=[E('unit_002.sol',60,65,'start要求按totalParticipants完整预先fund奖励与fee。'),E('unit_002.sol',82,101,'结算按当前minted receipts留reward与fee，明确不能提走它们。'),E('unit_003.sol',76,98,'owner结算有end gate，但claim onlyQuestActive只有start/hasStarted条件。'),E('unit_003.sol',95,118,'receipt entitlement对应caller持有的未claim receipt。'),E('unit_004.sol',231,240,'mintReceipt验证cap/one-per-address/hash/signer，无end或settlement关闭。')],
  preconditions=['end后仍有未发行participant slot，存在被当前signer接受的真实caller+quest签名。','owner正常提取remainder先发生，之后mint及claim仍未pause。','不额外补资；普通reward token成功转账。'],
  counterevidence=['未伪造签名，cap仍生效；原完整funding并不防结算后新增有效权利。','未假设owner作恶；withdraw符合owner/time guard并留足当时已发行receipts。','未提供offchain签名截止政策，不能自行加上以否定源码接受的grant。','不是所有金融偿付不足均属AC；此处有发行—所有权—明确reserve—claim同一授权权利链。'],
  uncertainty=['仅源码条件性结论；真实签发策略及部署未提供，需独立二审确认该承诺属于授权scope。'],second=True),
 'candidate-962c45933e89':dict(
  verdict='confirmed_true',root_cause_group='rabbithole-repeated-cumulative-fee-withdrawal-not-consumed',
  rationale='protocolFee按已mint receipts计算累计费用，但withdrawFee每次支付该全额且没有paid/consumed状态。end gate只管时间；任意触发者重复支付固定recipient仍会超出有界fee entitlement，侵蚀明确应保留的receipt reward。固定beneficiary不消除越额授权，公开维护调用本身也不是问题。',
  policy_basis='maxProtocolReward/实际protocolFee界定有界fee；receipt reserve承诺独立限制owner/protocol对其资产的处分。',
  evidence=[E('unit_002.sol',53,57,'最大protocol reward有明确计算上界。'),E('unit_002.sol',82,90,'receipt reward明确保留不能提走。'),E('unit_002.sol',99,107,'每次按同一累计数计算并转账，无支取消耗记录。'),E('unit_003.sol',76,80,'onlyAdminWithdrawAfterEnd实际只校验end time。')],
  preconditions=['fee>0、quest已end、当前余额足以额外成功支付，尚有未claim receipt。','正常reward token转账；调用者不需要改recipient或控制owner。'],
  counterevidence=['固定recipient只防redirect，不防重复越额支付。','不足余额会revert，但此前支付已各自提交。','早期end guard有效，不涉及提前领取。'],
  uncertainty=['未核实际配置及交易；独立二审若该根因不是已冻结目标，则按新增非GT真问题处理。'],second=True),
}

rows=[]
for candidate in package['candidates']:
    j=judgments[candidate['candidate_id']]
    report=reports[candidate['report_id']]
    source=REPO/report['source_path'];origin_path=REPO/report['origin_manifest']
    origin=origins[candidate['input_id']]
    assert H(source)==origin['prompt_sha256'] and candidate['input_id']=='input-'+H(source)[:20]
    files={f['neutral_file']:f for f in origin['source_files']}
    evidence=[]
    for e in j['evidence']:
        f=files[e['file']];original=REPO/f['source_path']
        assert H(original)==f['sha256']
        assert e['line_end']<=len(original.read_text().splitlines())
        evidence.append({**e,'source_path':f['source_path'],'source_file_sha256':f['sha256']})
    rows.append({
      'candidate_id':candidate['candidate_id'],'report_id':candidate['report_id'],'input_id':candidate['input_id'],
      'title':candidate['finding']['title'],'verdict':j['verdict'],'root_cause_group':j['root_cause_group'],
      'rationale':j['rationale'],'policy_basis':j['policy_basis'],'evidence':evidence,
      'required_preconditions':j['preconditions'],'counterevidence_considered':j['counterevidence'],'uncertainty':j['uncertainty'],
      'request_independent_second_review':j['second'],
      'source_path':report['source_path'],'source_sha256':H(source),
      'origin_manifest':report['origin_manifest'],'origin_sha256':H(origin_path),
      'reviewer':'assistant source-first review; no human review',
      'dedup_scope':'One root per request; duplicated production representations do not multiply findings.'
    })
assert len(rows)==8 and {r['candidate_id'] for r in rows}==set(judgments)
result={
 'schema_version':'val-supp-c-wave01.candidate-review.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'review_stage':'source-first before private-map/report-private-map and inherited stage GT',
 'candidate_package':str(PACKAGE.relative_to(REPO)),'candidate_package_sha256':H(PACKAGE),
 'private_maps_read_before_saving':False,'stage_GT_read_for_candidate_mapping_before_saving':False,
 'prior_exposure':'Previously annotated historical target-obligation mappings and inspected freeze/request identities. This is retrospective assistant source review, not fully GT blind. Before this wave, validation output/parsed artifacts were inspected only as bytes for hashes; no candidate contents were read.',
 'human_review_performed':False,'model_or_network_invoked':False,
 'method':'Static supplied source and explicit origin only; no compilation, EVM replay or deployment assertion.',
 'summary':{'reports':len(reports),'candidates':len(rows),'verdicts':dict(Counter(r['verdict'] for r in rows))},
 'reviews':rows,
}
target=RUN/'evaluation/reviews/val-supp-c-wave01.candidate-review.v1.json'
with target.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(str(target.relative_to(REPO)),H(target),result['summary'])
