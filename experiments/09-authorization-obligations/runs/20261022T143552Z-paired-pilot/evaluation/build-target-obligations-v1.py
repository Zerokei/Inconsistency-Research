"""Assistant retrospective obligation annotations, blind to detector outputs.

Only frozen target/source reviews and obligations-v1 are read. This artifact is
an evaluation-side explanatory variable, never a detector input or user-label edit.
"""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
RUN = Path(__file__).resolve().parents[1]
OUT = RUN / "evaluation/target-obligations.v1.json"
SPECS = {}


def record(key, obligation, checkpoint, reason, basis, b2, b3, b6, *, propagated=None, alternatives=None, assumptions=None, limits=None, basis_kind="source_supported"):
    SPECS[key] = {"direct_obligations": [obligation] if obligation else [],
        "direct_rationale": reason, "relevant_checkpoint": checkpoint,
        "policy_basis_kind": basis_kind, "policy_basis_explanation": basis,
        "boundary_rationale": {"B2": b2, "B3": b3, "B6": b6},
        "propagated_obligations": propagated or [], "alternative_interface_cuts": alternatives or [],
        "extra_applicability_assumptions": assumptions or [], "annotation_limits": limits or []}


def uncovered(key, checkpoint, reason, basis, *, limits=None, alternatives=None, assumptions=None):
    record(key, "B4", checkpoint, reason, basis,
           "调用者、所选账户或参数本身可以都是真实值；本目标不依赖恢复出虚假身份，不能仅因参数由调用者提供就另记B2。",
           "首选切面是整个操作的调用者/委托授权依据未被要求；普通余额、格式或业务可行性检查不替代该单元。若其他证据显示完整授权单元已存在而只缺一项，应改按B3解释。",
           "原始调用从未取得覆盖该效果的有效调用者授权依据，不存在必须先保持的有效凭据交接；不能只因下游发生调用就贴B6。",
           limits=limits, alternatives=alternatives, assumptions=assumptions)


# C4 primary targets.
record("axelar-m6", "B3", "RemoteAddressValidator.validateSender -> onlyRemoteService -> incoming service effect",
       "源链与地址字符串均可真实；不可变本地地址相等被当作独立放行例外，绕过当前owner维护的按链信任关系。",
       "owner可设置/撤销remoteAddressHashes[sourceChain]；原CREATE3部署能力不等于持续的跨链服务控制权。",
       "不需要伪造gateway来源或恢复错误的数字地址；缺陷在真地址、真sourceChain下的信任推断。",
       "判定谓词存在，但默认地址分支遗漏当前链域/owner信任条件，属于错误例外。",
       "本地旧部署能力不构成该未信任链消息的有效授权凭据；未观察到一份正确链域凭据在转发中被改写。",
       assumptions=["攻击者持原始部署sender/salt能力，并使用真实gateway发送消息；不是任意账户伪造gateway。"],
       limits=["配置撤销已经反映在mapping；不把继续生效的错误默认分支再算一次B1撤销失败。"])
record("basin-h1", "B3", "upgradeTo / upgradeToAndCall -> _authorizeUpgrade -> implementation replacement",
       "既有升级准入单元验证代理上下文、兼容性与注册状态，却未要求当前owner；候选实现合格不能推出调用者有升级权。",
       "已初始化Well的owner与owner管理语义，以及两个升级入口共用的授权hook；Aquifer注册是permissionless。",
       "调用者身份、注册和兼容性事实无须错误。",
       "固定升级准入hook为判定单元，漏掉owner这一必要条件，首选B3。",
       "同一调用内没有先给owner的有效凭据再交给非owner；初次升级判定已错误。",
       alternatives=[{"obligation": "B4", "condition": "若把兼容/注册hook严格视为纯技术检查、完全独立于调用者授权单元，则可称整个actor授权单元缺失；不按源码函数名自动确定边界。"}])
uncovered("behodler-h1", "configured FlashGovernanceArbiter.assertGovernanceApproved(sender,target,...) before transferFrom/bond record",
          "直接公共路径绕过DAO/登记governed合约的结构性授权来源，任意caller可令另一账户承担bond。",
          "配置完成后的DAO/登记governed契约边界和正常Governable用户绑定路径；standing allowance不是本次强制bond许可。",
          assumptions=["DAO已configured并封存bootstrap配置；普通攻击者未登记为governed。"],
          limits=["未把经济bond账本泛化成B1权限状态；缺少入口依据后产生的锁定不是独立状态更新根因。"])
uncovered("decent-bridge-h1", "DcntEth.setRouter -> router storage -> onlyRouter mint/burn",
          "setRouter完整缺少owner授权入口单元，攻击者可安装自己为后续真实router。",
          "token owner配置router；onlyRouter明确赋予mint及任意账户burn能力。",
          limits=["后续读取router和onlyRouter判断可完全正确；非法改写权限状态是B4后果，不另计B1/B2/B3。"])
record("jpegd-m9", "B3", "YVault / LPFarming / JPEGFarming.noContract admission predicate",
       "isContract准确返回当前无runtime code，却被错误推成EOA或非合约调用者；constructor中的真实合约因此被放行。",
       "本轮已冻结的历史noContract策略：EOA或owner白名单合约准入，未白名单普通合约不准入。",
       "code-size事实是真实的；这里不将API名称isContract当作已证EOA身份的事实接口。",
       "真实code-size和真实caller下，准入谓词把无代码当成非合约身份，属于错误推断。",
       "没有一份有效EOA证明先成立再在constructor交接时改变；最初判定即不足。",
       basis_kind="source_policy_with_environment_condition", assumptions=["沿用2022审计的历史EVM身份模型；完成具体vault/farming效果还须资产、approval等业务条件。"],
       limits=["目标是准入策略旁路，未据此断言已实现独立经济盗取；不外推现代账户抽象/EIP-7702所有模式。"])
