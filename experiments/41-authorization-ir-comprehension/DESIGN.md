# Authorization Program IR v1 设计

## 设计原则

1. **语义保真优先于压缩。** IR 可以删除语法噪声，但不能把“未知目标”扩散成“未知 caller”，也不能把会 revert 的控制边弱化成普通条件。
2. **关系比标签重要。** `onlyOwner` 只是名称；表示必须给出条件、失败动作、继续边，以及它控制的效果。
3. **主体显式。** 对每个调用区分当前 frame caller、destination、callee-visible caller、参数中的有效主体和受影响主体。
4. **跨 frame 保持绑定。** 实参到形参、状态到调用目标、返回 payload 到下游 call 必须能逐跳恢复。
5. **证据类型分离。** NatSpec 是意图证据，源码控制流是执行证据，部署绑定和动态 dispatch 是外部证据；三者不能混为已证明事实。
6. **保留未知。** 无法解析的目标、部署关系、assembly 或 delegatecall 不能猜测；同时不能抹掉仍可静态确定的 opcode 语义。
7. **可定位、可复现。** 每条记录绑定登记源码锚点；同样输入与事实库必须生成字节一致的 IR。
8. **项目 IR 与模型视图分层。** 完整 IR 是索引库，LLM 输入应是由通用关系查询生成的有界视图，而不是把所有 frame 原样平铺。

## 最小语法

```text
STATE @S1:L1282 curves:Curves

FRAME @S1:L1307-L1309 FeeSplitter.setCurves(Curves) visibility=public entry=true
  PARAMS curves_:Curves
  STATE_WRITES curves
  AT @S1:L1308
    WRITE[state_write] curves <- curves_

FRAME @S1:L10454-L10499 RngRelayAuction.rngComplete(...) visibility=external entry=true
  AT @S1:L10477 code=prizePool.closeDraw(_randomNumber)
    CALL[external] PrizePool.closeDraw(uint256)
      args=winningRandomNumber_<-_randomNumber
      via=prizePool
      seen_caller=address(RngRelayAuction)
```

第一段表达公开配置入口、参数到状态的写入；第二段表达跨合约调用后 `msg.sender` 的变化。源码锚点用于核验，不要求模型从名字猜授权结论。

## 编码步骤

1. 绑定 `datasets/manifest.json` 中的登记 buggy 源码及 SHA-256；拒绝非空 `target_scope` 静默降级。
2. 从实验 22 读取函数、变量、状态关系、guard、call、effect、data-edge 和 unresolved 记录。
3. 为每个登记文件分配稳定 `S<n>`，将所有事实映射回源码跨度。
4. 生成 STATE 与 FRAME；排除 Slither 合成 constructor，保留真实 constructor。
5. 生成 CHECK、CALL、WRITE/EFFECT 与 UNRESOLVED；modifier 名称不自动视为有效检查。
6. 对同一源码位置去重渲染；压缩普通 READ、SSA 临时量与重复 effect。
7. 运行机械忠实度测试、连续字节重建检查，再冻结 prompt、schema、Oracle、输入和执行顺序。
8. 模型运行后只新增裁决与审计，不回写 v1 输入。

## v1 已确认的失败点

- `if (condition) revert` 被通用 branch mapper 标为 `stop=inspect`；
- dynamic low-level `CALL` 的目标未知被错误传播到 `seen_caller=unknown`；
- 一律删除 `return_value` 使 `encodeCalldata -> rngComplete selector/arguments` 关系消失；
- PoolTogether 仍有 746 个 frame，模型注意力被 TwabController 等旁支分散。

这些失败说明下一版不应先增加 prompt 或排序规则，而应先建立 opcode-aware caller semantics、control-flow-aware guard semantics，以及 authorization-relevant return/data payload 保留规则。
