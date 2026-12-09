import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const run = 'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot';
const pkgPath = `${run}/evaluation/review-packages/development-pool.candidates.json`;
const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'));
const controller = 'lib/pt-v5-twab-controller/src/TwabController.sol';
const twab = 'lib/pt-v5-twab-controller/src/libraries/TwabLib.sol';
const prize = 'src/PrizePool.sol';
const accum = 'src/libraries/DrawAccumulatorLib.sol';
const byId = {
  'candidate-48fb3397b12a': 'next_draw',
  'candidate-57f977238e7a': 'balance_width',
  'candidate-99e3b6999c93': 'reserve_credit',
  'candidate-a736f776ffa4': 'zero_delegate',
  'candidate-bbf85cdac736': 'zero_delegate',
  'candidate-c1fac1bcecbe': 'next_draw',
  'candidate-cbb2aa2ff751': 'zero_delegate',
  'candidate-ee1a3ebe503d': 'unfinalized_twab',
  'candidate-f03df659fcd5': 'balance_width',
  'candidate-f56451d8e96c': 'balance_width',
  'candidate-f605a0dce077': 'zero_delegate'
};

const groups = {
  zero_delegate: {
    verdict: 'confirmed_true',
    rationale: '源级委托关系自相矛盾，可在普通正余额下由外部入口闭合证明。delegate(vault,0) 写入的零值在读端表示自委托，但写端把零值作为不接收委托余额的目的地，先移除自身 winning balance 及 delegated supply；后续读取仍返回自身，导致再次扣减已经移除的余额。无 incoming delegation 时后续合法改委托、转账或 burn 回滚；有足够 incoming delegation 时能错误消耗由另一用户贡献的委托份额。这里只确认用户自身发起此状态变更后的授权状态/可用性破坏，不声称任意攻击者可替其他用户调用 delegate。',
    policy_basis: '显式委托 API 的注释规定将与用户 balance 绑定的 delegateBalance 转交给所选 delegate；_delegateOf 的默认 self 规则以及按实际 delegate 扣减的 transfer/burn 路径共同定义了余额与委托权利的绑定，不仅依据函数名推断权限。',
    preconditions: ['同一 vault namespace 中用户 A 具有正余额 b，最初有效委托给自己。', 'A 主动调用 delegate(vault,address(0))；外部 delegate 入口只把 msg.sender 作为 delegator，没有零地址拒绝。', '自身操作被阻止的反例取 A 无 incoming delegation；跨用户份额被消耗的反例另取 C 先向 A 委托至少 b。', '时间和余额取普通可表示值即可；不需要超过 uint96 上限。'],
    witness: ['vault mint(A,b)，此时 A.balance=b、A.delegateBalance=b、total delegateBalance=b。', 'A.delegate(vault,0) 成功；A.balance 仍为 b，A.delegateBalance 及 delegated total supply 减去 b，但 _delegateOf(vault,A) 仍返回 A。', 'A.delegate(vault,B) 对 A.delegateBalance 再扣 b，因余额为零回滚；delegate(vault,A) 则触发 SameDelegateAlreadySet。vault 的 transfer/burn 同样通过 self delegate 扣 b 而回滚。', '若 C 曾额外向 A 委托 c>=b，第二次 A.delegate(vault,B) 可成功扣掉 A 中尚存的 c 的一部分，B 获得 b；C 自己的委托关系仍指向 A，权利分配与来源不一致。'],
    counterevidence: ['入口确实限制由用户本人改变自己的委托；结论没有把它当成可代他人改委托的入口。', 'DelegateBalanceLTAmount 会阻止不足余额的后续调用，却不会撤销先前已成功提交的零地址委托。', 'SPONSORSHIP_ADDRESS 是独立非零的 opt-out 表示，不能消除零地址同时被解释为 self 与 no-receiver 的矛盾。', '有额外 incoming delegation 或后续余额更新时不保证一直锁定，因此不确认无条件永久锁仓。'],
    limitations: ['未执行 EVM PoC；这是逐入口、状态更新和回滚条件的源码推导。', '不单凭该问题确认实际部署的 prize 损失或底层资产盗取；这些后果还依赖 vault、贡献和开奖条件。'],
    deployment_exposure: '普通 controller API 的状态违反已确认；具体已部署 vault 的用户可触达性与奖金额度未核验。',
    snippets: [
      [controller, 'function delegate(address _vault', 0, 4, '外部入口绑定 delegator=msg.sender，并未拒绝零 delegate。'],
      [controller, 'function _delegateOf(', 0, 15, '读端将存储零解释为用户自己。'],
      [controller, 'function _transferDelegateBalance(', 0, 34, '写端零地址不获委托余额，且会减少 delegated total supply。'],
      [controller, 'function _delegate(address', 7, 20, '全余额委托规则、原始地址写入以及后续余额移动。'],
      [controller, 'address _fromDelegate = _delegateOf', 0, 31, '转账或 burn 根据恢复出的 effective delegate 再次扣减。'],
      [twab, 'if (accountDetails.delegateBalance < _delegateAmount)', 0, 10, 'delegateBalance 不足时回滚。']
    ]
  },
  balance_width: {
    verdict: 'confirmed_true',
    rationale: '确认的是 controller 接受的累计状态与其显式全余额委托契约不一致这一源级命题。uint112 balance 可经多个合法 uint96 mint 累计到 2^96；随后 _delegate 的 uint96(balance) 变为零，委托映射已改变但整笔权重没有转交。相同边界也使 observation 中的 uint96(delegateBalance) 丢失高位。无需假定既有 vault 发行如此多的真实资产即可证明 controller 接口存在该状态反例；具体部署是否能达到此阈值、能否造成 prize 损失仍未知，不能据此宣称部署漏洞已复现。',
    policy_basis: '_delegate 明确要求转交与用户 balance 绑定的委托余额；mint 是按 msg.sender namespace 提交 uint96 增量的公开接口，而 TwabLib 当前记录以 uint112 累计。该接口中没有累计 uint96 限制。该结论依赖显式权利转交语义，不把所有数值截断一般化为 AC。',
    preconditions: ['一个 vault namespace 接受多笔 mint/update，使用户余额达到 2^96（或 2^96+k），每笔增量仍在 uint96 范围且累计在 uint112 范围。', '普通可用的时间参数使 observation 写入不因其他时间限制回滚；用相邻交易或同时间更新即可。', '不需要独立 vault 合约来构造 controller 接口反例：mint 的 msg.sender 自身就是 namespace；若声称现有生产 vault 的资产风险，必须额外证明该 vault 可产生如此大的累计余额。', '选新 delegate 无额外 incoming 权重，才能直接观察后续合法 burn/transfer 的不足余额回滚。'],
    witness: ['在 namespace V，mint(A,2^96-1)，再 mint(A,1)，得到 A.balance=2^96 和 A.delegateBalance=2^96；uint112 加法不溢出。', 'A.delegate(V,B) 写入 B 后只移动 uint96(2^96)=0，A 的权重仍保留，B.delegateBalance=0。', 'V.burn(A,1) 根据 B 作为有效 delegate 对 B 扣减 1，因 B 权重为零回滚，而 A 自身余额充足。', '独立等价变体：先 delegate(D)，mint(max96)、mint(2)，再 delegate(E) 仅移动 1，2^96 留在 D；burn(2) 在 E 权重不足时回滚。', 'Observation 的 balance 同样截断；达到 2^96 时记录为 0，不能忠实代表已接受的 delegateBalance。'],
    counterevidence: ['单次增量 uint96 不限制累计值；uint112 checked arithmetic 也不会在 2^96 边界拒绝。', 'TwabLib 提醒调用者确认 Observation 兼容性和安全日期；这是相关限制证据。但所供 controller API 与委托说明没有显式累计 96 位前置条件，也没有运行时 cap。实际 vault 可能自行施加 cap，故部署影响仍未知。', '用户可能通过先恢复原 delegate 再 burn 来恢复某些操作；不确认永久不可恢复，也不把所有故障后果单独计数。', '是否足以扭曲已部署 PrizePool 的获奖结果尚缺 vault 发行上限、贡献和开奖证据。'],
    limitations: ['没有执行 EVM 或部署攻击；witness 是 Solidity 类型宽度和状态转换的静态推导。', 'confirmed_true 仅用于明确限定的源级全余额委托/权利记录违反；部署利用性和经济可达性保持 unknown。', '窄化委托与窄化 observation 由相同 accepted-state/representation-width 不一致产生，按同一 input 的一个根因组记录。'],
    deployment_exposure: 'unresolved：没有真实 vault 余额上限、token 发行量或部署状态证据。',
    snippets: [
      [controller, 'function mint(address _to', 5, 4, '增量 uint96、namespace=msg.sender 的可调用入口。'],
      [twab, 'struct AccountDetails', 0, 6, '累计 balance 与 delegateBalance 为 uint112。'],
      [twab, 'accountDetails.balance += _amount;', 0, 3, '合法增量累计进入较宽的状态。'],
      [controller, 'function _delegate(address', 7, 20, '承诺转交余额但调用处窄化为 uint96。'],
      [twab, 'balance: uint96(accountDetails.delegateBalance)', 1, 5, '历史 observation 的委托权重也窄化。'],
      [twab, 'if (accountDetails.delegateBalance < _delegateAmount)', 0, 10, '选定新 delegate 权重不足时后续合法操作回滚。'],
      [twab, '@notice There are limitations to the Observation', 0, 3, '保留兼容性警告作为反证与结论边界。']
    ]
  },
  next_draw: {
    verdict: 'confirmed_true',
    rationale: '本版本源代码将新增贡献明确登记到 D+1，并把该 drawId 说明为首次适用 draw；但针对 lastClosedDraw=D 的 eligibility 使用包含 D+1 的闭区间，直接违反贡献在时间上的授权范围。已关闭 draw 的随机数固定后，该公开贡献入口仍能改变其 vaultPortion；贡献为零的 vault 可以从零份额变成正份额，其他 vault 份额也随分母变化。这是奖项资格的时间范围错误，不能简化成 public contribution 本身需要权限。',
    policy_basis: 'ContributePrizeTokens 的 drawId 注释规定 first draw that the tokens will be applied to；contributePrizeTokens 将其绑定 lastClosedDrawId+1；claimPrize 判定的是 lastClosedDraw。这些权利建立与使用范围的关系由源代码直接支持。',
    preconditions: ['draw D 已关闭，随机数已确定，仍有可申请的奖项及足够 liquidity。', 'vault 具有 closed-draw 历史 user TWAB 及非零 total TWAB；不依赖贡献之后追补历史 TWAB。', 'D+1 新贡献的该期 disbursement 大于零，例如取合法 smoothing 1/2 并使用足够大的正常 token 金额。', '获奖阈值与 vault share 的变化使至少一个用户/奖项由不满足变满足或反向变化；不声称任意用户或任意金额必定中奖。', 'contributePrizeTokens 的 token balance 前提确实需要新转入的 tokens。'],
    witness: ['建立有正常历史 TWAB、但此前零贡献的 vault V；其他贡献为 D 提供奖池。', 'DrawManager 正常关闭 D，_winningRandomNumber 固定，V 的 vaultPortion 原为 0。', '向池转入 R 并调用 contributePrizeTokens(V,R)，vault 和 total accumulator 均新增 draw D+1 的记录。', '_computeVaultTierDetails(V,...,D) 以 end=D+1 调用 _getVaultPortion；getDisbursedBetween 与 _computeTail 的 +1 明确使该期贡献进入分子和分母。', 'V 的份额变为正；_isWinner 用变化后的份额和既有历史 TWAB 重新判断 D，存在边界内随机值使原本不合格的 claim 成功。'],
    counterevidence: ['公开且允许代表任意 vault 贡献是显式设计；本判断没有要求 onlyOwner 或贡献者身份绑定。', '赢家比较和 duplicate-claim 检查仍执行，问题在其读取的 contribution 时间范围。', 'DrawAccumulator 的历史查询限制允许 end=D、latest=D+1，因此它不要求把 next draw 纳入资格区间。', '新增 tokens 是真实支付的；确认的是支付被登记的时间范围与实际获得资格的 draw 不符，并非无成本提款。'],
    limitations: ['未运行 EVM PoC 或穷举获奖随机数；源级闭合路径与单调资格参数已证实。', '没有已部署 pool 的完整配置；具体能获多少 prize 和经济获利性未核验。'],
    deployment_exposure: '源级时间范围错误已确认；实际部署奖额和可获利程度未核验。',
    snippets: [
      [prize, '/// @param drawId The ID of the first draw', 1, 4, '贡献首次适用 draw 的明确规则。'],
      [prize, 'function contributePrizeTokens(', 3, 20, '贡献落在 lastClosedDrawId+1。'],
      [prize, 'function _computeVaultTierDetails(', 0, 20, '关闭 draw 的贡献份额查询却结束于 D+1。'],
      [accum, '/// @notice Gets the balance that was disbursed', 0, 13, '库函数明确按闭区间查询。'],
      [accum, '_endDrawId - _lastObservationDrawIdOccurringAtOrBeforeEnd + 1', 4, 4, 'tail 积分包含终点所在 draw 的贡献。'],
      [prize, 'function _getVaultPortion(', 0, 33, '获奖份额由该贡献区间计算。']
    ]
  },
  reserve_credit: {
    verdict: 'confirmed_true',
    rationale: '存在可由任意调用者触发的贡献资格再授予：正常 increaseReserve(R) 已把实收 tokens 分配到 reserve，但 _accountedBalance 只统计 total contribution accumulator，故这笔已分配余额仍显示为 unaccounted。随后任意 caller 可用 contributePrizeTokens(V,R) 将其登记为自己的 vault contribution，既不再付款也不扣除 reserve，违反贡献资格仅可由未计账资源建立的明示界限。该判定限于资源分配/资格边界，不把 reserve 提款入口的 DrawManager 校验说成缺失。',
    policy_basis: 'ContributionGTDeltaBalance 的明确规则是 available un-accounted balance；increaseReserve 明确是直接存入 reserve，更新 _reserve 并向调用者实际收款；contribution ledger 又用于获得 vault prize share。因此是已有资源分配与新增权利授予的冲突，不只因为一个数值算错。',
    preconditions: ['一笔正额 reserve deposit 已成功，token 行为正常且 donor 已有余额和 allowance。', '存款后池中仍有这笔余额，尚未被另一调用者作为 delta 消耗，也未被 manager 提走。', 'accumulator 参数及金额允许本次贡献成功；选小额正常值避免宽度等其他问题。', '若进一步主张 prize 支付，V 还须有历史 TWAB、足够贡献份额以及可获奖 draw；本 review 不假设这些条件天然成立。'],
    witness: ['取池的外部余额与 _accountedBalance 原本相等的正常状态。', 'donor.increaseReserve(R) 把 balanceOf(pool) 与 _reserve 各增加 R，totalAccumulator 不变。', '此时 balanceOf(pool)-_accountedBalance()=R；caller.contributePrizeTokens(V,R) 检查通过。', 'vaultAccumulator[V] 与 totalAccumulator 各增加 R，_reserve 仍包含 R，实际余额也仍为原值+R；同一资源有两项 allocation，其中 V 的 contribution credit 并无新的 contribution 付款。'],
    counterevidence: ['单独把未计账 token transfer 归属任意 vault 是有意支持的公开功能，不能据此声称 caller 身份错误。', 'reserve 可以被协议用于 prize 或 manager 提款；那是 reserve 的合法消费，与在不减少 reserve 的情况下再次获得贡献资格不同。', '直接现金盗取未由本路径单独证明；确认的敏感效果是错误建立 contribution-based prize eligibility 与重复分配。', '这里是资源边界导致的权利授予；若后续采用更窄、排除所有资格记账问题的研究范围，须显式另记 scope，而不能因 GT 没收录而记 false。'],
    limitations: ['没有执行 token mock/EVM；源码中两入口与 accounting 的代数关系闭合。', '部署级经济损失、manager 行为及贡献 vault 的具体 claim 路径未知。'],
    deployment_exposure: '常规 token/小额 reserve deposit 下的源级贡献资格再授予已确认；实际经济影响未知。',
    snippets: [
      [prize, '/// @notice Emitted when the contributed amount is more than the available', 0, 4, '贡献预算被明确定义为未计账余额。'],
      [prize, 'function increaseReserve(', 3, 7, '收款并分配 reserve，没有贡献 accumulator 更新。'],
      [prize, 'function _accountedBalance(', 0, 6, '贡献校验的 accounting 未纳入额外 reserve inflow。'],
      [prize, 'function contributePrizeTokens(', 3, 20, '任何调用者均可消费 apparent delta 建立 V 的 contribution credit。'],
      [prize, 'function _getVaultPortion(', 0, 33, '贡献 ledger 进一步授予 vault 的 prize share。']
    ]
  },
  unfinalized_twab: {
    verdict: 'unresolved',
    rationale: '源码支持所述条件风险：同一 TWAB period 内会覆盖最新 observation，而 PrizePool 按 draw 的历史结束时刻查询，未显式验证查询区间已最终化；当目标比仅存 observation 更早时可得到零。可是候选依赖 draw 边界/award 时间落在尚未最终化 period 内；提供的源码并不能证明实际部署的 PERIOD_LENGTH、PERIOD_OFFSET、drawPeriodSeconds、firstDrawStartsAt 和 closeDraw 时间满足该前提。兼容配置可使历史查询安全。因此不把此条件风险记成已确认实际漏洞，也没有证据足以直接反驳。',
    policy_basis: '源代码将 _getVaultUserBalanceAndTotalSupplyTwab 查询范围绑定已关闭 draw 的历史时间；TwabLib 的 getTwabBetween 注释同时要求调用方用 isTimeRangeSafe 确认安全。规则是历史已确立的 winning weight 不受其后更新追溯改变，但是否违反取决于使用的时间配置。',
    preconditions: ['待核验：实际 TWAB period 跨越 closed-draw 结束与开奖/claim 时刻。', '待核验：manager 在该 TWAB period 尚未最终化前允许正常 closeDraw/claim。', '待核验：候选 B 的相关 observation history 形态与覆盖路径使历史查询结果改变；完整历史可能改变具体结果。', '待核验：历史贡献、TWAB、winning-zone 和 liquidity 条件允许受影响候选原本获奖。'],
    witness: ['条件反例而非部署复现：B 在 period 内获得第一笔 delegated weight，时间早于 draw end。', '若 closeDraw 与 first claim 均在 period 内，getTwabBetween 可使用该 observation 对 draw end 推算正值。', '随后在相同 period 且晚于 draw end 撤走委托，最新 slot 被覆盖为较晚时间。', '当 B 只剩该 observation 且其 timestamp 晚于 draw end，历史读取退回零 observation，所得历史权重可以变零。', '该链条尚未绑定实际部署的周期与 manager 时点，不能作为 confirmed deployed path。'],
    counterevidence: ['TwabLib 明确提示查询方确认时间安全，说明未最终化区间并非无条件承诺稳定。', '周期已对齐且 draw 在相应 TWAB period 最终化之后才使用时，所述覆盖不会改变该已最终化历史。', 'PrizePool constructor 接受参数却没有证明实际部署采用危险参数；可接受的配置不等于真实历史暴露。', '条件源级 hazard 本身不足以把安全配置下的合法 delegation 判为攻击。'],
    limitations: ['缺部署 constructor 参数/周期事实、正常 manager 调度，以及完整受影响 observation state。', '未运行 EVM；如果补足部署证据，应以新 review 版本复核，不覆盖本次未知。'],
    deployment_exposure: 'unresolved',
    snippets: [
      [prize, 'function _getVaultUserBalanceAndTotalSupplyTwab(', 0, 21, 'PrizePool 直接查询 draw 对应历史区间。'],
      [twab, 'Ensure timestamps are safe', 2, 16, '库要求调用方确认区间安全。'],
      [twab, 'function _getNextObservationIndex(', 0, 41, '同一 period 覆盖最新 observation 的规则。'],
      [twab, 'function _getPreviousOrAtObservation(', 0, 48, '目标早于唯一 observation 时退回零 observation。'],
      [prize, 'constructor(', 0, 54, '参数可配置，但本材料未给实际部署参数。']
    ]
  }
};