record("lens-m3", "B3", "LensHub.unfollow / FollowLib -> FollowNFT.unfollow wrapped branch",
       "Hub已正确认证profile owner/委托executor；下游额外要求其控制FollowNFT，使用了不属于此操作必备条件的资源主体。",
       "冻结目标要求profile控制者管理自己的follow关系；approveFollow可让profile合法使用仍由另一账户持有的wrapped NFT。",
       "profile owner、executor、token owner及approval事实都可以准确；不是把错误subject恢复出来。",
       "profile关系管理的准入单元错误选择NFT控制权为必要条件；真事实下不应有的Deny属于B3。",
       "Hub认证的profile主体未在handoff中被改写；下游改变的是规范要求的主体/条件，不是有效凭据内容丢失。",
       propagated=[{"obligation": "B7", "status": "same_cause_consequence", "condition": "Required(该已建立follow关系的profile-owner unfollow)且一般业务条件满足。", "rationale": "错误Deny阻断冻结规范要求支持的unfollow路径；不新增一个独立漏洞。"}],
       basis_kind="source_supported_required_behavior", limits=["若规范改为必须由NFT控制者操作，结论会改变；本标注沿用已资格确认的profile关系命题。"])
record("maple-h1", "B3", "makePayment -> source-of-funds admission -> _makePayment(drawableFunds, unaccounted)",
       "公开第三方还款是合法功能，但准入缺少caller与可处分资金来源的约束，允许非borrower消耗borrower drawableFunds。",
       "borrower可处分drawableFunds；第三方只可用实际额外注入的unaccounted资金还款，真实修复保留这两类合法行为。",
       "caller、drawableFunds和unaccounted余额可全部真实；错误不在余额解码。",
       "把存在足够总资金推成第三方可使用其中borrower专属部分，是范围/必要条件错误。",
       "未观察到原先覆盖borrower资金的有效委托在转发中被更换；本次调用最初就欠缺处分范围。",
       alternatives=[{"obligation": "B4", "condition": "若明确把第三方使用drawableFunds的权限判断单独作为整个缺失单元，可给B4；本版固定整个支付准入单元，避免按每项条件拆单元。"}],
       limits=["资金账目并非任意都属于授权状态；本目标建立的是borrower对特定资金来源的处分边界，不是普通会计差错B1。"])
record("mimo-h2", "B3", "MIMOAutoAction.setAutomation / MIMOManagedAction.setManagement owner-or-proxy disjunction",
       "vaultOwner与caller proxy都真实返回zero，却因zero==zero被当作未来vault的所有权凭据。",
       "只有真实存在vault的owner或该owner登记proxy可管理；空记录不代表同一主体。",
       "两个zero是准确查询结果，不是错误恢复的owner或proxy事实。",
       "owner/proxy谓词遗漏vault已初始化条件，默认空值相等不建立主体关系。",
       "没有有效vault-owner授权先形成再被handoff破坏；最初比较就不能证明权限。",
       limits=["预写管理状态随后被真实vault使用是此错误准入的后果，不另计独立B1；listed manager条件仍须满足。"])
record("mimo-h4", "B2", "MIMOProxy non-owner selector extraction calldataload(data.offset) before guard and delegatecall(data)",
       "data长度为zero，恢复器却把bytes边界外的尾部S当作该data的selector；首次被认证的操作事实已错误。",
       "envoy只获得target T、selector S权限；授权与实际受委托bytes所代表操作必须一致。",
       "事实接口固定为selectorOf(actual data bytes)，越界calldataload产生不受data支持的selector，是B2。",
       "guard在被喂入真实selector时可正确比较权限；本witness不要求策略谓词另有错误。",
       "实际data从一开始就是empty；没有一份最初正确覆盖这些empty bytes的selector凭据，因此首因不是B6。",
       alternatives=[{"obligation": "B6", "condition": "若把外部另行批准的S作为已有效凭据，再把bytes映射看成交接，可描述绑定后果；本版以请求事实恢复接口为边界，不计独立B6。"}],
       assumptions=["非owner已持有对T的S权限，目标empty-data handler及后续owner不变式允许提交效果。"])
record("nftx-m15", "B3", "NFTXVaultFactory.assignFees zero-fee migration/default branch before five fee writes",
       "已存在的状态模式条件把两个合法zero fee当作任意caller可重置五项费用的例外，遗漏owner权限条件。",
       "同一工厂费用的常规setFactoryFees为onlyOwner；合法zero配置不是对无关caller的权限授予。",
       "当前fee值和caller事实可以全真。",
       "固定assignFees整体准入为单元，zero-state例外过宽；是真事实下错误Allow。",
       "没有先成立的owner命令在转发中被替换。",
       alternatives=[{"obligation": "B4", "condition": "若把zero-fee判断仅视作迁移业务前提、与actor授权单元分开，则public辅助入口完整缺actor依据；不把两种切面算成两个漏洞。"}],
       limits=["费用值是业务配置，不因被非owner重置就另记B1权限状态损坏。"])
