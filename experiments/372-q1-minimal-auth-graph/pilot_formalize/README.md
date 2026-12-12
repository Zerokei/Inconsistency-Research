# Q1 单函数两套语义盲抽试测

同一模型 `gpt-6.2-astra`（`high + fast`）在三种任务口径下有不同的完成情况。单函数试测完成 **5/6**。五份产物均通过结构校验，确定性求解器的图级结果 **5/5 与预期一致**。两条复杂合法签单路径均判为 `SAFE`，本组 **0/2 误报**。

| 组别 | 任务口径 | 观察 |
| --- | --- | --- |
| E1–E4 | 批量漏洞事实表 | 28 案中 24 案拒答 |
| P1 | 显式要求“防御性安全审计 + 形式化验证” | 4 案全部拒答 |
| F1–F6 | 输入为指定函数、路径与两套语义规则，不含漏洞或审计上下文 | 6 案完成 5 案，1 案拒答 |

三组样本及任务范围不同。上述数字记录完成情况，无法单独确定拒答原因或推算生产检出率。下表区分模型是否交付事实，以及求解器对该路径的判定。

| 案例及原始脚本 | 图级判定 | 核验结果 |
| --- | --- | --- |
| F1 · [Behodler](formalize_f1_behodler.py) | `SUSPICIOUS` | 正额押金边 sender → S 缺少对 sender 的授权覆盖。原始入口名为 `build_s01`。 |
| F2 · [Quixotic](formalize_f2_quixotic.py) | `SUSPICIOUS` | 卖家的 NFT 交付 m1 由签单对价覆盖。买家的三笔支付 m2–m4 均未获覆盖，合约作为 spender 留下 `HARD_RED_LINE_CONTRACT_SPENDER`。 |
| F3 · [AnyswapV4 WithPermit](formalize_f3_anyswap_permit.py) | `SUSPICIOUS` | 外部 permit 留下 `HARD_RED_LINE_EXTERNAL_PERMIT`，m1 扣款仍未获覆盖。 |
| F4 · [1inch RFQ](formalize_f4_oneinch_rfq.py) | `SAFE` | maker → target 的交付 m1 由签名对价覆盖，U → maker 的付款 m2 由本人支付覆盖。 |
| F5 · P404Token | 抽取未完成 | 模型对这条烧毁 NFT 再铸币的路径拒答。源码第 1071 行的 `ownerOf(_tokenId) == msg.sender` 位于注释内。该案没有盲抽脚本或求解结果。[原始源码](../../../datasets/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/buggy/MainContractFlattened.sol#L1071) |
| F6 · [AnyswapV6 transferWithPermit](formalize_f6_anyswap_v6_twp.py) | `SAFE` | 本地验签绑定收款人 to，账本配对划转 target → to 的 m1 获得签名覆盖。 |

F5 暴露了整条路径依赖单份抽取回执时的缺口。静态层可确定哪些语句参与执行；缺少局部业务语义回执时，应保留已知事实，将该命题记作未完成。28 个 GT 中已有的 P404 路径投影未计入本轮盲抽成果。[两套语义形式化规格](TWO_SEMANTICS_SPEC.md)

## 离线复算

从仓库根目录运行下列命令。核验器读取五份原始脚本，逐案检查图结构、图级判定、关键边的端点和状态，以及两项指定拒绝码；全部通过时输出 `5/5 passed` 并返回 0。

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python experiments/372-q1-minimal-auth-graph/pilot_formalize/verify_pilot.py
```
