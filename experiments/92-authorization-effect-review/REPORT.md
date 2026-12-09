# 实验 92 · 外部合约身份报警的授权边界修正

以实验 91 为基线，修正“外部地址参与效果即可确认越权”的推断和对无大括号条件修饰器的误读。Detector 仍提供同一批入口，每个入口只发送一次，每个参数独立回答。GT、旧结论和选样原因仅供评估。

## 回放设计

registry 204。重测实验 91 全部 30 个报警，再补入余下的目标入口 025。并集共 31 个入口，包括家族全部 8 个机制的 9 个入口、原先报警的 4 个冻结对照，以及 18 个未标注为目标或对照的报警。每轮一个入口一次 Luna High 调用，无工具，无语义重试，上限 16,000 输出 tokens。31 个都是开发回归样本。

第一版只改 Taint 指令，要求证实调用者原有权限以外的效果。Pickle 因模型要求额外证明资产实际损失或历史余额而退成待核；FLIX 虽判排除，仍误解修饰器中的身份检查。保留此轮的全部请求哈希、回执、评分和严格根因复核。

第二版在通用确认规则中区分权限授予和后果实现。Task Builder 从已登记源码的 Solidity AST 获取入口直接绑定的修饰器，在相同源码包可见范围内，标注占位符前的顶层语句及 if 的条件分支。FLIX 的第 874 行在 then 分支；第 875 行是另一个顶层语句。该注解可在 126 个入口中的 66 个生成，其余入口仍能正常复核。规则不依赖项目、方法、修饰器或变量名称。[Taint 提示词](v2/prompt.txt) · [修饰器分组](v2/modifiers.cjs)

## 验证方式

从仓库根目录执行 `uv run --offline python experiments/92-authorization-effect-review/check_pair.py` 和 `uv run --offline python experiments/92-authorization-effect-review/check_pair.py --v2` 可验证两臂请求和评分。第二版入口的实际请求可通过 `uv run --offline python experiments/92-authorization-effect-review/replay.py --v2 show <实验91入口ID>` 查看。使用 `node experiments/92-authorization-effect-review/v2/modifiers.cjs` 可复算词法分组，AUTHORITY_AST_CACHE 可指向已经冻结的编译器缓存。

## 采用的版本与全量结果

当前使用限定适用范围的版本。入口命令为 `uv run --offline python experiments/92-authorization-effect-review/review.py show <入口ID>`，全量离线校验用 `review.py verify`。选用复核问题时只读源码结构和冻结观察。满足以下任一条件的入口采用第二版，其余沿用实验 91 的完整请求。

- 直接绑定的修饰器在函数体占位符前包含可见的顶层 require，将调用者与存储地址作相等比较。识别直接表达式以及只返回该值的无参内部帮助函数。更复杂的检查仍走基线。这项条件选择复核问题，不直接给出安全裁决。
- 该入口的全部冻结外部查询证据均为本地 balanceOf 观察。模型仍须核实该读数实际影响哪个主体的资产或权利；没有把读取余额或同币操作作为静态排除条件。

全量 126 个入口中，19 个启用校准，107 个请求与实验 91 字节相同。19 个中 5 个与第二轮回归请求字节相同，14 个新增实测。每个请求身份只使用一份完整回执。[路由与指纹](scoped/manifest.json) · [全量逐项结果](scoped/scores.json)

| 全量指标 | 实验 91 | 当前版本 |
|---|---:|---:|
| 目标机制 Recall | 7/8 | 7/8 |
| 严格匹配入口 / 报警 | 8/30（26.7%） | 8/26（30.8%） |
| 57 个冻结对照的报警 / 排除 / 待核 | 4 / 40 / 13 | 0 / 43 / 14 |
| 126 个入口报警 / 排除 / 待核 | 30 / 63 / 33 | 26 / 66 / 34 |

FLIX 正确区分两次 owner 检查并排除；Vader V2 rescue 与 Biswap sweepToken 按当前家族排除；Gro setLifeGuard 改为待核。另有 Decent registerBridge 从排除变为待核、XBridge withdrawTokens 从待核变为排除。其余裁决一致。8 个 GT 对应的请求均复用实验 91 回执；这说明新的适用范围能规避已发现的召回回退。该样本没有验证新问题单独处理正例的灵敏度。18 个未登记报警仍保留，包含开放建池、路由选择等尚未解决的语义问题。025 仍待核。规则经过这批样本调优，0/57 不能外推为新项目零误报。

两轮开发组的结果均保留。第一轮严格 6/8，第二轮严格 5/8（056 源端确认、目标端待核，按双端口径单列部分命中；069 误排）。因此没有全局替换原提示词。[第一轮评分](scores.json) · [第二轮评分](v2/scores.json)