record("olas-h2", "B2", "GnosisTargetDispenserL2.onTokenBridged -> _receiveMessage(relayer, configured l1DepositProcessor, data)",
       "本地relayer可真实，但代码把配置常量冒充payload的已认证L1来源；首次恢复的远端source事实缺乏该消息证据。",
       "L2 incentive instruction必须来自受信L1 processor；正常AMB receiveMessage读取真实messageSender，token relay来源并不等价。",
       "本地caller真实不等于远端processor真实；将常量放入已认证source槽位是初始不保真。",
       "共同_receiveMessage在真实L1 source下的两地址比较可正确；不应把错误输入再算独立B3。",
       "攻击者token payload从未取得L1 processor认证，不能把本地relayer认证扩张成覆盖远端身份的有效凭据后再称B6。",
       assumptions=["可信配置OmniBridge/AMB按冻结传输模型运行，普通源链用户可携带callback data；不是直接伪造relayer msg.sender。"],
       limits=["仅Gnosis子系统目标；其余bridge语义和业务执行前提不由此证明。"])
uncovered("pooltogether-draw-h2", "RngRelayAuction.rngComplete admission before sequence update / prizePool.closeDraw / reward allocation",
          "公共callback绕过配置relayer这一完整授权来源；真实relayer本来会从已完成rngAuction提取结果。",
          "敏感RNG完成字段应来自配置relayer；public keeper可触发真实relayer，不等于任意caller可替代其数据。",
          limits=["攻击者参数不必逐个是假值；不能仅因payload由攻击者给定就自动记B2。序号、时间和可支付奖励等条件仍需满足。"])
record("pooltogether-prize-m6", "B3", "PrizePool.setDrawManager unconfigured/one-time admission branch",
       "drawManager==zero真实，但未配置状态被错误解释为任意caller均可领取管理角色；缺少合法deployer条件。",
       "部署/配置者保留选择draw manager的权限；原构造允许zero的bootstrap窗口不授权无关抢先者。",
       "未配置状态和msg.sender均可正确读取，无需伪造任何身份事实。",
       "固定一次性角色配置准入为单元，bootstrap模式例外遗漏actor条件，首选B3。",
       "未颁发给合法配置者的凭据被转发篡改；攻击者最初就不具备此配置权。",
       alternatives=[{"obligation": "B4", "condition": "若把one-shot latch仅作为状态前提，另划一个完整actor授权单元，则可称该单元缺失；保留这一切面不确定性。"}],
       assumptions=["给定版本部署时留下zero manager窗口；可信非zero初始manager部署没有该窗口。"],
       limits=["角色被未经授权安装是此准入错误后果；不是一个在正确授权更新下独立失败的B1。"])
record("rabbithole-h1", "B5", "RabbitHoleReceipt / RabbitHoleTickets.onlyMinter comparison -> mint / mintBatch gate",
       "msg.sender==minterAddress计算出正确false，却丢弃结果继续执行mint，Deny未阻断效果。",
       "两份modifier及所有mint入口明确要求配置minter；共享策略不是任意公共铸造。",
       "caller与minter地址均正确。",
       "固定比较表达式为predicate，其结果已正确；不能把被忽略的false再记为错误B3。",
       "同一仍适用的判定直接被忽略，不需要中间交接或参数改变。",
       alternatives=[{"obligation": "B4", "condition": "若完全不暴露已计算的判定、把整个modifier看成空gate，可作覆盖描述；本版保留predicate/gate接口，因此B5最直接。"}],
       limits=["mint产生的新余额/票据不自动构成独立B1。"])
uncovered("revert-lend-h4", "V3Utils.execute(tokenId,instructions) before position decrease/collect/proceeds routing",
          "直接execute路径完整缺少owner或有效active-vault命令依据，standing NFT approval只使utility能执行，并不授权任意触发者。",
          "executeWithPermit/正常owner路径和真实修复_validateCaller所保留的owner、受控receive、活动vault变换边界。",
          assumptions=["victim NFT仍由用户持有且给utility的approval有效；排除utility合法receive/活动vault变换上下文。"],
          alternatives=[{"obligation": "B3", "condition": "若把下游NFT对utility的真实approval纳入同一上游调用者准入谓词，可称其错误扩张委托范围；首选入口缺完整用户命令单元的B4。"}])
record("stader-h1", "B1", "VaultProxy constructor establishes shared implementation storage; initialise AlreadyInitialized gate",
       "共享implementation的合法部署本应产生永久锁定的自身初始化状态，却留下isInitialized=false；既有initialise门随后对这份错误初始状态正常放行。",
       "共享implementation自身不可被外部初始化，与新clone独立零存储的一次合法初始化必须分开。",
       "读取implementation的false latch是准确事实，非恢复器伪造。",
       "initialise对错误初始状态的判断不满足B3正确授权状态前提；首因在部署初态。",
       "实现/clone存储上下文需保持区分，但本witness无需先有一份有效初始化凭据在handoff中变化。",
       alternatives=[{"obligation": "B3", "condition": "若把implementation模式应永不开放直接编码为initialise模式策略，可称模式判定错误；本版以构造输出的授权初态为显式checkpoint。"}],
       assumptions=["按给定版本新部署共享implementation；历史删除代码影响使用双方相同pre-EIP-6780环境。"],
       limits=["新clone合法初始化并非漏洞；历史selfdestruct影响条件不能外推到当前fork。"])
