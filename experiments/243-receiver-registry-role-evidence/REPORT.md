# 实验 243 · 跨合约登记读取与调用者名单

以实验 242 为基线，两案都经静态筛选进入 Decider，MIMO 进入终审，Gondi 被暂缓。按原登记根因计，正常流程确认 0/2。全库进入 Decider 的候选从 88 增至 91。实际调用为两个 Decider 请求和一个 Taint 请求。[冻结清单](manifest.json) · [逐案裁决](adjudications.json)

## 通用规则

- 父函数将子调用的返回对象写入映射时，沿同一存储声明查找按键返回该值的 getter。如果另一个生产合约经相应合约或接口读取 getter，并在拒绝分支中使用返回值，组包器加入写入、getter 和消费函数。当前覆盖直接读取或通过本地变量传递的检查，源码接口关系仅作候选绑定。
- 接收实例来自当前调用参数或其成员时，检查接收入口和 modifier 中针对 msg.sender 的集合或映射门禁。发现与已编译存储声明匹配的名单写入后，将这个关系作为一项新的静态准入依据，仍沿用既有排除规则。证据包括名单声明、门禁、写入函数、写入函数的源码文档，以及使用同一成员键写入的布尔或枚举角色和相应条件读取。角色元数据用于复核该入口允许哪些成员执行。
- 两项规则按项目生产源码运行。项目名、GT、函数名均未用作案例特判。Decider 问题、Taint 提示和模型配置沿用原版本，终审输出上限 20,000；仅对实际通过分流的样本请求 Taint。[规则实现](evidence.cjs) · [正常构建入口](build.cjs) · [正常分流与请求核验](evaluate.py)

## 两案实跑

| 登记根因 | 实际送到 Decider 的新增证据 | 正常分流及裁决 |
|---|---|---|
| #109 MIMO M-06 | Registry.deployFor 将工厂返回值写入 _currentProxies；getCurrentProxy 按 owner 读取；setAutomation 和 setManagement 比较返回的代理与 vaultOwner。调用者本人就是 vaultOwner 时也可通过。 | concern → Taint。模型在登记效果中实际引用了两个消费函数。它识别出工厂直调会漏登记，并据此排除了“直调可取得 current 身份”的主张。对于已有 current 的 owner 额外创建未登记代理，裁决为 unresolved。GT 关注的业务可用性损失未得到 confirmed。 |
| #84 Gondi M-10 | 从报价追到动态接收者；onlyAcceptedCallers 查询集合；addCallers 登记成员，同一地址另写 _isLoanContract；函数文档写明贷款合约或清算人，_updateLoanLastIds 只对贷款角色执行对应分支。 | 首次经正常静态规则进入 Decider。完整包被选为 compliant，未进终审。原始答复提供选项概率与置信度，未提供自然语言理由。 |

MIMO 的两个下游函数可在同一项目实证“登记身份被用于授权”。本次使用已有登记源码中的这两个函数。终审区分了工厂标记与 Registry 身份，对“依赖登记的业务路径无法识别新代理”没有给出流程缺陷确认。[MIMO 任务包](packets/109.json) · [Taint 回执](receipts/88900e484cb8fdfca985d65d551919a81004f7125e9b8a91525a20525b5888cd-taint.json) · [原登记根因](../../datasets/test_cases/mimo-m6/description/assets/evaluation-reference.json)

Gondi 的名单与角色证据在任务包中均为完整片段。Decider 的 compliant 与 concern 概率分别为 0.484 和 0.401，返回的 confidence 为 0.312。本轮按原路由接受选择；该答复无法进一步确定模型为何作此选择。[Gondi 任务包](packets/84.json) · [分流回执](decider/xcc116-0bdef7c82a73d4de71ddf8e1.json)

## 全库对照

registry_version 252，117 个案例、99 个项目源码包，输入沿用实验 242 并校验源文件哈希和目标范围。两版共用同一结构解析器；在每个项目的实际候选上比较静态分流。[逐项目结果](corpus.json)

| 统计单位 | 242 | 243 | 净增 |
|---|---:|---:|---:|
| 原始接收入口 | 383 | 383 | 0 |
| 进入 Decider 的接收入口 | 88 | 91 | 3 |

新增三项均来自 Gondi 的 Pool，分别是 validateOffer、loanRepayment、loanLiquidation。旧入口无移除。MIMO 的既有候选与这三个新候选共四个入口获得新证据。仅对两个指定 GT 在线分流；另外两个候选的终审效果和全库 Precision 尚未测量。

## 离线核验

在仓库根目录运行以下命令。第一条覆盖注册结果实际使用、无关写入、动态与固定接收者、同键与异键角色。第二条核对冻结请求、两份分流回执、一份终审回执和逐案裁决。第三条复算 99 个源码包的候选及分流变化。

```sh
node --test experiments/243-receiver-registry-role-evidence/evidence.test.cjs
uv run --offline python experiments/243-receiver-registry-role-evidence/score.py
uv run --offline python experiments/243-receiver-registry-role-evidence/corpus.py --verify
```
