# 用旧分类复核 registry 235 的 60 项 Detector 选题池

2026-11-24。取[规划余集](detector-selection-pool-r235.json)，逐行以 (case_id, finding_id) 匹配[语义主类](../writing/semantic-preclassification.json)和[实验 62 对象与路径矩阵](../../experiments/62-protected-object-role-contrast-audit/results/object-role-audit-v1.json)。两份历史矩阵各有 173 条登记记录，本次 60 项均唯一匹配。语义预分类绑定 registry 202，实验 51 对照过 registry 203 的身份；这些历史标签保留当时的评阅口径。实验 64 用 projections 的完整身份连接，实验 65 用 64 给出的历史机制编号连接。空栏表示该轮子集未包含此项。

## 投影分布

语义主类为权属与同意 17、治理控制 13、关系路径 9、发行凭证 8、受托执行 7、可信来源 6。实验 62 有 39 项能锚定本地或确定外部状态效果，23 项有同对象强对照，其中 7 项在当时的形式化过滤标准下为 direct。实验 64 的历史 60 项与本轮 60 项只有 41 项重合。其配置组占 9 项；按实验 65 的证据强度，1 项直接、3 项旁证、5 项尚待政策依据。

## 建议优先验证的授权问题

从已存在的订单、债权、仓位或领取额度出发，固定对象、权利人和原条款，查外部请求能够选择的变更是否受该对象的权利人或协议事先认可的处置规则约束。按持有人、订单或仓位索引定位权益，记录调用者能改变的内容、原权利人绑定、授权凭据及该凭据覆盖的变更范围。按持有人既定指令结算、合法清算、只增加独立新仓均可作为合法对照。只有能指出本次效果改变了哪项旧权利且超出许可，才有确认依据。

七个优先开发机制分布在六个项目。#7、#123 是替持有人消耗领取权；#44、#85、#89 是转换、重组或修改既有对象；#110、#124 是延后既有仓位的退出时间。#105 可扩至以既有贷款余额代还，但依赖余额权属和第三方代还政策。#6、#168 涉及结算款实际接收方与既定权益人不一致，宜作为独立判断分支，先复用实验 60 的 effect_subject_entitlement。由此得到 7 个优先样本、1 个政策条件样本、2 个已有实现可比较的扩展样本。其余 7 个历史 ownership_consent 样本没有并入这 10 项。以上均为已知案例的选题投影，未做模型推理、全库候选枚举或端到端评估。

## 每项历史判断

历史口径见[实验 51 的身份复核](../../experiments/51-authorization-risk-contract-freeze/PRECLASSIFICATION-REUSE-AUDIT.md)、[实验 62 的对照定义](../../experiments/62-protected-object-role-contrast-audit/REPORT.md)、[实验 64 的并集外九类](../../experiments/64-residual-gt-classification/REPORT.md)和[实验 65 对配置决策权的分级](../../experiments/65-config-decision-audit/REPORT.md)。[实验 60](../../experiments/60-atomic-binding-replacement-detector-v1/REPORT.md)已有实际效果主体与预期权益人的候选提取；其中八个已知机制保留的数字来自三个分支的开发样本。[实验 61](../../experiments/61-atomic-binding-replacement-task-builder/CONTINUE.md)将 1,120 条候选组为 565 个 Taint 任务，提示新方向须测量每项目新增审查量。