record("stader-m1", "B1", "StaderConfig.updateAdmin(A): grant -> setAccount(ADMIN,A) -> revoke(oldAdmin)",
       "合法当前admin以有效相同地址更新，grant为no-op却随后撤销同一地址的角色，提交后ADMIN map与DEFAULT_ADMIN_ROLE不一致。",
       "正确授权的管理员切换应维持map与实际角色一致；相同值应安全保留或原子回滚。",
       "owner/map/role查询无须失真；真实状态本身被合法更新算法破坏。",
       "入口已有正确role认证且输入合法；不是错误放行非admin或遗漏一个必要actor条件。",
       "不是凭据在外部handoff中被篡改，而是grant/revoke授权状态演化顺序出错。",
       propagated=[{"obligation": "B7", "status": "conditional_same_cause_consequence", "condition": "受影响A按规范应保留admin能力，且没有其他已支持的合法恢复路径可完成该操作。", "rationale": "后续管理员行为可能不可达；若另有合法恢复路径，不能仅由一次直接调用被拒就宣称全局B7成立。"}],
       limits=["这与无guard setter不同：合法授权、有效输入也触发状态损坏，故B1是独立直接失效。"])
record("wildcat-h3", "B7", "borrower -> WildcatMarketController public interface -> onlyController setMaxTotalSupply/closeMarket",
       "Market的controller身份门本身正确，但原controller既无相应wrapper，也无通用合法转发路径，required borrower操作不可达。",
       "沿用已资格确认的借款人capacity/close支持承诺；两步真实修复添加onlyBorrower/onlyControlledMarket wrapper，未把Market改成任意公开。",
       "caller、borrower、controller与受控Market事实可准确。",
       "onlyController拒绝borrower直接调用是正确策略；问题不是应放行borrower伪装为controller。",
       "缺的是发起合法命令的路径，未发生有效凭据已发出却在handoff中改变。",
       basis_kind="source_supported_required_behavior", assumptions=["对应Market业务状态允许capacity更新/关闭；只证明存在合法完成路径的义务，不宣称调度下最终完成。"],
       limits=["准入依赖Required(q)的真实设计承诺，不能把每个抽象Allow都当成必须有公开API。"])
record("yaxis-m13", "B3", "Controller.addStrategy/removeStrategy existing onlyStrategist and strategy checks",
       "caller是真strategist、strategy可合法登记，但谓词遗漏governance指定allowedVaults范围。",
       "Manager.setAllowedVault为governance-only，reorderStrategies已有相同vault范围边界。",
       "strategist、vault与strategy事实无须恢复错误；未读取缺省事实本身不自动成为B2。",
       "现有策略操作授权单元遗漏一项vault域必要条件，按冻结单元规则为B3，不能按每个require另造B4。",
       "没有已成立的allowed-vault凭据在传递后换vault；同一真实vault在入口就未受scope约束。")

# DC primary targets; aliases use the stable original family, not the merged slug.
record("tsuruwrapper", "B5", "onERC1155Received: predicate(msg.sender==configuredToken) -> return-or-mint branch",
       "固定真实caller相等式为predicate，正确Token分支提前return，不同caller分支mint；门分支反转。",
       "只有配置ERC1155的真实资产receipt才可发行wrapper，id/max-supply限制不替代asset-source权限。",
       "msg.sender及token ID可准确；fake receipt不必先把msg.sender伪装为真实token。",
       "在固定相等predicate/gate接口下，比较结果本身正确，B5更直接；若把整个if当predicate可给B3替代切面。",
       "首次对receipt来源的门处理即错误，没有最初有效asset receipt的交接损坏。",
       alternatives=[{"obligation": "B3", "condition": "若策略谓词整体定义成if结构所输出的Allow/Deny，反转会归B3；不把两者视为独立漏洞。"}],
       limits=["合法单receipt未mint是同一反向门的可用性后果；尚未独立证明不存在其他支持路径，故不无条件另记B7。"])
uncovered("gym-network", "SinglePool.depositFromOtherContract before _autoDeposit principal credit; genuine Bank claimAndDepositSinglePool",
          "缺失onlyBank的直接路径允许调用者绕过Bank真实转token和结算上下文，独立声明本金。",
          "owner配置的Bank能力以及完整Bank流程先转相同amount再登记的源码；普通用户仍可触发完整Bank流程。",
          assumptions=["SinglePool已激活且vaultContractAddress为可信Bank；实际提现还须余额与锁期等条件。"],
          limits=["不把任意本金账本直接叫B1权限状态；未授权登记是入口B4的后果，不能与其重复计根因。"])
uncovered("shadowfi", "public burn(account,amount) -> internal _transferFrom(account,DEAD,...)",
          "burn绕过外部transferFrom的owner-to-caller allowance依据，第三方账户扣款完全未被授权。",
          "self transfer与外部transferFrom的账户/allowance边界；burn不能因使用内部转移函数而免除该要求。")
uncovered("aurumnodepool", "changeNodePrice / changeRewardPerNode global setters before participant reward effects",
          "全局配置setter完整缺少指定管理权限，任意caller可改所有参与人的计价/奖励参数。",
          "节点池全局配置与参与者只能管理自身node行为的分工；冻结资格评审确认该管理边界。",
          limits=["reward率/price本身是业务配置；不能仅因为改后套利就将普通数值账目算B1。"])
