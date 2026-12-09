"""Render the research walkthrough and link its examples to the current results."""
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlencode


VISOR = "dc-eth-0xc9f27a50f82571c1c8423a42970613b8dbda14ef-01-report/AC-EOA-DEPOSIT-CONSENT-01"

# Each witness links to a specific positive root, including post-evaluation admissions.
# In order: witness, rule, explanation of the witness, legitimate comparison.
RULES = {
    "substep": ("12", "父入口 f 在同一合约内调用 g。独立进入 g 能提交同一效果 E，同时跳过 f 为 E 落实的约束 P。",
                "LeetSwap 的费用划转可以脱离产生费用的交易单独执行。", "子入口独立验证同一笔费用时，公开调用仍可合法。"),
    "cross": ("109", "生产路径 A.f 调用同一实例的 B.g。独立调用 B.g 可提交 E，却跳过该效果必需的上游授权、付款或配套记账。",
              "MIMO 的 Factory 可以完成部署，但 Registry 未登记新代理，后续合法调用可能失败。", "下游能核验绑定本次操作的等价凭据时，可以有多个合法来源。"),
    "pair": ("82", "两个独立入口操作同一业务对象。若参照入口对主体 s 的策略 P 也适用于另一入口，而后者允许违反 P 的同类效果，则两条路径授权不一致。",
             "Ethena 的提款路径检查调用者和接收者，遗漏实际份额持有人的赎回限制。", "对象、主体或业务阶段不同时，两条路径可以采用不同权限。"),
    "role": ("38", "身份检查使用持久字段 R。若未经任命者能将 R 改为其选择的身份，后续检查便接受未经授权的主体。",
             "ROIToken 的所有权移交入口可改写后续 onlyOwner 实际读取的身份。", "当前管理者依协议完成交权属于合法角色变更。"),
    "business-config-address": ("37", "协议将持久字段 T 用作后续业务调用的合约地址。无配置权者能指定 T，并因此改变协议实际信任的实现。",
                               "Rikkei 的价格读取依赖可被改写的预言机地址。", "只用作转账收款人的地址，需要另行判断收款权。"),
    "forward": ("173", "主体 s 可决定中介 B 执行的下游调用；调用以 B 的资产或权限提交 E，而 s 缺少指示 B 执行该效果的授权。",
                "Yield 的批处理路由可以动用用户曾经授给 Router 的额度，外层指令缺少对应授权。", "签名绑定调用目标、业务参数和本次执行时，可以允许代为提交。"),
    "identity": ("69", "业务效果 E 依赖外部合约 C 的身份或证明。若调用者能选择未经认证的 C，且其返回或行为足以促成 E，则身份约束不足。",
                 "Visor Finance 的存款合约接受参数 from 指定的钱包为自己的身份作证。", "登记或实例绑定能独立证明 C 有权为该对象作证时，应接受其证明。"),
    "guard": ("96", "源码表达身份谓词 P，并将效果 E 交给受保护入口。若存在 P 为假、调用仍成功且 E 生效的路径，则鉴权未能拒绝该请求。",
              "Lybra 的角色查询返回 false 时，修饰器仍继续执行配置写入。", "角色查询内部会回滚，或另一有效门禁阻断同一路径时，需要排除。"),
    "debit": ("16", "一次提交直接扣减持有人 h 的余额或份额。若发起人 s 缺少 h 对该项处分的权限，扣减仍生效，则构成越权。",
              "ShadowFi 的销毁入口可以减少另一账户的可用余额。", "持有人自行销毁，或获准代理在额度内执行，具有相应依据。"),
    "order": ("26", "业务合约有扣款能力。若发起人 s 可指示其扣减 h 的资产，而 h 未授权本次指令的用途、金额或受益人，则本次代扣越权。",
              "Biswap 的迁移器凭已有额度从 recipient 取得 LP 代币。入口没有核验谁有权替持有人发起这次迁移。", "付款人可以明确指定另一受益人，也可以授权代理提交绑定受益人的订单。"),
    "entitlement-credit": ("27", "对同一资产、账本和受益人，本次余额、份额或额度的增量超过获准发行、实际对价或已有可兑现权益所支持的数量。",
                           "Melo 的 mint 接受接收人与数量，缺少对应的发行权限或入金依据。", "按实收对价发行份额，或按协议公开领取额度，均可构成有效依据。"),
}


