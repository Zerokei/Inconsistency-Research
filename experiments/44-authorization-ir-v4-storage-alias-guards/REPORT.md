# 实验 44：authorization-program-ir-v4 最终报告

## 结论

v4 达到了“源码事实能否被权限 IR 充分表达”的 Gate 1，但不是漏洞 Detector。

| 评估 | finding | 合法近邻 | 性质 |
|---|---:|---:|---|
| 实验 43 全集合回归 | 18/18 | 10/10 | 已见修复回归 |
| 新 14 案原始自动查询 | 13/14 | 未设置 | 冻结后一次性运行 |
| 新 14 案 source-to-IR 审计 | 14/14 | 未设置 | 事后测量错误审计 |

所有构建均为确定性、零模型；production Schema 中没有案例专用字段和 dynamic-payload 专用字段。新验证的原始 13/14 分数保持不变，14/14 只回答“IR 中是否实际存在所需源码 witness”。

## v4 的通用改动

生产编码只增加两项一般程序语义：

1. 识别函数局部 `storage` 别名，并将其成员或索引赋值补成 `WRITE[storage_alias_lvalue_write]`；
2. 将旧式 `if (...) throw;` / inline terminator 归一化为 `reverting_guard`。

关系层额外输出语义等价 frame group；评分器允许多个等价 frame 满足同一命题，并纠正冻结 Oracle 中已核实的等式方向。代码中没有 BendDAO、Wallet、TraitForge、Maia 或其他案例 ID 分支。

## 已见回归

v4 先对四个 development 案和实验 43 的 14 个 validation 案完整回放。结果为 18/18 finding、10/10 合法近邻：

- BendDAO winner 记录通过 storage alias WRITE 恢复；
- Wallet 一次性初始化边界成为真实阻断 guard；
- TraitForge owner guard 按源码真实等式方向查询；
- Maia 的重复编译 frame 通过等价组处理。

这轮结果证明已暴露缺口闭合，不能用来证明泛化。18 个项目生成 2,941 个 frame、18,956 条 record、3,144 条 CHECK；JSON IR 合计 12,241,864 bytes，文本 IR 合计 4,059,869 bytes。第二遍构建和评估逐字节一致。

## 独立 14 案验证

生产文件冻结后，从 ACTaint 的严格漏报中选取 14 个未参与实验 42/43 的 finding；根因不依赖 arbitrary calldata、selector 错位或 delegatecall payload。预检绑定 17 个源码文件、44,287 行，当前 registry 与冻结 fact store 哈希全部一致。

首个 v1 运行在到达含 `target_scope` 的 Yield 案时被继承事实层拒绝，尚未编码该案也未执行评分。此前九个部分产物与中止记录均保留。随后在任何评估前，以另一个未见 ACTaint 严格漏报 Stax migration 案替换该输入，冻结 v2 清单、源码快照、Oracle、查询器和运行器后一次性执行。

v2 生成 2,383 个 frame、13,909 条 record、1,906 条 CHECK；JSON IR 合计 8,920,943 bytes，文本 IR 合计 2,812,620 bytes。第二遍对 14 个 JSON、14 个文本输入和索引全部逐字节一致。

## 原始 13/14 与 14/14 审计为何并存

唯一自动失败是 P404 的显式 NFT transfer 授权检查。冻结 Oracle 查询：

```text
isAuthorized(from, msg.sender, value)
```

IR 实际记录：

```text
require(bool,string)(iERC721CheckAuth(erc721).isAuthorized(from,msg.sender,value),...)
```

同一 record 同时包含 `enforcement=reverting_guard`、`principal_refs=[from,msg.sender]` 和 `S1:L909-L912`。因此证据没有在静态构造中丢失；失败原因是查询器进行带空格的字面子串比较，而 encoder 规范化了表达式空格。

研究纪律上不能事后修改 Oracle 再把盲测记成 14/14，所以原始自动分保持 13/14。独立的、绑定原始结果和 IR 哈希的测量审计仅把它裁定为“IR witness present”，从而得到 source-to-IR 充分性 14/14。后续若实现空白不敏感查询，必须另存版本并用新样本验证。

## 稳定性与通用性检查

- development 4 案、已见回归 18 案、新验证 14 案均通过 check-mode 字节复现；
- 实验 42–44 共 26 项定向测试通过；
- 生产文件扫描未发现具体项目/漏洞名称或 dynamic payload 专用字段；
- 所有输入只来自登记 buggy Solidity、确定性 source index 与中性 fact store；
- fixed、报告、GT、预分类和 Oracle 不进入生产构建；
- 模型调用、token 消耗和语义重试均为 0。

## 能说明什么，不能说明什么

当前可以主张：对已见 18 案及另一组 14 个未见 ACTaint 漏报，v4 足以保留后续授权判断所需的入口、主体、guard、调用绑定、状态与效果证据；合法近邻回归也未因修复而退化。

当前不能主张：

- LLM 能从这些 IR 中稳定检出漏洞；
- 已测量 Detector recall 或 precision；
- 对 dynamic payload、运行时部署绑定或缺失源码闭包同样充分；
- 10 个合法近邻构成独立未见 precision 集；
- v4 在 token 成本上优于直接读源码。

下一阶段应冻结 v4 作为静态交付，围绕“如何把完整 IR 有界、可查询地提供给 Luna”设计语义层，而不是继续扩张编码规则。