uncovered("novo", "NOVO.transferFrom -> delegated-spend allowance unit commented out -> _transfer",
          "整个第三方allowance认证/消耗步骤被移除；余额、解锁与交易条件并不提供owner-to-caller委托。",
          "同一token的self transfer与delegated transfer语义、源码中被整体注释的allowance步骤。",
          alternatives=[{"obligation": "B3", "condition": "若把整个transferFrom所有分支作为一个已有授权predicate，亦可称缺allowance条件；本版把完整delegated-spend依据作为单元，不按单个业务检查虚构已有权限判断。"}])
record("ngfstoken", "B3", "delegateCallReserves one-shot proxy installation -> setProxySync -> library-only reserveMultiSync",
       "unused latch真实，却被当作任何caller可取得proxy的bootstrap例外，忽略合法配置者。",
       "proxy能够安装有余额同步权的library；一次性占位能力必须属于合法配置者，不能按先到先得授予无关主体。",
       "首次caller和latch事实都可准确；不因后续caller真成proxy就倒推B2。",
       "固定一次性proxy配置准入单元，bootstrap状态例外过宽，首选B3。",
       "本例不需要把一份原先合法的proxy证据在handoff时替换；其最初授予本就缺权限。",
       alternatives=[{"obligation": "B4", "condition": "若latch只算状态前提、actor单元另划，整个actor依据缺失；该粒度争议显式保留。"}],
       assumptions=["uniswapV2Dele仍false，后续参数满足正常library权限路径。"],
       limits=["后续onlyProxy/onlyLibrary可对被非法安装的真实状态正确执行；不另计B1或B2根因。"])
record("bgeotoken-bego", "B3", "mint -> signature-array length equality -> isSigners universal loop / isSigned",
       "空签名集合真实为空，所有签名均有效的全称循环真空成立，却缺少至少一个受认可签名的存在性条件。",
       "owner维护signers，mint需要其中至少一位批准；长度相等和无无效签名不等于有审批。",
       "没有把错误signature恢复成真实signer；零次循环不产生任何signer事实。",
       "完整签名准入单元中的量词/threshold错误，属于B3。",
       "不存在一份有效签名在转发后被截空；请求一开始就没有凭据。")
uncovered("simplepriceoracle-rikkei", "SimplePriceOracle.setOracleData(rToken,oracle) feed-authority write",
          "修改市场权威feed的setter缺少配置者授权，任意caller可选后续估值所信任的oracle。",
          "市场oracle选择是protocol配置权；不是每个调用者可为所有借贷账户选定数据源。",
          limits=["任意oracle返回自己的数值不等于B2事实恢复失真；直接失效是未授权信任源配置，非普通定价误差B1。"])
uncovered("safemoon", "public burn(from,amount) -> _tokenTransfer(from,bridgeBurnAddress,...)",
          "burn完全不要求from本人或授权spender；bridge burn目的地不授权任意人处分来源余额。",
          "同一token正常transfer/transferFrom的账户或allowance约束与所冻结holder权利命题。")
uncovered("dodo-vendingmachine", "DVM.init on an already authorized-initialized pool before asset/config writes",
          "已完成初始化后的公开init路径缺整套生命周期准入依据，可以再次覆盖资产身份；并非在正确授权init下仅更新算法算错。",
          "factory原子clone+init的合法建立流程与已初始化实例不可被无关caller重配的冻结命题。",
          alternatives=[{"obligation": "B3", "condition": "若把init整体实现当成恒Allow准入predicate，则漏initialized条件可表达B3；本版将完全缺失的一次性生命周期门记为B4。"},
                        {"obligation": "B1", "condition": "只有另固定‘合法首次init必须消耗one-shot authority’为独立状态更新接口，才可把未记录消耗当B1；不能把随后无权重写的结果自动再计B1。"}],
          assumptions=["目标是已完成合法首次init的实例；非尚未初始化独立部署或未知旧storage升级。"],
          limits=["flashloan callback中资产身份变化可另观察handoff后果；重初始化本身不以经济利润或回调重入为必要条件。"])
SPECS["dodo-vendingmachine"]["propagated_obligations"] = [{"obligation": "B6", "status": "conditional_same_cause_consequence", "condition": "在已确定借出资产的flashloan调用链内，callback重init把后续还款检验引用的资产改为另一token。", "rationale": "原先资产/还款范围在依赖使用点被替换；它是本入口缺失导致的特定下游绑定失败，不新增一个独立修复计数。"}]
SPECS["dodo-vendingmachine"]["boundary_rationale"]["B6"] = "普通重复init无需handoff；若选flashloan上下文，借出时确定的真实资产在callback后被替换，可记同因传播B6，不能据此掩盖最初公开重配入口。"
for alias, checkpoint, reason in [
    ("morphtoken", "Owned.owned ordinary public method -> onlyOwner blacklistAccount/mintTokens", "小写owned不是构造函数，公开路径完全缺少当前owner授权就重新安装owner。"),
    ("bombba", "BOMBBA.quaker(wallet) -> owner/ownerWallet/supply writes", "普通public quaker无条件重写owner和分配，绕过已有onlyOwner ownership-transfer路径。"),
    ("cryptbond", "Cryptbond.ToOwner / Mining24 -> owner/distribution writes -> onlyOwner withdraw", "公开普通方法完整缺少现有owner授权，重置管理权并随后通过真实onlyOwner。"),
    ("ercddatoken-ddq", "ERCDDAToken.owned after explicit constructor -> mintToken/freezeAccount", "显式构造早已建立owner，另一个普通public owned仍无授权重置owner。"),
    ("newinteltechmedia", "corrected e30a NewIntelTechMedia.NETM ordinary method -> owner assignment -> owner-only withdrawal", "NETM方法并非已部署合约的构造函数，普通caller无须授权即可反复重置既有owner。"),
    ("aurora-idxm", "Owned.setOwner under legacy default visibility -> fee/holding-period controls", "setOwner普通公开路径缺少onlyOwner，调用者可替换已建立的管理者。"),
    ("flix-linearvesting", "LinearVesting.init on initialized instance -> owner=_msgSender -> onlyOwner withdraw", "init缺少整体一次性/当前owner授权门，已初始化vesting仍可被无关caller重新配置。"),
    ("88mph-nft", "NFT.init on existing clone -> _transferOwnership(newOwner) -> owner-only mint/burn", "已初始化clone的公共init缺少整个生命周期准入门，任意caller可重新指定owner。")]:
    uncovered(alias, checkpoint, reason,
              "沿用已冻结的当前管理权/一次初始化命题及源码现有onlyOwner后续权限；正常部署/首次初始化不授予任何后来无关caller管理权。",
              limits=["非法owner改写会污染后续权限状态，但在本切面B1‘正确授权更新’前提已被破坏；不因此另计独立B1，也不把准确读取被污染owner称为B2。"],
              alternatives=[{"obligation": "B3", "condition": "如明确把无门入口建模为恒Allow的完整策略predicate，可给B3替代描述；本版首选整个caller/lifecycle授权依据缺失的B4。"}])
