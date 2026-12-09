# 实验 31 协议

## 1. 覆盖单位与调用单位

- **Relation atom** 是覆盖单位：一个外部入口、一个主体来源/转换、一个 consumer 和一个 effect，或一组明确的路径/状态绑定比较。
- **Relation packet** 是未来模型调用单位：最多容纳若干共享大部分源码的 atoms，源码在 packet 内只出现一次，模型必须逐 atom 作答。

atom 数量不等于模型调用数量。

## 2. 通用原子关系族

1. `consumer_effect`：有效主体 consumer 到具体 effect function；
2. `route_consistency`：身份生产者路径与同合约 sibling route 的上下文处理；
3. `payload_boundary`：鉴权读取 bytes 与实际 dispatch bytes；
4. `stored_principal_effect`：先前记录的 address-like principal 与后续 effect subject/beneficiary。

生成器不判断漏洞，不写入 expected authorization，只提出实际源码关系的中性比较问题。

## 3. 拆分规则

v1 曾让每个 effect function 和每个 address-like field 分别形成 atom；这会产生无关关系的笛卡尔膨胀，现仅作为失败基线保存。

v2 的边界是“关系域”而不是单一 effect：

- 一个 consumer 连同两跳内全部敏感 effect，形成一个 atom；
- 一个 sibling route 连同同一规范化合约域的 producer、parser 与 authorization consumer，形成一个 atom；
- 一个 authorization payload reader 连同 dispatch 与同合约 permission writer，形成一个 atom；
- 一个函数内明确声明为 `storage` 的 alias，其 address-like 字段写入与同 alias 的 subject-bearing effect，形成一个 atom。

因此，consumer、sibling route、payload reader 或持久化 storage alias 变化才拆 atom；同一有界关系域中的多个 effect 不再互相乘积。相同 atom 签名逐字节去重。

只沿真实静态可达关系和当前 caller-context 闭包枚举，不计算所有函数的笛卡尔积。动态目标无法解析时保留当前 dispatch effect，不虚构下游实现。

## 4. packet 规则

- 同项目、同上下文族；
- 最多 4 个 atoms；
- 优先选择 source-unit Jaccard 重叠最高的 atoms；
- 目标源码上限 32 KiB，单 atom 超限时允许到 48 KiB 并显式标记；
- 每个 packet 逐字节包含所引用的 Solidity 函数体，不发送 GT 或报告。

## 5. 评价

生产结果冻结后，独立 evaluator 使用实验 30 的四条关系 requirement 检查是否存在单个 atom，以及包含该 atom 的 packet，能够同时承载全部必要函数和 marker。该审计不回写 atomizer。

该检查只证明已暴露四案的证据没有被拆散，不证明 Luna 会命中，也不构成 fresh-project recall 或 precision。

