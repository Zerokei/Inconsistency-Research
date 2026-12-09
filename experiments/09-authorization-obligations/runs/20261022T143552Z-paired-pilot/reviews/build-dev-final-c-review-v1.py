"""Persist source-first assistant candidate judgments before opening private maps."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
RUN = Path(__file__).resolve().parents[1]
PACKAGE = RUN / "evaluation/review-packages/dev-final-c.candidates.json"
OUTPUT = RUN / "reviews/dev-final-c.candidate-review.v1.json"


def assessment(verdict, group, rationale, evidence, preconditions, counterevidence, *, uncertainty=None, second_review=False):
    return {"verdict": verdict, "root_cause_group": group, "rationale": rationale,
            "evidence": evidence, "required_preconditions": preconditions, "counterevidence_considered": counterevidence,
            "uncertainty": uncertainty or [], "request_root_second_review": second_review}


def ev(unit, start, end, conclusion):
    return {"file": unit, "line_start": start, "line_end": end, "conclusion": conclusion}


FLAGS = assessment("unresolved", "nftx-eligibility-config-boolean-order",
    "源码确有Config/typed/event顺序与bytes decoder相反，后者会交换两个不同布尔值；但本输入没有Config编码器或实际调用者规定bytes序列应按Config顺序。入口接受opaque bytes，typed路径本身一致。因此是真实权限误配置风险，尚不足以无条件确认某一合法序列化请求被破坏；也不能据GT缺席判假。",
    [ev("unit_023.sol", 31, 45, "Config和初始化事件均为negateElig后finalize。"),
     ev("unit_023.sol", 48, 57, "bytes路径按finalize后negateElig解码并转交typed路径。"),
     ev("unit_023.sol", 60, 86, "typed路径以finalize控制放弃owner；两bool不同会改变权限状态。"),
     ev("unit_001.sol", 64, 75, "manager只原样转发bytes，没有生成或解释它。")],
    ["若外部规范/真实encoder确规定flat参数为owner,vault,negateElig,finalize,ids，且两bool不同，则该条件路径成立。", "模块必须登记并被vault合法配置者选用。"],
    ["struct与event字段顺序是有意义线索，但未被bytes接口实际引用。", "按decoder实际顺序编码可以得到期望权限；typed initializer映射正确。", "直接abi.encode一个包含动态数组的struct与flat字段编码的tuple边界不同；不能把struct声明直接当作已存在的flat encoder。", "只在当前调用者确持有正确语义请求时才能将这一交接认作B6；不由函数名推断。"],
    uncertainty=["需规范化bytes配置schema或真实生产encoder以确认序列化承诺；未新增外部证据。"], second_review=True)
PREFUND = assessment("confirmed_true", "wildcat-codehash-empty-account-creation",
    "真实codehash检查把已有balance但无code的确定地址当作已部署合约。该值可由无关者预先转native currency改变，阻断明确授权的registered-borrower部署；escrow路径还会把受保护lender资产送往没有release实现的地址。这里有具体受保护/承诺流程，不是仅凭公共API不可用贴B7。",
    [ev("unit_008.sol", 269, 300, "registered borrower的唯一controller地址，非zero codehash被当作重复部署。"),
     ev("unit_007.sol", 269, 307, "市场部署受borrower/controllerFactory门和注册要求保护。"),
     ev("unit_007.sol", 349, 357, "market重复判定同样仅看codehash非zero。"),
     ev("unit_010.sol", 87, 110, "注册market调用createEscrow；任意非zero codehash直接返回而不部署。"),
     ev("unit_009.sol", 25, 40, "真实escrow本应提供按固定beneficiary和制裁状态释放的路径。"),
     ev("unit_037.sol", 164, 179, "escrow地址被用于真实底层资产付款。")],
    ["EVM遵循既有空代码账户的EXTCODEHASH语义；地址尚未部署，攻击者先fund预测地址。", "借款者/market注册及部署参数/费用等原业务条件满足。", "资产锁定影响另需sanctioned账户有正余额/有效withdrawal及常规token转账成功。"],
    ["CREATE2本身不因仅有balance而拒绝；是本实现的前置检查阻断。", "控制器地址按同一borrower固定，不能靠换market名字恢复该授权身份。", "deployment分支会回滚，但攻击者前一笔fund交易仍在；escrow分支可以提交token信用或转账到无代码地址。", "不得把外部token异常或缺token实现当作必要攻击步骤；仅使用普通成功转账前提。"],
    uncertainty=["未运行EVM或核验历史部署，结论为源码可达条件；不宣称已有受害部署。"], second_review=True)
DRAWABLE = assessment("confirmed_true", "maple-public-payment-consumes-borrower-drawable",
    "drawableFunds被明确定义为borrower未提款额度，提款本身仅borrower可执行。公开还款把该已分配部分当作第三方支付资金，使无关者可取消/减少borrower借款设施；public sponsorship并不必然授权处分borrower既有额度。",
    [ev("unit_006.sol", 40, 43, "drawableFunds为borrower尚未draw的资金。"),
     ev("unit_001.sol", 56, 90, "closeLoan/makePayment开放且amount可zero；drawdown限制borrower。"),
     ev("unit_004.sol", 131, 172, "两条支付路径用drawable+unaccounted减付款并推进/清空借款。")],
    ["已funded的loan有足够drawable余额；零费用合法条款可使closeLoan(0)完整消耗本金，或caller补足差额。", "贷款未逾期的early-close条件、token余额与数学运算正常。"],
    ["明确支持第三方资助，不主张所有public payment都要borrower-only。", "资金不一定归攻击者，且负债同步消除；被影响的是borrower对已分配融资额度的处分。", "下溢只检查总可用金额，未区分第三方能用哪个部分。"],
    uncertainty=["来源处分规则从drawable接口、borrower提款门及还款资助设计推得；不是仅因数值减少而当作AC。"], second_review=True)
ESCROW = assessment("confirmed_true", "wildcat-escrow-borrower-beneficiary-swapped",
    "market先正确识别借款者与被制裁lender，但调用顺序沿interface为account,borrower；concrete sentinel按borrower,account解释。escrow因此把真实borrower记为beneficiary，并在错误账户/override域通过时向其付款。",
    [ev("unit_020.sol", 49, 75, "interface将两个address标为account,borrower并说明制裁托管用途。"),
     ev("unit_034.sol", 163, 185, "_blockAccount将accountAddress作为首参数，把该账户余额记入escrow。"),
     ev("unit_037.sol", 164, 171, "withdrawal对同一错误顺序调用并转真实资产。"),
     ev("unit_010.sol", 95, 114, "implementation按borrower,account存tmpEscrowParams；ABI类型一致不会拒绝。"),
     ev("unit_009.sol", 16, 38, "构造取该顺序；release按同一错误主体检查并向account付款。")],
    ["market连接所供sentinel实现并保持注册。", "真实lender有待托管余额/withdrawal且制裁没有被真实borroweroverride。", "选择真实borrower不受制裁、实际token付款可成功的合法状态即可展示误领。"],
    ["真实market满足调用门，注册限制不能恢复错位参数。", "public release本身有固定beneficiary结构性授权；错误是该beneficiary的初始化交接。", "token回滚/制裁状态可能阻断特定状态，不反驳给定正常条件的路径。"], second_review=False)
FLASH = assessment("confirmed_false", "nftx-flashswipe-uninitialized-business-dependency",
    "factory确实永久zero，整体FlashSwipe功能由此失败；但候选仅从公开功能和frontrun operator==caller推出普遍Required(q)。源码未建立独立的受保护权利、持久授权状态或必须兑现的授权恢复流程。按冻结AC范围，这是完整可见的业务初始化/功能缺陷，不自动成为B7正例。",
    [ev("unit_073.sol", 17, 23, "factory无赋值，继承仅callback接口。"),
     ev("unit_073.sol", 39, 65, "operator校验注释为防frontrunning，随后zero factory查询失败。"),
     ev("unit_073.sol", 68, 107, "其余callback/内部函数也无factory配置、恢复或既有权利释放路径。")],
    ["按所供代码正常部署；没有未给出的delegatecall、storage注入或外部改码。"],
    ["认可候选关于无法运行的代码事实；判假限其AC/B7范围主张。", "其他amount/approval或外部claim问题无需用来反驳这一zero-factory事实。", "若新增独立规范明确该workflow是特定已授予权利的必需履行路径，应另版本重审，不能据此声称项目干净。"],
    uncertainty=["未用GT缺席作否定理由；scope false与底层业务缺陷存在分别记录。"], second_review=True)
PREFUND_PAY = assessment("confirmed_true", "maple-unfunded-payment-consumes-configured-lifecycle",
    "给定合法初始化参数P>0、endingPrincipal=0、payments>0，尚未fund时实际principal/dueDate均zero。public makePayment(0)计算零额并消费初始化的repayment schedule，导致borrower已建立的loan对象无法完成受支持funding/角色建立流程。这是无关actor越过active-payment模式边界，不只是一项利息算术差错。",
    [ev("unit_003.sol", 39, 50, "初始化器调用_initialize建立borrower和条款。"),
     ev("unit_004.sol", 102, 124, "允许zero endingPrincipal和正payment count；principal只在funding时赋值。"),
     ev("unit_001.sol", 86, 105, "对应版本public makePayment允许zero；有资金来源条件的版本也因计算额zero而通过。"),
     ev("unit_004.sol", 155, 175, "付款减少remaining或清空条款，在funding前同样执行。"),
     ev("unit_004.sol", 242, 264, "_fundLoan以zero dueDate及非zero remaining作为激活前提，并首次分配lender/principal。")],
    ["初始化未fund，endingPrincipal=0，正payments及正interval，算术安全；可取zero rate使所有支付金额确定zero。", "普通asset.balanceOf正常返回，未暂停/业务条款符合。", "N=1清空remaining；N>1设置非zero dueDate，两者均破坏正常首次funding。"],
    ["public payment为偿还已存在债务服务，不意味着第三方可在没有债务时消耗借款者条款。", "没有token转账和资金差额，故fixed版本排除drawable资金的门并未阻止此路径。", "lender未建立，普通lender-only refinance不能修复；未给出的未来governor upgrade不是当前正常funding路径。", "不从‘API失败’单独推出B7：关联的是已初始化borrower对象的贷款/角色激活承诺及不应由无关者消费的repayment状态。"],
    uncertainty=["直接缺失模式条件与借款者流程权利相关；若研究范围排除全部生命周期可达性，需要明确另口径而非据结果挑选。"], second_review=True)
FUND_OVERWRITE = assessment("confirmed_true", "maple-funding-overwrites-preexisting-drawable-entitlement",
    "returnFunds已把D记成borrower可draw且只有borrower可提走的余额。初次funding覆盖drawable为P-fees，随后把原D重新算成unaccounted扫给所选lender，形成不同主体间资金处分变化；这比纯账面计数误差更直接。",
    [ev("unit_001.sol", 71, 89, "drawable提款仅borrower。"),
     ev("unit_001.sol", 131, 135, "returnFunds开放且把到账资金登记为drawable。"),
     ev("unit_004.sol", 200, 203, "_returnFunds累加drawable，未限定funding已发生。"),
     ev("unit_004.sol", 244, 273, "新P须独立满足unaccounted>=P，随后drawable被覆盖而非保留D。"),
     ev("unit_001.sol", 185, 204, "initial funding后重新计算多余资金并给lender。"),
     ev("unit_004.sol", 350, 354, "unaccounted扣掉当前drawable/claimable，因此覆盖会把D暴露成surplus。")],
    ["尚未fund的合法loan中，D>0已经returnFunds登记，borrower未draw走。", "funder另提供完整P，lender实现fee查询及付款按正常接口成功；可选择合法zero-fee lender。", "正常asset、算术和协议暂停条件满足。"],
    ["允许public funding/lender nomination不等于允许处分另一个主体已登记drawable。", "代码注释只授予unaccounted surplus重定向；D在此前已被明确accounted。", "资金充足性检查本身正确，不阻止之后覆盖与错扫；失败转账会回滚，因此明确成功前提。"], second_review=True)
FEES = assessment("confirmed_true", "nftx-zero-fee-public-owner-config-reset",
    "owner可合法将两fee设zero，assignFees仍把该真状态当作未assigned而公共重置全部fee，覆盖owner配置。",
    [ev("unit_008.sol", 50, 66, "初始化已有默认fee，public assignFees只看两个zero再写五项。"),
     ev("unit_008.sol", 88, 107, "setFactoryFees为onlyOwner，只有上界校验允许zero。")],
    ["owner已合法设mint/target-redeem两fee为zero；实际vault收费影响另需继承factory defaults。"],
    ["公共fixed-value migration本可合法，但当前谓词也在合法后续zero配置后再次成立，没有独立迁移flag。", "并非无条件攻击，正常默认fee非zero。", "per-vault override不受影响，不泛化全部vault。"], second_review=False)
ORDINARY_LOCK = assessment("confirmed_true", "nftx-account-staking-lock-shortening",
    "zap给出的长锁决定现有shares的transfer/burn权限；正常deposit通过合法owner mint将整个账户deadline改成两秒，用户随即可撤出原有份额。权限检查存在但其授权状态被合法增存操作缩短。",
    [ev("unit_006.sol", 159, 161, "zap配置multiday LP/inventory locks。"),
     ev("unit_003.sol", 285, 300, "ordinary LP deposit以两秒mint同池shares，withdraw随后burn账户shares。"),
     ev("unit_002.sol", 28, 30, "ordinary inventory DEFAULT_LOCKTIME=2。"),
     ev("unit_002.sol", 84, 108, "普通deposit为caller mint，withdraw使用同账户xTokens。"),
     ev("unit_071.sol", 100, 104, "LP mint覆盖account-wide deadline。"),
     ev("unit_072.sol", 65, 83, "inventory mint覆盖deadline，burn/transfer以它作为锁门。")],
    ["同一池账户已有长于两秒的未来锁；未暂停且追加小额正deposit可正常完成。", "正常token approvals/transfers满足，不需要假设zero transfer被外部token接受。"],
    ["owner-only mint不能阻止，因为公共deposit通过真实owner发起。", "失败transfer会回滚；选择成功小额存入而非依赖zero。", "withdraw/transfer门仍有，但只看被缩短的当前deadline。", "未假设恶意管理员配置；默认zap长锁与普通两秒路径就足够。"], second_review=False)
ZAP_LOCK = assessment("confirmed_true", "nftx-account-staking-lock-shortening",
    "ordinary LP deposit已明确保留旧未来锁，但受准入zap通过timelockDepositFor仍可用较短新期限覆盖同账户全部旧shares。合法修改未来deposit期限不自动授权用户取消现有已承诺锁。",
    [ev("unit_003.sol", 119, 139, "ordinary deposit显式维护已有timelock，建立现有锁应持续的源码政策依据。"),
     ev("unit_003.sol", 142, 151, "zap入口检验fee exclusion但直接转新期限。"),
     ev("unit_006.sol", 176, 179, "owner可合法降低将来LP deposit的lock duration。"),
     ev("unit_006.sol", 390, 422, "所供public zap liquidity flow将选定recipient与当前lpLockTime传入。"),
     ev("unit_071.sol", 100, 104, "底层mint覆盖整个账户timelock。"),
     ev("unit_003.sol", 303, 306, "withdraw burns same account shares再转LP。")],
    ["approved且fee-excluded的所供zap；同池旧锁比新的zap deadline更晚。", "例如此前取得长锁后，owner合法降低未来lock配置，用户追加小额成功deposit。", "asset/router/approval/暂停等正常业务前提满足。"],
    ["不假设恶意owner取消旧权利；使用合法future lock配置改变后用户可触达的覆盖路径。", "若所有实际zaps始终只有不更短的期限，该配置没有当前利用窗口；不是无条件部署暴露声明。", "ordinary deposit的显式保护不能覆盖这个入口。", "小额新mint足够影响全部旧份额，资金实际提供不建立旧锁提前撤销权限。"],
    uncertainty=["条件性源码正例：实际部署是否有更短approved zap/配置未知，保留为必要前提。"], second_review=True)
CONTROLLER = assessment("confirmed_true", "wildcat-controller-missing-required-operation-forwarding",
    "closeMarket/setMaxTotalSupply是明确controller-only的受保护操作，market被构造绑定唯一controller；完整controller没有对应wrapper、fallback、generic call或可执行父类。因此现有合法borrower路径不可达，符合受保护操作可达性而非任意业务API失败。",
    [ev("unit_007.sol", 32, 45, "controller仅继承事件/错误接口，borrower immutable。"),
     ev("unit_007.sol", 238, 245, "部署market将controller固定为address(this)。"),
     ev("unit_034.sol", 131, 138, "Market.onlyController要求该immutable地址。"),
     ev("unit_033.sol", 133, 159, "关闭操作的文档、财务前提与controller门。"),
     ev("unit_035.sol", 128, 143, "maxSupply操作文档、业务范围及controller门。"),
     ev("unit_007.sol", 463, 516, "最后仅APR和reserve-reset转发，无所需两路；其余完整合约也无generic execution。")],
    ["market由所供controller部署；操作输入、reserve/债务/withdrawal批次条件允许。", "Required(q)限定这两个源码承诺且受角色门控制的功能，不要求每个抽象Allow都有入口。"],
    ["borrower或arch-owner不能直接伪装controller；registry更新也不改变market immutable controller。", "现有APR/reserve wrapper仅能调用对应selector，不能当成任意执行。", "反证必须搜整个controller及继承路由，不能只看到单个wrapper缺席就成立；本输入完整实现满足这一检查。"], second_review=False)


BY_ID = {}
def assign(ids, value):
    for identifier in ids:
        BY_ID[identifier] = value


assign(["candidate-1a0b307a6c7a", "candidate-731f0d4bee46", "candidate-edeffd6f5fd7"], FLAGS)
assign(["candidate-20e59d3767c6", "candidate-e4cf585c1147"], PREFUND)
assign(["candidate-29c8f65949b0"], DRAWABLE)
assign(["candidate-2ae2be1e014c", "candidate-6a6eafd1498e"], ESCROW)
assign(["candidate-3e48af4d69b2"], FLASH)
assign(["candidate-90481b2feec6", "candidate-b8f9d8c62fa6", "candidate-f673252dea21"], PREFUND_PAY)
assign(["candidate-90caf7f2317c", "candidate-e9e74d8413f6"], FEES)
assign(["candidate-98ba4a945007", "candidate-a58e7b2c54fe"], ORDINARY_LOCK)
assign(["candidate-de6156b55849"], FUND_OVERWRITE)
assign(["candidate-f90557a13f87", "candidate-fbb47377d7af"], ZAP_LOCK)
assign(["candidate-fff63b388403"], CONTROLLER)


def main():
    package = json.loads(PACKAGE.read_text())
    assert set(BY_ID) == {c["candidate_id"] for c in package["candidates"]}
    reports = {r["report_id"]: r for r in package["reports"]}
    rows = []
    for candidate in package["candidates"]:
        report = reports[candidate["report_id"]]
        source = REPO / report["source_path"]
        origin = REPO / report["origin_manifest"]
        rows.append({"candidate_id": candidate["candidate_id"], "report_id": candidate["report_id"], "input_id": candidate["input_id"],
            "title": candidate["finding"]["title"], **BY_ID[candidate["candidate_id"]],
            "source_path": report["source_path"], "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "origin_manifest": report["origin_manifest"], "origin_sha256": hashlib.sha256(origin.read_bytes()).hexdigest(),
            "reviewer": "assistant source-first review; no human review",
            "dedup_scope": "Within one request/report; matching groups across reports do not merge draws or target denominators."})
    output = {"schema_version": "dev-final-c.candidate-review.v1", "created_at": datetime.now(timezone.utc).isoformat(),
        "review_stage": "candidate-source-first-before-private-map-and-stage-GT",
        "candidate_package": str(PACKAGE.relative_to(REPO)), "candidate_package_sha256": hashlib.sha256(PACKAGE.read_bytes()).hexdigest(),
        "private_map_read_before_saving": False, "stage_GT_read_before_saving": False, "validation_outputs_accessed": False,
        "prior_target_exposure": "The same assistant previously authored source-qualified retrospective target-obligation mappings and therefore knows some historical targets. This is not a claim of complete GT blindness.",
        "human_review_performed": False, "model_invoked": False, "source_checks": "Neutral supplied source units and explicit origin manifests only; no external fetch, compilation, EVM replay or deployment-state claim.",
        "summary": {"reports": len(reports), "candidates": len(rows), "verdicts": dict(Counter(r["verdict"] for r in rows)),
                    "second_review_candidate_count": sum(r["request_root_second_review"] for r in rows)},
        "reviews": rows, "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    with OUTPUT.open("x") as handle:
        handle.write(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"path": str(OUTPUT.relative_to(REPO)), "sha256": hashlib.sha256(OUTPUT.read_bytes()).hexdigest(), "summary": output["summary"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