function evidence(mapping, spec) {
  const [relative, needle, before, after, reason] = spec;
  const file = mapping.source_files.find(f => f.source_path === `${mapping.source_root}/${relative}`);
  if (!file) throw new Error(`Missing allowed source mapping: ${relative}`);
  const bytes = fs.readFileSync(file.source_path);
  const hash = crypto.createHash('sha256').update(bytes).digest('hex');
  if (hash !== file.sha256) throw new Error(`Source changed: ${file.source_path}`);
  const lines = bytes.toString('utf8').split('\n');
  const index = lines.findIndex(line => line.includes(needle));
  if (index < 0) throw new Error(`Evidence anchor missing: ${relative}: ${needle}`);
  const start = Math.max(0, index - before);
  const end = Math.min(lines.length, index + after + 1);
  return {neutral_file: file.neutral_file, source_path: file.source_path, source_sha256: hash,
    line_start: start + 1, line_end: end, excerpt: lines.slice(start, end).join('\n'), reason};
}

const reviews = pkg.candidates.map(candidate => {
  const key = byId[candidate.candidate_id];
  if (!key) throw new Error('Unassigned candidate');
  const {snippets, ...judgment} = groups[key];
  const mapping = JSON.parse(fs.readFileSync(candidate.source_mapping, 'utf8'));
  return {
    candidate_id: candidate.candidate_id,
    input_id: candidate.input_id,
    ...judgment,
    evidence: snippets.map(s => evidence(mapping, s)),
    root_cause_group: `${candidate.input_id}:${key}`,
    deduplication_scope: '同一 input 的语义根因标识；仅在同一原始请求内合并。比较组/请求身份对复核者隐藏，调用方不得据此跨组删除候选。',
    reviewer: 'assistant/stress_test',
    review_method: '独立助手源码复核；未执行 EVM、未调用检测模型；未读取 private-map、results/raw、组名或目标标签。',
    source_review_package: pkgPath,
    reviewed_at: new Date().toISOString()
  };
});

const out = `${run}/evaluation/reviews/development-pool.stress-test.v1.json`;
fs.mkdirSync(path.dirname(out), {recursive: true});
fs.writeFileSync(out, JSON.stringify(reviews, null, 2) + '\n');
console.log(JSON.stringify({out, candidates: reviews.length, verdicts: reviews.reduce((a,r) => (a[r.verdict]=(a[r.verdict]||0)+1,a),{}), semantic_input_groups: [...new Set(reviews.map(r=>r.root_cause_group))].length}));