| 当前机制 | 案例 / finding | 旧语义主类 | 实验 62 对照 | 实验 62 可筛性 | 实验 64 主类 | 实验 65 配置证据 |
|---:|---|---|---|---|---|---|
| 1 | axelar-m6/M-06 | trusted_source | weak_policy_only | conditional | decision | — |
| 3 | basin-h1/H-01 | governance_control | weak_policy_only | conditional | config | 直接 |
| 5 | behodler-m13/M-13 | governance_control | none | conditional | config | 待政策 |
| 6 | benddao-h7/H-07 | ownership_consent | weak_policy_only | conditional | asset | — |
| 7 | centrifuge-m4/M-04 | ownership_consent | weak_policy_only | conditional | asset | — |
| 9 | curves-h4/H-04 | governance_control | weak_policy_only | conditional | config | 待政策 |
| 11 | dc-base-0x75ac62ea5d058a7f88f0c3a5f8f73195277c93da-01-report/V-1 | issuance_credential | strong_same_object | conditional | — | — |
| 20 | dc-bsc-0x6844ef18012a383c14e9a76a93602616ee9d6132-01-report/V-1 | governance_control | weak_policy_only | conditional | config | 旁证 |
| 21 | dc-bsc-0x70678291bddfd95498d1214be368e19e882f7614-01-report/V-1 | governance_control | weak_policy_only | conditional | config | 旁证 |
| 23 | dc-bsc-0x80a0d7a6fd2a22982ce282933b384568e5c852bf-01-report/V-1 | ownership_consent | weak_policy_only | conditional | delegate | — |
| 25 | dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/V-1 | trusted_source | none | route_other | source | — |
| 27 | dc-bsc-0x9a1aef8c9ada4224ad774afdac07c24955c92a54-01-report/V-1 | issuance_credential | weak_policy_only | conditional | issue | — |
| 35 | dc-bsc-0xc342774492b54ce5f8ac662113ed702fc1b34972-01-report/V-1 | issuance_credential | weak_policy_only | conditional | decision | — |
| 37 | dc-bsc-0xd55f01b4b51b7f48912cd8ca3cdd8070a1a9dba5-01-report/V-1 | governance_control | weak_policy_only | conditional | config | 待政策 |
| 39 | dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/V-1 | governance_control | weak_policy_only | conditional | config | 旁证 |
| 44 | dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/V-1 | ownership_consent | strong_same_object | direct | — | — |
| 46 | dc-eth-0x27c55a6bd85e79c70c9b2caa003d55a2ece01565-01-report/V-1 | delegated_execution | weak_policy_only | conditional | delegate | — |
| 49 | dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/V-1 | governance_control | weak_policy_only | conditional | — | — |
| 51 | dc-eth-0x418c24191ae947a78c99fdc0e45a1f96afb254be-01-report/V-1 | issuance_credential | weak_policy_only | conditional | issue | — |
| 52 | dc-eth-0x4b89f8996892d137c3de1312d1dd4e4f4ffca171-01-report/V-1 | ownership_consent | none | route_other | asset | — |
| 59 | dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report/V-1 | governance_control | weak_policy_only | conditional | config | 待政策 |
| 65 | dc-eth-0x9ef0eb9d97e4e7c8612d4e5aaf9201e35bd3670b-01-report/V-1 | issuance_credential | none | conditional | issue | — |
| 68 | dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/V-1 | delegated_execution | strong_same_object | conditional | decision | — |
| 78 | dc-poly-0x6d68beb09ea7e76d561ea8c4aac34a6611dd9821-01-report/V-1 | delegated_execution | strong_same_object | conditional | delegate | — |
| 82 | ethena-m1/M-01 | governance_control | strong_same_object | direct | — | — |
| 84 | gondi-m10/M-10 | trusted_source | strong_same_object | conditional | — | — |
| 85 | gondi-m10/H-01 | ownership_consent | strong_same_object | direct | — | — |
| 87 | holograph-m1/M-01 | delegated_execution | weak_policy_only | route_other | decision | — |
| 89 | init-capital-h1/H-01 | ownership_consent | strong_same_object | conditional | — | — |
| 90 | jpegd-m9/M-09 | issuance_credential | weak_policy_only | conditional | decision | — |
| 91 | landnft-v1/V-1 | issuance_credential | weak_policy_only | conditional | delegate | — |
| 92 | lens-m3/M-03 | relation_only | strong_same_object | route_other | blocked | — |
| 93 | lens-m4/M-04 | governance_control | strong_same_object | direct | — | — |
| 94 | lens-m8/M-08 | ownership_consent | weak_policy_only | conditional | — | — |
| 97 | maia-2023-05-h1/H-01 | delegated_execution | weak_policy_only | conditional | stale | — |
| 98 | maia-2023-05-h24/H-24 | trusted_source | strong_same_object | conditional | — | — |
| 99 | maia-2023-05-h30/H-30 | ownership_consent | strong_same_object | conditional | — | — |
| 100 | maia-2023-05-m19/M-19 | relation_only | none | route_other | blocked | — |
| 102 | maia-2023-09-h2/H-02 | trusted_source | none | route_other | — | — |
| 103 | malt-m5/M-05 | relation_only | strong_same_object | route_other | — | — |
| 105 | maple-h1/H-01 | ownership_consent | strong_same_object | direct | — | — |
| 106 | mimo-h2/H-02 | ownership_consent | weak_policy_only | conditional | decision | — |
| 107 | mimo-h4/H-04 | delegated_execution | weak_policy_only | conditional | decision | — |
| 109 | mimo-m6/M-06 | relation_only | weak_policy_only | route_other | workflow | — |
| 110 | munchables-h1/H-01 | ownership_consent | strong_same_object | direct | — | — |
| 114 | olas-h2/H-02 | trusted_source | strong_same_object | route_other | source | — |
| 121 | rubicon-m31/M-31 | delegated_execution | strong_same_object | conditional | workflow | — |
| 123 | spartan-m3/M-03 | ownership_consent | strong_same_object | conditional | — | — |
| 124 | spartan-m3/AC-THIRD-PARTY-RELOCK-01 | ownership_consent | strong_same_object | conditional | — | — |
| 126 | superposition-h2/H-02 | ownership_consent | weak_policy_only | conditional | stale | — |
| 127 | tapioca-h19/H-19 | issuance_credential | strong_same_object | conditional | — | — |
| 128 | traitforge-h6/H6 | relation_only | weak_policy_only | conditional | blocked | — |
| 129 | traitforge-m17/M17 | relation_only | strong_same_object | conditional | blocked | — |
| 130 | traitforge-m8/M8 | relation_only | none | route_other | blocked | — |
| 144 | vader-m1/M-01 | relation_only | strong_same_object | conditional | workflow | — |
| 155 | vader-m11/M-11 | governance_control | weak_policy_only | conditional | config | 待政策 |
| 167 | vader-v2-m21/M-21 | ownership_consent | weak_policy_only | conditional | asset | — |
| 168 | vault-h4/H-04 | ownership_consent | weak_policy_only | conditional | asset | — |
| 170 | wildcat-h3/H-03 | relation_only | none | route_other | blocked | — |
| 171 | yaxis-m13/M-13 | governance_control | strong_same_object | direct | — | — |
