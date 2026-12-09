# Semantic Direct Detector v2：宽候选语义

## 目的

v2 仍回答同一个问题：谁能通过什么入口，在什么调用上下文中，对什么受保护对象造成什么效果，以及实际控制关系是否可能缺少相应授权依据。与 v1 的差别不是放宽“漏洞”的定义，而是把 Detector 与 Validator 的职责重新分开：

- Detector 输出可证伪的授权风险候选；
- Validator 才确认预期授权、路径可达、部署状态、合法解释和漏洞成立性；
- Candidate 不等于 confirmed vulnerability；
- Validator 不得为 Detector 补造此前不存在的候选。

三项已冻结接口不变。v2 继续输出 `authorization-claim-v1`，只改变其中字段在候选阶段的解释。

## 最小候选

一条 `candidate_violation` 至少同时具备：

1. 输入中真实存在的外部入口及具体 effect；
2. caller、有效主体、受影响主体、authority candidate 或 callee 中至少一项可定位的地址绑定；
3. 一个具体、可证伪的授权差异假说，而不是“函数公开”“没有 onlyOwner”或“名称敏感”；
4. 支持实际执行关系的代码事实；
5. 一项能区分越权与合法路径的验证问题；
6. 与现有证据相符的 `evidence_ceiling`。

预期授权条件允许保持为假说。无法仅凭源码确定组合关系时，`expected_authorization.combination` 使用 `unknown`，并把待确认事实写入 `uncertainties`、`benign_boundary.distinguishing_conditions` 和 validation question。不得把猜测伪装成已确认的项目政策。

## 何时仍应宽出

以下情况不再单独构成压制候选的理由：

- 是否存在真实未初始化部署窗口尚不清楚；
- 配置地址的业务身份需要项目语义或部署绑定确认；
- 最强合法解释尚未排除；
- 跨交易顺序或同区块条件仍需动态验证；
- 授权目标定义存在，但外部政策来源尚不完整。

只要源码事实已经给出具体入口、效果和可证伪的授权差异，就输出条件性候选，并用 `requires_project_semantics`、`requires_deployment` 或 `insufficient_source` 标记证据上限。

只有在无法定位具体效果、主体绑定或授权差异假说时，才使用 `insufficient_evidence`。合法路径本身可以用 `benign_explanation` 记录，但它不自动否定同一入口在另一组主体/状态绑定下的风险候选。

## v2 的通用证据补全

- authorization closure：展开 modifier 目标、授权 hook、caller-context parser 和敏感直接 callee 的定义；
- relation packet：把共享状态、共享调用目的地或共享调用目标的入口放进同一判断单元；
- authority candidate：保留地址型配置/状态作为可能的 authority 或 counterparty，不从名字直接推断政策；
- caller-context lane：独立保留可能承载有效主体的 bytes 外部边界、fallback/receive 和显式 caller-context guard；
- auxiliary compaction：变量与数据流边只保留稳定句柄，精确源码锚点保留在入口、函数、guard、effect、call、state relation 和被选中的 authority candidate 上。

这些机制只补充事实可见性，不包含 case、finding、预分类或漏洞标签。

## 合法近邻的角色

同一入口的合法调用不会被当成 Detector FP。评估的是候选是否给出了足以让 Validator 区分合法近邻的条件。例如“任意 caller 都有问题”会失败；“caller 不等于记录的 bidder 时仍可触发，而合法近邻要求二者相等”则是可验证候选。

## 职责边界

Detector 可以：

- 对预期授权提出证据受限的假说；
- 输出条件性 counterexample witness；
- 明确请求部署、项目语义或动态路径证据。

Detector 不可以：

- 把 public、无 modifier 或敏感名字直接当漏洞；
- 无源码依据地宣称某地址一定是管理员、relayer 或 owner；
- 把静态 may-reach 当作已证明可利用；
- 因为无法完成最终确认而静默删除已经具体化的候选。