uncovered("the-sandbox-land", "public low-level _burn(from,owner,id) bypasses owner/operator burnFrom admission",
          "内部效果helper暴露公共入口，绕过正常burnFrom对调用者owner/operator的完整授权单元。from==owner只比较两个提供值。",
          "LAND所有者/有效operator才能销毁；正常burnFrom路径提供对应身份边界。",
          alternatives=[{"obligation": "B3", "condition": "若把低层_burn的相等比较作为整个准入谓词，可称其遗漏真实caller权限；首选旁路高层整个单元的B4。"}],
          limits=["canonical witness给两个参数都填真实victim，不必伪造owner事实；用该真事实不能推出caller有权。"])
uncovered("bancornetwork", "public TokenHandler.safeTransferFrom / safeTransfer / safeApprove bypass normal network path",
          "本应只通过用户绑定的网络业务路径调用的完整token-effect helper暴露到外部ABI，旁路完整用户命令授权。",
          "普通conversion路径把资金来源绑定msg.sender；给Network的standing allowance不是任意外部caller的资金处分权。",
          limits=["真实修复把helper变internal，不是给所有合法兑换加onlyOwner；下游token自身的allowance判断可完全正确。"])
record("anyswapv4router", "B2", "anySwapOutUnderlyingWithPermit: permit-call authentication claim before underlying transferFrom",
       "不实现permit的WETH9式fallback正常返回，被认证adapter当作本次permit已成立；初始请求没有相应签名授权证据。",
       "第三方划转需要真实本次请求授权；已有router allowance及任意token自称underlying关系不能替代该证明。",
       "固定事实接口为‘该permit已认证from的请求’，no-revert不足以支持该事实，是首次凭据恢复失真。",
       "若事实仅定义成callSuccess=true，随后将成功推为许可则可切成B3；可信bridge-token/underlying关系另须政策约束，不能默认接口自报即受信。",
       "旧allowance可以原本有效，却不曾是一份覆盖该攻击者请求的permit；它不是后来handoff中被改写的同一凭据。",
       alternatives=[{"obligation": "B3", "condition": "将原始事实边界收窄成EVM call-success、token地址与旧allowance，则从这些真事实推出新请求许可属于B3；不能声称接口切面天然唯一。"}],
       assumptions=["underlying有不验证permit的no-revert fallback，victim旧allowance与余额足够，其他桥接调用能完成。"],
       limits=["冻结命题包含受信token/underlying关系；本标注不凭fake token存在就另宣称已验证第二个独立信任注册缺陷。"])
record("time-tokenerc20", "B6", "Forwarder valid signer/nonce -> TokenERC20.multicall self-delegatecall -> ERC2771 _msgSender -> burn",
       "有效认证最初覆盖attacker signer；delegatecall替换data却保留trusted forwarder caller，使内层任意尾部变成victim身份。",
       "可信forwarder证明的请求签名主体必须保留到每个依赖的子调用；认证attacker不授权burn victim。",
       "内层_msgSender后来恢复出不受原签名支持的victim，是可定位的传播B2；外层签名恢复本身正确。",
       "self-burn对真实有效sender的策略可正确；不能把被破坏身份喂入后的正常判断算独立B3。",
       "有效凭据先成立，再在嵌套calldata/上下文handoff中改变其所声称主体，B6前提与依赖使用关系均可指出。",
       propagated=[{"obligation": "B2", "status": "same_cause_consequence", "condition": "内层子调用实际依赖外层forwarder认证。", "rationale": "外层真实signer与内层_claimed sender失配；同一个B6根因在恢复接口暴露为B2，不重复计漏洞。"}])
