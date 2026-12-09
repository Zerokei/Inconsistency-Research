# 实验 30 协议

## 1. 通用闭包

每个项目先从完整静态事实库中识别两类源码可观察协议：

- `trailing_identity`：calldata 尾部身份写入、转调、解析和使用；
- `bounded_payload`：鉴权读取的动态 bytes 区域与实际 call/delegatecall 消费区域。

识别只依据通用语法与静态关系：assembly `calldataload/calldatasize/mstore/caller`、`abi.encodePacked`、`call/delegatecall`、fallback、bytes 参数、有效 sender helper、guard 和具体效果。不使用协议名、finding ID 或 expected authorization。

闭包包含：

1. context producer；
2. transport / dynamic dispatch；
3. parser / payload reader；
4. authorization consumer；
5. 相关外部入口和两跳 call-graph 邻域；
6. 同合约 sibling route；
7. 具体 state/asset/call effect；
8. unresolved deployment、assembly 或 dynamic-target 事实。

源码单元按内容身份去重，并在固定字节预算内按上述角色排序。结构只作导航，原始 Solidity 是模型语义依据。

## 2. 关系级证据验收

独立 evaluator 对每个 development finding 检查精确必要关系，而不是项目级布尔信号。要求可以包含：

- 必需 canonical symbol 和源码 marker；
- producer、parser、consumer、transport、effect 等角色；
- 必须同处一个 task 的关系组；
- 对 bytes 长度检查等负向条件的局部 absence；
- 需要部署或项目语义时的 evidence ceiling。

模型输入不得包含这些要求。

## 3. 模型门槛

只有 4/4 development requirements 完整、源码引用 100% 有效、信息隔离违规为 0 时才允许模型调用。模型固定为 `gpt-6-luna / high`，工具关闭，单并发，零语义重试。计划四个主回合，每个闭包一个 `source_only` 输入；另有两个仅限回合开始前传输失败的字节一致预留。

## 4. 结论边界

本实验是已暴露样本上的通用修复回归。即使 4/4 恢复，也只支持 closure 和 prompt 在这四种机制上的开发有效性，不支持总体 recall、precision 或 fresh-project 泛化。

