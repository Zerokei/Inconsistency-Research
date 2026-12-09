# Yield 第二实参的完整来源表达式

沿用实验 72 上一轮的编号示例，检查把解码来源写完整后，Decision 能否识别 `PoolAddresses` 的第二个实参并引用产生该值的源码行。输入是 registry 203 中 `PoolRouter.batch` 第 5968–5980 行。一次修订题按正序、反序各运行一次，模型为 `gpt-6-luna`。[上一轮](../argument-wording-v2/README.md) · [冻结清单与请求哈希](shadow-input.json)

| 来源选项 | 上一轮 | 本轮 |
|---|---|---|
| 1 | `abi.decode 第 1 项（base）` | `abi.decode(data[i], (address, address, bytes)) 的第 1 个返回值（base）` |
| 2 | `abi.decode 第 2 项（fyToken）` | `abi.decode(data[i], (address, address, bytes)) 的第 2 个返回值（fyToken）` |

逐项比较请求体，两条解码选项是全部差异。按上一轮的评分依据，正确事实是该解码表达式的第二个返回值，直接证据是 L12（源码第 5979 行）。L13 是使用点。按每种顺序分别记录事实、证据行与两者是否同时正确。[正序请求](requests/forward.json) · [反序请求](requests/reverse.json) · [原评分依据](../shadow-review.json)

## 实测结果

| 来源选项 | 上一轮正序 | 本轮正序 | 上一轮反序 | 本轮反序 |
|---|---:|---:|---:|---:|
| 解码第 1 个返回值 `base` | 7% | 38% | 18% | 18% |
| 解码第 2 个返回值 `fyToken`（正确） | 36% | **54%** | 70% | **72%** |
| `findPool(base,fyToken)` 的返回值 | 37% | 1% | 9% | 6% |
| 证据不足 | 20% | 7% | 3% | 4% |

正序选中第二个返回值并引用 L12（45%），来源与直接证据均正确。反序也选中第二个返回值，但引用了 L13（66%）。按顺序逐一对比，证据行的选择、各行的返回概率和置信度均与上一轮相同。[正序原始响应](shadow-responses/3f501a80c1e34c71acddf5d3fb5f1fe955424d1c91096d404be78f944ddffc44--forward.json) · [反序原始响应](shadow-responses/3f501a80c1e34c71acddf5d3fb5f1fe955424d1c91096d404be78f944ddffc44--reverse.json)

同一道已知题的两次请求中，来源答对从 1/2 变为 2/2，来源与证据同时答对从 0/2 变为 1/2。成对校验仍为 `degraded`。本轮共用 1,462 tokens，上一轮为 1,410。这一对照仅涵盖该题的两种选项顺序。[逐次反馈](shadow-feedback.json)

在本目录可只读核对实际请求体与冻结哈希。原始响应另有 `request_sha256` 可逐项对照。

```sh
jq -r '.requests[] | "\(.sha256)  requests/\(.order).json"' shadow-input.json | shasum -a 256 -c -
```