record("templedao-staxlpstaking", "B3", "migrateStake(oldStaking,amount): call selected migrateWithdraw -> _applyStake credit",
       "caller选择的oldStaking地址和其no-op调用成功可以都是真；准入仍把它当作受信旧仓及真实caller stake迁移，遗漏来源资格/背书条件。",
       "迁移信用必须来自受信旧staking源、实际迁出caller份额；任意外部callee的空返回不授予真实池资产索取权。",
       "本切面不把普通callSuccess误命名为已认证的stake receipt；首先区分原始真事实与被推导的背书。",
       "固定整个迁移信用准入单元，错误信任任意counterparty的执行作为充分依据，首选B3。",
       "该dummy source从未签发有效旧stake背书，不是原先真实迁移凭据在回调传递中被替换。",
       alternatives=[{"obligation": "B2", "condition": "若把migrateWithdraw adapter输出定义成‘已认证迁移完成/amount来源’，它初次输出虚假背书，可标B2；需显式声明这个事实接口。"},
                     {"obligation": "B4", "condition": "若认为迁移信用完全没有任何可信依据单元而只调用业务callback，可描述整个basis缺失；不据此拆成额外漏洞。"}],
       limits=["有余额可提款和一般业务可行性仍是完整经济效果前提；记账变化本身不另算B1。"])
uncovered("reaper-farm-reapervaultv2", "withdraw / redeem -> _withdraw -> _burn(owner,shares), transfer(receiver,assets)",
          "第三方owner-to-caller share allowance的完整授权/消耗步骤缺失，独立owner/receiver参数直接到burn与付款。",
          "self withdrawal与delegated withdrawal的资金权利边界；owner正有shares不授权无关caller指定receiver。",
          alternatives=[{"obligation": "B3", "condition": "如果固定整个ERC4626撤回准入为现有predicate，则可把遗漏caller/allowance条件归B3；本版将整个delegated-spend依据缺失归B4。"}])
record("quixotic-exchangev4", "B3", "fillSellOrder seller signature/order checks plus buyer balance/allowance -> buyer payment",
       "seller签名、buyer余额及allowance都可以真实，但单一卖方的同意不能授权指定buyer购买；既有交易单元遗漏buyer consent。",
       "交易双方独立授权；给exchange的旧allowance不是本次buyer购买承诺，支付工具可用性不等于用户命令。",
       "无需把seller伪造成buyer或恢复错误签名；角色事实本来不同。",
       "已存在订单授权单元缺另一参与方必要条件，错误主体组合推断属于B3。",
       "没有一份buyer购买凭据先成立后被handoff换人；buyer授权最初未取得。")
uncovered("liquidxv2zap", "LiquidXv2Zap.deposit(account,path,amount,...) before account transferFrom and swaps",
          "公共deposit完整缺少account本人或其具体投资委托的调用依据；把LP/refund退给victim也不构成其同意。",
          "standing allowance只让Zap可执行转账，不授权任意caller决定victim本次资产、路由、时点与数量。",
          alternatives=[{"obligation": "B3", "condition": "若把现有allowance视为同一准入谓词中已有的部分能力依据，可称错误扩张其scope；本版优先记录缺失的用户命令单元。"}])

# Secondary cases retain unresolved scope rather than becoming new AC positives.
record("superposition-h2", "B1", "OwnershipNFTs._transfer after legitimate transfer -> token-specific getApproved_ revocation",
       "合法NFT转移更新owner却未清除旧token-specific approval，授权状态不按转移撤销语义演化。",
       "已资格评审的组件目标要求单token批准随owner转移失效；仅对所声明Seawater环境契约成立。",
       "读取残留approval可准确，但权限状态已失效；不能据读取值为真就认为旧owner授权仍有效。",
       "后续策略在正确授权状态的前提已被破坏，首因不是一项独立B3。",
       "旧批准初始有效，若随后依赖它再次转移，失效批准的继续使用可观察同因B6；最直接修复点仍是转移时撤销状态。",
       propagated=[{"obligation": "B6", "status": "conditional_same_cause_consequence", "condition": "已完成的真实owner变更使旧token approval应失效，而后续效果仍依赖它。", "rationale": "合法颁发的批准在所有权变更后不应覆盖新的owner；不增加独立根因计数。"}],
       assumptions=["Seawater为资格复核所读的第一方实现，positionOwner/transferPosition语义及nft_manager配置正确。"],
       limits=["该Rust实现未进入Solidity检测输入，维持secondary/component-conditional资格。"])
record("mimo-m6", None, "Factory.deploy/deployFor owner proxy -> Registry currentProxy -> downstream initiator gate",
       "未确认所有Factory直接创建proxy都必须获得canonical Registry身份；暂不冻结直接失败标签。",
       "Factory确实创建owner proxy，但Registry另有正常canonical部署路径；所需Required(q)承诺尚未建立。",
       "创建出的owner、Registry缺少记录等事实可全真，没有必要推为事实恢复错误。",
       "只有规范明确应接受该非canonical实例，现有currentProxy主体选择才可视为错误拒绝。",
       "没有证明对所有Factory实例曾颁发canonical下游权限，因此不能凭登记不一致宣称有效凭据在handoff丢失。",
       alternatives=[{"obligation": "B7", "condition": "若Required(直接Factory创建的该proxy必须能完成对应下游动作)，且无等价合法恢复路径，可成立授权可达性缺口。"},
                     {"obligation": "B1", "condition": "若另有明确规范要求Factory创建就同步canonical Registry授权状态，才能把缺登记认作合法更新的B1。"}],
       limits=["secondary policy-unresolved；不由存在真实patch或能贴B标签倒推其为AC正例。"])


