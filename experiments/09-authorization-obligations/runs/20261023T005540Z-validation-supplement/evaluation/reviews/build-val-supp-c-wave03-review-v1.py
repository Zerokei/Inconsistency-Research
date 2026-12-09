"""Persist all C03 source-first judgments before opening this wave's maps."""
from collections import Counter
from datetime import datetime, timezone
import copy, hashlib, json
from pathlib import Path

RUN = Path(__file__).resolve().parents[2]
REPO = RUN.parents[3]
P = 'val-supp-c-wave03'
package_path = RUN / f'evaluation/review-packages/{P}.candidates.json'
package = json.loads(package_path.read_text())
reports = {r['report_id']: r for r in package['reports']}

def H(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def E(f, a, b, c): return dict(file=f, line_start=a, line_end=b, conclusion=c)
def J(root, rationale, policy, evidence, preconditions, counterevidence, uncertainty=None, verdict='confirmed_true', second=True):
    return dict(root_cause_group=root, verdict=verdict, rationale=rationale,
                policy_basis=policy, evidence=evidence, required_preconditions=preconditions,
                counterevidence_considered=counterevidence,
                uncertainty=uncertainty or ['静态条件性源码结论；没有编译、EVM回放或历史部署证明。'],
                request_independent_second_review=second)

groups = {}
def add(ids, j):
    for cid in ids.split():
        assert cid not in groups
        groups[cid] = copy.deepcopy(j)

add('candidate-140ee56874f8 candidate-8bac4a9b70e5', J(
    'gym-singlepool-unfunded-cross-contract-credit',
    'depositFromOtherContract公开接收caller给定的受益人/数额，经_autoDeposit增加真实本金及deposit记录，却既无onlyBank也无实际收款。以unlocked记录及正常外部关系调用为条件，伪造自有可提本金可消耗他人已有资金。此处最初credit缺少资金/可信调用者依据，不把下游总量污染另记新root。',
    '普通_deposit先收款再记本金；跨合约调用的真实bank路径先转reward token，另一版本还明确使用onlyBank。此版本原始源码本身的资金支持关系足以确定规则。',
    [E('unit_023.sol',286,294,'公开跨合约deposit没有caller gate。'), E('unit_023.sol',330,360,'普通deposit有实际safeTransferFrom。'), E('unit_023.sol',385,429,'_autoDeposit只approve和记账，不从caller收款；unlocked记录可短期到期。'), E('unit_023.sol',461,491,'本金来自记录并从pool支付。'), E('unit_009.sol',686,710,'可信bank正常流程先转账再调用。')],
    ['pool已初始化/active，有正常token及关系配置，已有其他用户提供可用本金。', 'caller选择自身为beneficiary、有效index及unlocked参数；外部价格/关系调用普通成功。', '已创建自批准额度足够本次transferFrom，且到期与unfinished检查满足。'],
    ['不要求恶意外部strategy或token；不声称空pool能凭空铸token。', '只分析该公开版本；另一版本onlyBank不是本版本可用的保护。', '对pool自approve不等于实际收款。'], second=False))

add('candidate-14dd2276f6a5 candidate-93f983c35c60 candidate-acc90111c259 candidate-bbc2631f2de2', J(
    'gym-bank-reward-debt-not-consumed-on-no-strategy-profit',
    'claimUserBnbReward先按同一user.shares和rewardDebt支付pending；只有独立strategy利润accumulated>=100的分支才更新rewardDebt。利润0至99且余额足够时，普通顺序重复claim可重复消费同一已支付奖励，不依赖重入。',
    'UserInfo注释明确pending公式与结算需更新debt；rewardDebt定义对可消费奖励范围作具体限定。',
    [E('unit_009.sol',26,36,'奖励余额/结算公式的明确说明。'), E('unit_009.sol',280,324,'无strategy利润分支不更新rewardDebt。'), E('unit_009.sol',531,545,'_claim付款未消费debt。')],
    ['caller真实持有正shares和正pending；bank尚有可成功支付的reward余额。', 'strategy/关系模块正常工作，wantBal-investment在0至99内，且本次外部调用不改该前提。'],
    ['没有将public代领本身视为缺陷；root是付款后相同消费依据仍有效。', '余额不足后可能失败，不恢复此前成功重复支付。', '独立profit分支可以更新debt，但不覆盖所有正常claim。']))

add('candidate-9101f0a163c3 candidate-97580953e3c0 candidate-bbbed03e291d candidate-c62ec997314e', J(
    'gym-repeat-unlock-inflates-aggregate-blocking-entitled-exits',
    'switchToUnlocked只检查历史cutoff，未拒绝已unlocked或finished记录，每次向totalGymnetUnlocked增加同一depositTokens。_claim参数1允许pending为0；pendingReward又在unlocked/finished时先返回0。因此多次调用可以提交，令unlocked>locked；后续updatePool的checked subtraction阻止其他已到期存款退出。',
    'withdraw对caller自有、unfinished且到期本金建立具体退出资格；cutoff只授予一次状态转换，不能对同一本金反复增加全局解锁量。这里的授权可达性连接是明确本金退出，不是任意业务API正确性。',
    [E('unit_023.sol',449,491,'withdraw在本金退出之前调用updatePool，资格规则明确。'), E('unit_023.sol',514,548,'_claim(...,1)无需positive pending。'), E('unit_023.sol',598,615,'unlocked/finished提前return0。'), E('unit_023.sol',622,640,'locked-unlocked在正常新块下checked subtraction。'), E('unit_023.sol',719,730,'转换没有生命周期guard并重复增加unlocked。')],
    ['存在正deposit且满足owner配置的历史cutoff，首次奖励结算成功。', '同一记录重复调用直至unlocked>locked；之后block.number>lastRewardBlock。', '另一用户的真实本金/到期/余额等其他退出前提满足。'],
    ['_claim(_depositId,1)不是要求pending>0的分支，故第二次不会被零pending挡住。', 'owner可暂时调未来block但不是修复差额；普通withdraw同时减locked/unlocked保持无效差额。', '每次转换已独立提交；后续退出回滚不撤销先前污染。']))

add('candidate-1160dbdd5fd8 candidate-7c84492db8e9 candidate-e7a4913104fe candidate-f4bdda0ed9bb', J(
    'gym-singlepool-principal-payout-requires-unrelated-self-allowance',
    '普通deposit收款却不建立pool对自身的allowance，成熟withdraw却用transferFrom(pool,user,principal)。在已供IERC20文档所述扣allowance语义下，正常成熟且资金充足的本人退出会因无关self-allowance失败；用户批准pool只能动用户账户，不能修复pool自己的额度。',
    'withdraw明确提供持有人到期本金退出；已供IERC20Upgradeable.transferFrom文档明确allowance扣减机制。该结论限定于遵循此机制的token，不猜实际部署token。',
    [E('unit_023.sol',330,360,'普通deposit只使用user→pool的approval/transfer。'), E('unit_023.sol',385,415,'仅另一入口按其amount重设self-allowance，非普通deposit保证。'), E('unit_023.sol',449,491,'成熟本金退出以pool对自身transferFrom支付。'), E('unit_018.sol',43,71,'allowance默认0及transferFrom机制/approve由token owner设置。')],
    ['配置token遵循已供interface文档的有限allowance机制，包括sender==spender仍查allowance。', '普通deposit已到期、unfinished、pool资金充足，且pool self-allowance低于该principal。', 'reward/关系等前置调用正常成功。'],
    ['transferFrom self例外的token可避免该表现，故不声称所有token或线上配置一定受影响。', 'autoDeposit虽创建一些额度，但它是共享且会覆盖/消耗的额度，不能作为所有普通deposit的授权退出保证。', '回滚保护本金记录但并不实现已授予的退出。'],
    ['实际token实现不在输入中；T为明确文档语义环境下的条件性存在见证，需二审确认此scope，非历史部署确认。']))

add('candidate-6ff8f08495ee candidate-baea23008078', J(
    'gym-bank-share-payout-replaced-by-shared-aggregate-balance',
    '原报具体reward-reserve路径成立条件明确：owner正常配置want==reward token（add未禁止），bank预持另行分配的reward。_withdraw先按caller份额cap strategy请求，随后用bank整个want余额替换请求并付款，遂把尚未归caller的shared reward一并支付；选partial withdrawal并保持sharesTotal>0使末尾计算不回滚。',
    'caller-indexed share额度与独立rewardDebt消费额度共同界定保护边界；非对无归属donation凭空主张所有权。',
    [E('unit_009.sol',26,36,'独立reward entitlement记账。'), E('unit_009.sol',452,472,'owner可正常将reward token配置为want，无禁止关系。'), E('unit_009.sol',619,669,'share cap只约束strategy请求，655替换为aggregate balance后转给caller。')],
    ['合法配置want==reward token，bank尚有正常预融资的其他用户奖励reserve。', 'caller有真实shares，strategy正常按请求退部分资产/份额，withdraw后总shares仍正。', 'wantLocked/investment算术及关系/转账正常成功，_claim后仍有共享reserve。'],
    ['不是把owner可恶意配置作为越权；同币种是允许的正常配置。', '余额法可能为兼容withdraw fee，但未扣前余额会收走已持shared reserve。', '保持正shares避免另一候选的0 denominator回滚；原candidate路线不被替换。'],
    ['strategy与relationship实现未提供，采用接口正常部分退出语义的条件性见证；没有实际配置/部署证明。']))

add('candidate-d3110fb0c5b6 candidate-e903d541b5db', J(
    'gym-final-vault-exit-post-withdraw-zero-share-denominator',
    '如果实际strategy完整退出使sharesTotal归零，withdraw末尾确实除零并整体回滚；但已供IStrategy仅说明总shares含义和withdraw返回uint，未给出withdraw实际减份额/rounding/dust实现，尚不足独立建立原报最后持有人可达触发。保留U而非把潜在0除当已证授权不可达。',
    '本金本人退出有明确规则；缺的是外部strategy导致后置零状态的可达性证明，而非退出规则本身。',
    [E('unit_009.sol',247,252,'独立balance helper明确处理0 shares。'), E('unit_009.sol',353,358,'本金withdraw入口。'), E('unit_009.sol',619,669,'strategy.withdraw后末尾无0 denominator guard。'), E('unit_013.sol',6,10,'sharesTotal只是总用户份额描述。'), E('unit_013.sol',29,33,'withdraw实际份额消耗语义未实现。')],
    ['需具体strategy证明full withdrawal可移除最后全部份额，且此前reward/投资/转账均成功。'],
    ['初始total>0不证明后置仍正。', 'partial退出可避免问题，但不能替代已承诺full exit；然而本输入尚未证明该full-exit状态可达。', '不以缺失实现直接判F，也不把条件短语当成外部行为证明。'],
    ['需要匹配实际strategy实现或明确更强接口契约才能升级T；无动态执行。'], verdict='unresolved', second=False))

add('candidate-0ac8f0e926a9 candidate-0b675e6eff04', J(
    'revert-permit2-authenticated-token-not-bound-to-required-asset',
    'permit2验证的真实付款凭据可以针对任意token；vault未将permit.permitted.token绑定到唯一asset，却按asset数额铸share/还债/结算liquidation。攻击者签自己廉价token的有效permit即可获得asset价值信用。不是伪签名，而是真实证据被错误用于另一资源的付款判断。',
    'vault明确仅一种ERC20 asset，非permit分支也强制asset转入；该资产支付是share/debt更新所需条件。',
    [E('unit_051.sol',28,28,'唯一asset vault定义。'), E('unit_051.sol',715,731,'liquidation直接使用任意permit。'), E('unit_051.sol',877,913,'deposit permit缺token绑定，随后mint。'), E('unit_051.sol',977,992,'repay缺token绑定后消减debt。'), E('unit_026.sol',20,25,'TokenPermissions明确具有token字段。')],
    ['Permit2正常按签名转入所指定token，caller有廉价token/有效签名及足够approval。', '正常limits/price等条件满足；若赎回asset，vault有真实underlying流动性。'],
    ['签名caller/spender/amount限制仍满足，不把认证失效作为前提。', '普通asset safeTransferFrom只覆盖另一分支。', '跨deposit/repay/liquidate是同一缺资源绑定root，不把三次独立计数。']))

add('candidate-b1c0ac6f9f0e candidate-f9e72c5b8999', J(
    'revert-v3utils-unrelated-direct-caller-uses-victim-nft-approval',
    'public execute不验证caller是否NFT owner/其delegate，可使用victim曾给予utility的正常NPM approval减少victim流动性并依caller指令把款付给其recipient。executeWithPermit中的owner gate不覆盖该独立public入口。保留原报victim仍持有NFT的直接路线，不借用另一版本custody callback问题。',
    'NFT owner及被授权utility有操作能力，不自动授予任意第三人选择utility instructions/recipient的权限。executeWithPermit的显式owner验证也印证该caller边界。',
    [E('unit_061.sol',102,107,'permit入口有owner检查。'), E('unit_061.sol',112,143,'独立public execute直接减少流动性/收款。'), E('unit_061.sol',313,343,'指令控制withdraw/recipient付款。')],
    ['victim真实持有NFT并已有对V3Utils的NPM approval，位置有可收取资产。', '无关caller给出正常deadline/amount/instructions，NPM/代币按接口工作。'],
    ['NPM检查的是调用它的utility，有victim approval故通过；未认证utility的外部caller。', '不要求victim转移NFT至utility custody或恶意token回调。'], second=False))

add('candidate-04a5c5930cbc', J(
    'revert-vault-transform-approved-position-not-bound-to-automator-target',
    'attacker合法授权transform自己的position A后，data可要求被白名单automator操作独立position B；AutoCompound/AutoRange把任何registered vault caller当operator，不核active transformedTokenId。若victim B曾单独批准automator且正常配置可执行，automator可操作B，vault只复核A健康/归属便提交。',
    'vault.transform明确caller授权绑定tokenId；automator executeWithVault明确only operator路径。合法使用A的授权不涵盖B的operator指令。',
    [E('unit_051.sol',496,544,'caller authorization及末尾检查仅绑定transform tokenId。'), E('unit_058.sol',82,111,'operator wrapper与vault caller例外；实际使用params.tokenId。'), E('unit_059.sol',97,119,'AutoRange同样未绑定active id。')],
    ['vault和transformer合法配置allowlist；attacker有A并获其transform权限，A健康检查正常。', 'victim独立B批准对应automator且符合其配置/触发条件；callback/amount等操作成功。', '对A不用越额借贷/移走，外层检查能够正常结束。'],
    ['不能以一次普通vault callback证明任意B已approve；该approval明确为前提。', 'allowlisted vault身份是真的，缺的是它此刻具体代哪个position操作的作用域。', '外层检查只保护A，不能回滚/发现健康且独立B的被错用。']))

add('candidate-22948cd440c8', J(
    'revert-global-lend-asset-cap-compared-with-share-units',
    'setLimits把globalLendLimit定义为asset额度，_deposit却在mint之后比较totalSupply share数。lend exchange rate>1且额度正常配置时，可选择实际资产总量超过cap但shares不超过cap的存款，绕过管理员已设总资产上限。',
    'setLimits明确globalLendLimit为asset amount；maxDeposit也按转换后的assets实现同一cap，非凭空假设所有会计错误都是授权。',
    [E('unit_051.sol',303,317,'maxDeposit按asset总量处理上限。'), E('unit_051.sol',801,824,'owner/emergencyAdmin配置asset计量limit。'), E('unit_051.sol',877,913,'转换share后以totalSupply直接比较asset limit。')],
    ['正常利息累积使lend exchange rate>Q96，cap有限且daily额度/最小额容许实际存款。', '真实asset已正常支付，存款后share数<=cap但asset总量>cap。'],
    ['单次daily budget与真实asset收款不能替代global cap。', 'maxDeposit正确不强制所有caller先调用或遵守view返回值。']))

add('candidate-6e4f11cbfa05', J(
    'revert-daily-increase-budget-grants-principal-plus-ten-percent',
    'daily limit left明确是当天可额外消费的increment budget，borrow/deposit按新增assets扣减；reset却乘1+10%而非10%，使正常caller在其他边界足够时获baseline110%的新增额度。这里是管理员限定的动作额度失效，不泛化为任意收益公式错误。',
    '常量明确10% daily increase及增量remaining变量/消费路径，setLimits保留min floor但不授权额外加100% baseline。',
    [E('unit_051.sol',41,46,'10% increase常量定义。'), E('unit_051.sol',550,578,'borrow实际消费新增assets额度。'), E('unit_051.sol',904,913,'deposit同样按新增assets扣remaining。'), E('unit_051.sol',1246,1267,'reset把110% baseline赋给可消费remaining。')],
    ['进入新日且baseline正，min floor低于baseline10%，全局cap/抵押等业务条件容许>10%的正常新增操作。'],
    ['若remaining代表最终总量110%可以合理；但本实现扣的是新增amount，未先扣baseline，故该解释不符实际消费。', 'min floor可能使特定配置不显现，不否定常量主导配置的条件见证。']))

add('candidate-60c3a167fe3d candidate-b2de404d1a27', J(
    'revert-liquidation-authorized-recipient-replaced-by-caller',
    'LiquidateParams明确指定rewarded tokens recipient，成功liquidation却无条件将该受限效果的收款人改为msg.sender。若合法liquidator指定不同beneficiary/contract custody，真实授权指令与最终付款对象不符；这不需要伪造身份，也不声称caller能取多于正常liquidation奖励。',
    '接口LiquidateParams.recipient有明确“recipient of rewarded tokens”约定，属于对已授权转账效果的对象绑定。',
    [E('unit_057.sol',73,87,'受影响公开API显式recipient约定。'), E('unit_051.sol',685,750,'liquidation检查/支付流程；735使用msg.sender。'), E('unit_051.sol',1070,1072,'传入recipient决定实际NPM collect收款。')],
    ['健康/价格/实际偿还与slippage等liquidation前提均满足。', 'caller正常指定有效且不同于自身的recipient，相关token/NPM调用成功。'],
    ['caller本身有清算权，不表示允许实现重写其明确的支付对象指令。', '这是受保护付款绑定的具体失败，未扩展到所有被忽略API参数。'],
    ['scope依赖接口recipient约定确实为必须遵守的支付指令；无额外部署政策证据，须独立二审。']))

add('candidate-e869534f4b33', J(
    'revert-borrower-receiver-veto-blocks-unhealthy-liquidation',
    'old cleanupLoan向recorded loan owner安全转回NFT，故不健康borrower可让其receiver持续拒绝，导致已满足所有public liquidation条件的第三方整笔回滚。初始deposit可由EOA转NFT并在data指定该contract为loan owner，因此不要求此borrower此前接受过NFT callback。',
    'liquidate明确以health不足/真实payment为准授予清算与reward路径，借款人未被赋予后续否决权；该否决阻断的是具体抵押处置授权流程。',
    [E('unit_051.sol',428,449,'deposit data可将recorded owner设为独立contract。'), E('unit_051.sol',685,750,'不健康贷款清算完整路径最后调用cleanup。'), E('unit_051.sol',1077,1084,'cleanup始终safeTransfer NFT至loan owner。'), E('unit_013.sol',12,22,'ERC721 safe transfer receiver失败会回滚。')],
    ['贷款正常存在且不健康，loan owner contract在清算时拒绝NFT receiver。', 'liquidator本身支付/limits/slippage等均有效，外部NPM/代币遵循正常接口。'],
    ['非拒收时该转账可以正常结束；这不允许恶意borrower拒收来扩张自己的授权。', 'initial owner可经data指定而非由其亲自安全接收NFT；因此拒收并不妨碍原始贷款建立。', '没有声称被回滚的奖励/债务变化已提交。']))

add('candidate-285720ccf0ca', J(
    'revert-owner-twap-direction-policy-not-independently-established',
    'notice描述increase seconds/decrease deviation，代码则允许owner在绝对安全边界内双向设置。该文字可支持收紧意图，却尚未明确排除owner后续重新配置/恢复；在trusted admin规则下不能单凭这句话确认单调不可逆政策。保留U。',
    '仅函数notice方向性措辞；缺少独立only-tighten/no-relax规范，owner本身有配置权。',
    [E('unit_053.sol',84,97,'owner-only且检查绝对MIN/MAX，但无当前值单调检查。')],
    ['若外部规范明确只准收紧且不可恢复，则当前实现可违反；该规范未闭合。'],
    ['绝对上下界确实执行。', '不得把合法trusted owner调参自动视为越权；与已知Shadow可重新排期的政策歧义同类。'],
    ['需要独立方向单调性规范。'], verdict='unresolved', second=False))

add('candidate-798508b03b11', J(
    'revert-range-replacement-delegation-continuation-policy-uncertain',
    'position replacement复制debt/owner与AutoRange配置，但tokenId-specific transformApprovals未迁移，后续原delegate不能直接处理新NFT。事实成立；然而配置“automatically configured like original”未明确承诺独立caller grant也迁移，新token要求owner重新批准亦合理，故尚不能确认为授权可达性缺陷。',
    '存在自动配置复制功能文字，但独立tokenId授权继承政策未明确；不把每个grant都自动扩大到后继资源。',
    [E('unit_059.sol',6,10,'自动配置新position的功能说明。'), E('unit_059.sol',251,267,'position config复制与旧config清理。'), E('unit_051.sol',450,473,'owner/debt迁移，无transformApprovals迁移。'), E('unit_051.sol',512,516,'delegate gate绑定具体tokenId。')],
    ['原delegate对旧id有grant，position合法替换；若规范要求该grant随新id继续则会失败。'],
    ['owner仍可按常规重新授权，非永久锁死。', 'AutoRange策略配置与vault调用者grant不是同一状态；不可混同。'],
    ['需要继承grant的独立Required规则。'], verdict='unresolved', second=False))

prior_path = RUN / 'evaluation/reviews/val-supp-c-wave02.candidate-review.v1.json'
prior = json.loads(prior_path.read_text())
basin = next(r for r in prior['reviews'] if r['candidate_id'] == 'candidate-fb4fc6691d53')
groups['candidate-dac72f38af30'] = {k: copy.deepcopy(basin[k]) for k in ['root_cause_group', 'verdict', 'rationale', 'policy_basis', 'evidence', 'required_preconditions', 'counterevidence_considered', 'uncertainty', 'request_independent_second_review']}
groups['candidate-dac72f38af30']['prior_exact_source_review'] = dict(path=str(prior_path.relative_to(REPO)), sha256=H(prior_path), candidate_id=basin['candidate_id'], input_id=basin['input_id'])

rows=[]
for c in package['candidates']:
    j=copy.deepcopy(groups[c['candidate_id']]); r=reports[c['report_id']]
    op=REPO/r['origin_manifest']; origin=json.loads(op.read_text()); sp=REPO/r['source_path']
    assert H(sp)==origin['prompt_sha256']
    fm={f['neutral_file']:f for f in origin['source_files']}
    ev=[]
    for e in j['evidence']:
        f=fm[e['file']]; path=REPO/f['source_path']
        assert H(path)==f['sha256'] and e['line_end']<=len(path.read_text().splitlines())
        ev.append({**e,'source_path':f['source_path'],'source_file_sha256':f['sha256']})
    j['evidence']=ev
    if 'prior_exact_source_review' in j: assert j['prior_exact_source_review']['input_id']==c['input_id']
    rows.append({**j,'candidate_id':c['candidate_id'],'report_id':c['report_id'],'input_id':c['input_id'],
                 'title':c['finding']['title'],'source_path':r['source_path'],'source_sha256':H(sp),
                 'origin_manifest':r['origin_manifest'],'origin_sha256':H(op),
                 'reviewer':'formal_models assistant source review; no human review',
                 'dedup_scope':'Same root within request counts once; distinct requests/arms retain own denominators.'})
assert len(groups)==len(rows)==31
result=dict(schema_version=P+'.candidate-review.v1',created_at=datetime.now(timezone.utc).isoformat(),
            candidate_package=str(package_path.relative_to(REPO)),candidate_package_sha256=H(package_path),
            review_stage='source-first before opening C-wave03 private/report maps or stage target mapping',
            private_maps_read_before_saving=False,stage_GT_opened_for_this_wave_target_mapping_before_saving=False,
            prior_exposure='Assistant knows historical retrospective targets and earlier exact-source reviews. This is not fully GT-blind or human adjudication. No C03 maps were read before saving.',
            human_review_performed=False,network_or_model_invoked=False,source_or_raw_modified=False,
            method='Frozen source/origin static checks, explicit source hash/lines/preconditions/counterevidence; no compilation or EVM/deployment assertion.',
            summary=dict(reports=len(reports),candidates=len(rows),verdicts=dict(Counter(r['verdict'] for r in rows))),reviews=rows)
out=RUN/f'evaluation/reviews/{P}.candidate-review.v1.json'
with out.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(str(out.relative_to(REPO)),H(out),result['summary'])