def link(key, value, label):
    href = "coverage.html?" + urlencode({key: value})
    return f'<a href="{escape(href)}">{escape(str(label))}</a>'


def source_listing(source, ranges, highlights):
    lines = source.read_text(encoding="utf-8").splitlines()
    excerpts = []
    for start, end in ranges:
        if excerpts:
            excerpts.append('<div class="code-gap" aria-label="省略行">⋯</div>')
        for number in range(start, end + 1):
            code = escape(lines[number - 1].rstrip())
            style = "code-row cited" if number in highlights else "code-row"
            excerpts.append(f'<div class="{style}"><span class="line-no">{number}</span>'
                            f'<code>{code}</code></div>')
    return "".join(excerpts)


def render(out, cohort, scores, groups, root):
    columns = scores['detectors']
    if columns.keys() != RULES.keys():
        raise ValueError("每个已选 Detector 都需要汇报规则和案例")
    sources = root / "datasets/test_cases"
    mimo = sources / "mimo-m6/buggy"
    actions = sources / "mimo-h2/buggy"
    visor_source = sources / VISOR.split("/")[0] / "buggy/MainContractFlattened.sol"
    visor_case = Template(Path(__file__).with_name("presentation-visor.html").read_text(encoding="utf-8")).substitute(
        listing=source_listing(visor_source, [(1611, 1615), (1626, 1628), (1634, 1634)], {1627, 1628}),
        e2=link("gt", VISOR, "查看普通账户分支的 E2 记录"))
    cards = []
    for group in groups:
        cards.append(f'<h3>{escape(group["code"])} · {escape(group["title"])}</h3>')
        for key in group["members"]:
            c = columns[key]
            witness, rule, example, contrast = RULES[key]
            if witness == '109' and witness in cohort['excluded_roots']:
                case = cohort['excluded_roots'][witness]['project']
                evidence = '<a href="#mimo">查看 MIMO 开发案例</a>'
            else:
                if scores['roots'][witness]['detector_hits'].get(key) not in {'target', 'discovery'}:
                    raise ValueError(f'{key} 的示例缺少同根因的家族命中')
                case = cohort['included'][witness]['project']
                evidence = link('gt', witness, '查看该根因')
            detail = visor_case if key == "identity" else ""
            cards.append(f'<details id="rule-{key}"><summary>{escape(c["title"])}'
                         f'<span>{escape(case)}</span></summary><dl><dt>判定条件</dt><dd>{escape(rule)}</dd>'
                         f'<dt>检测案例</dt><dd>{escape(example)} {evidence}</dd>'
                         f'<dt>合法边界</dt><dd>{escape(contrast)}</dd></dl>'
                         f'{detail}<p>{link("detector", key, "选定版本与检测效果")}</p></details>')
    template = Template(Path(__file__).with_name("presentation.html").read_text(encoding="utf-8"))
    html = template.substitute(registry_write=source_listing(mimo / "MIMOProxyRegistry.eb1a5016.sol",
                                                            [(45, 45), (54, 54), (57, 58)], {54, 57}),
                               factory=source_listing(mimo / "MIMOProxyFactory.sol",
                                                      [(866, 868), (871, 871), (874, 874)], {871, 874}),
                               lookup=source_listing(mimo / "MIMOProxyRegistry.eb1a5016.sol", [(33, 35)], {34}),
                               management=source_listing(actions / "contracts/actions/managed/MIMOManagedAction.sol",
                                                         [(33, 39)], {35, 37}),
                               automation=source_listing(actions / "MIMOAutoAction.sol", [(1350, 1356)], {1352, 1354}),
                               cases=cohort['counts']['included_cases'], findings=cohort['counts']['included_findings'],
                               registry=cohort['registry_version'], roots=scores['count'], rules="".join(cards))
    (out / "presentation.html").write_text(html, encoding="utf-8")