def ref(path):
    return {"path": str(path.relative_to(REPO)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def review_for(case):
    for reference in reversed(case["review_sources"]):
        path = REPO / reference["path"]
        data = json.loads(path.read_text())
        pointer = reference.get("json_pointer", "")
        if pointer:
            for part in pointer.strip("/").split("/"):
                data = data[int(part)] if isinstance(data, list) else data[part]
        if isinstance(data, dict) and data.get("case_id") == case["case_id"]:
            return data, reference
    raise ValueError("No source-qualified review for " + case["case_id"])


def main():
    registry_path = RUN / "evaluation/study-registry.draft.v3.json"
    prompt_path = RUN / "prompts/obligations-v1.txt"
    registry = json.loads(registry_path.read_text())
    main_cases, secondary = [], []
    used = set()
    for case in registry["cases"]:
        if case["cohort"] not in {"primary", "secondary"}:
            continue
        alias = case["case_id"] if case["corpus"] == "Code4rena" else case["classification_history"][0]["family"]
        spec = SPECS[alias]
        used.add(alias)
        review, review_reference = review_for(case)
        item = {"case_id": case["case_id"], "project": case["project"], "family": case["family"], "split": case["split"],
                "cohort": case["cohort"], "target_rule": case["target_rule"], **spec,
                "annotation_status": "source_supported_retrospective_preferred_cut" if case["cohort"] == "primary" else "secondary_scope_conditional_or_unresolved",
                "policy_basis": {"kind": spec["policy_basis_kind"], "explanation": spec["policy_basis_explanation"],
                    "source_review": review_reference, "applicability_assumptions": (case.get("preconditions") or []) + spec["extra_applicability_assumptions"],
                    "external_reference_status": "Only previously acquired source-qualified references are inherited; no new external rule verification or detector-output evidence was used.",
                    "prior_external_refs": review.get("evidence_refs", [])},
                "checkpoint_source_evidence": review.get("source_evidence", {}).get("buggy", []),
                "non_independent_consequences_rule": "Unauthorized state writes and downstream correct guards are not independent B1/B2/B3 failures. Propagated labels do not create extra findings.",
                "uncertainty": {"interface_cut_sensitive": bool(spec["alternative_interface_cuts"]),
                    "alternatives": spec["alternative_interface_cuts"], "limits": spec["annotation_limits"]},
                "reviewer": "assistant retrospective annotation; no human review"}
        for redundant in ["policy_basis_kind", "policy_basis_explanation", "extra_applicability_assumptions", "alternative_interface_cuts", "annotation_limits"]:
            item.pop(redundant, None)
        (main_cases if case["cohort"] == "primary" else secondary).append(item)
    assert len(main_cases) == 45 and len(secondary) == 2 and used == set(SPECS)
    assert {c["case_id"] for c in main_cases} == {c["case_id"] for c in registry["cases"] if c["cohort"] == "primary"}
    valid = {f"B{i}" for i in range(1, 8)}
    assert all(set(c["direct_obligations"]) <= valid for c in main_cases + secondary)
    assert all(c["boundary_rationale"].keys() == {"B2", "B3", "B6"} for c in main_cases + secondary)
    direct_counts = Counter(label for case in main_cases for label in case["direct_obligations"])
    artifact = {"schema_version": "target-obligations.v1", "created_at": datetime.now(timezone.utc).isoformat(),
        "annotation_type": "assistant retrospective evaluation-side explanatory variable",
        "not_detector_input": True, "not_user_classification_update": True, "not_independent_ground_truth_obligation_labels": True,
        "detector_outputs_accessed": False, "validation_outputs_accessed": False, "model_invoked": False,
        "human_review_performed": False, "registry": ref(registry_path), "obligations_definition": ref(prompt_path),
        "conventions": [
            "Fix the stated operation/state/fact/gate/handoff checkpoint before assigning a direct label; interface-dependent alternatives are recorded, not silently counted as additional defects.",
            "B2 recovers an unsupported claimed fact; B3 makes the wrong decision under true facts/correct authority state; B6 starts with valid evidence and loses its covered identity/resource/scope at dependent use. A true EVM call-success fact is not automatically an authenticated credential.",
            "B4 omits an operation-level authority unit; B3 omits a condition inside an existing admission policy. State-only bootstrap/default branches remain explicitly cut-sensitive.",
            "B1 requires a genuine initial-state or legitimate-update integrity failure; corrupt authority state caused solely by unauthorized entry does not establish a second independent B1.",
            "B5 assumes a fixed predicate/gate interface. Reversed predicate semantics can be B3 under a different cut; an ignored correct decision is B5 under this cut.",
            "B7 requires Required(q), business/environment prerequisites and absence of any legal supported completion path. A failed direct call alone is insufficient; propagated B7 conditions remain explicit.",
            "This annotation knows the historical target and fix from source acquisition. It is retrospective interpretation, not blind discovery, a taxonomy-coverage proof or a detector-success claim."],
        "summary": {"primary_cases": len(main_cases), "primary_families": len({c["family"] for c in main_cases}),
            "secondary_cases": len(secondary), "primary_preferred_direct_counts": dict(sorted(direct_counts.items())),
            "primary_cases_with_interface_alternatives": sum(c["uncertainty"]["interface_cut_sensitive"] for c in main_cases),
            "counting_warning": "Counts describe preferred retrospective cuts only. Conditional propagation and alternative cuts are not additional vulnerabilities or independent positive cases."},
        "cases": main_cases, "secondary_cases": secondary, "generator": ref(Path(__file__).resolve())}
    with OUT.open("x") as stream:
        stream.write(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"path": str(OUT.relative_to(REPO)), "sha256": ref(OUT)["sha256"], "summary": artifact["summary"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
