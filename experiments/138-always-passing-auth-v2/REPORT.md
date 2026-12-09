# Detector A v2 · 地址与简单读取

在 registry_version 235 的 99 个生产源码包（117 个纳入案例、160 份输入）上，v2 比 v1 多编码 1,033 条显式检查，多证明 2 条恒放行，多产生 2 个 Taint 候选。两份新增请求均取得有效的 `excluded` 裁决。原来的四个开发 GT 全部保留，新增确认 GT 为 0。[对照结果](score.json) · [逐份裁决](taint-results.json)

| 指标 | v1 | v2 | 变化 |
|---|---:|---:|---:|
| 枚举显式检查 | 5,542 | 5,542 | 0 |
| 成功编码 | 1,612（29.1%） | 2,645（47.7%） | +1,033 |
| 未编码 | 3,930 | 2,897 | −1,033 |
| 拒绝条件自身不可满足 | 6 | 8 | +2 |
| 仅在前序条件下冗余 | 0 | 0 | 0 |
| 丢弃身份谓词的 modifier 候选 | 7 | 7 | 0 |
| 去重 Taint 候选 | 13 | 15 | +2 |
| 产生候选的源码包 | 9 | 9 | 0 |
| 有效确认／排除／未决／无效回执 | 5／3／4／1 | 5／5／4／1 | 排除 +2 |
| 已确认独立 GT | 4 | 4 | 0 |

已确认报警按独立根因合并，两版均为 TP 4、Other_TP 0、FP 0。四项开发目标中的 FN 为 0，开发集 Recall 为 4/4，已确认根因的 Precision 为 4/4。两版均有 4 份未决、1 份无效回执。该分母只支持这四个开发目标的召回评价。[v1 评估边界](../135-always-passing-auth/REPORT.md)

## 两条新增检查

Gro 的 `Buoy3Pool._stableToUsd` 与 `Buoy3Pool._stableToLp` 都接收 `uint256[N_COINS] memory tokenAmounts`，并检查 `require(tokenAmounts.length == N_COINS)`。数组长度已由参数类型固定为 3，因此两个条件均恒真。两个内部换算函数在此处只检查数组形状。两份独立 Taint 回执均将其排除，本地逐根因复核也得到相同结果。在冻结 registry 中，这份源码只登记于 Gro H-03。H-03 的授权根因位于 `Controller.distributeStrategyGainLoss`，已由 v1 命中。[长度常量](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L724) · [第一处检查](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L4627) · [第二处检查](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L4637) · [按源码哈希与登记根因复核](local-review.json)

| 原开发 GT | v1 命中 | v2 命中 | 有效确认请求数 |
|---|---|---|---:|
| Curves H-05 | 是 | 是 | 2 |
| RabbitHole H-01 | 是 | 是 | 1 |
| Lybra H3 | 是 | 是 | 1 |
| Gro H-03 | 是 | 是 | 1 |

## 运行口径

使用 v1 的源码清单、生产边界、TaskBuilder、模型、提示词和计分单位。逐包从源码重新运行 v1，要求计数与证据包和冻结文件一致，再对同一 AST 运行 v2。对新增和移除的检查按项目、源码路径、字节区间和原因核对。13 份历史候选均保留，完整 API 请求逐字节相同，复用各自原始回执及其有效性状态。只有新增的两份实际派发，使用 `gpt-6-luna`、high、无工具、`store=false`。逐份复核请求摘要、响应与证据 ID 后再按根因去重。[实验清单](manifest.json) · [冻结请求摘要](lock.json) · [新增回执](receipts/)

地址扩展支持零地址、本合约地址和相关的地址类型推断。简单读取支持编译器已绑定的一层标量 mapping 或数组下标，以及简单数组或 bytes 的长度。固定数组长度取自编译器的具体类型。对同一容器使用按键取值的函数，容器或键不同不强制值不同。数组访问额外建模越界回滚，按 `&&`、`||` 的短路语义确定哪些访问会执行。局部前提沿用 v1 的直线路径和状态变更截断规则，两种已知的纯地址转换可保留前提。本轮求解得到 0 个 `unknown`。一般外部调用及复杂状态读取仍在此求解范围以外。[v2 Detector](detector.cjs) · [编码与求解](proof.cjs)

## 核验与重建

从仓库根目录运行，依赖与 v1 相同。前三条为只读核验，覆盖合成语义对照、15 份模型裁决以及两版的根因计分。重建会对源码清单、源码字节、基线实现、候选和结果做核对，将产物写入新路径。

```sh
node --test experiments/{135-always-passing-auth,138-always-passing-auth-v2}/detector.test.cjs
uv run --offline python experiments/138-always-passing-auth-v2/taint.py verify
node experiments/138-always-passing-auth-v2/evaluate.cjs | cmp - experiments/138-always-passing-auth-v2/score.json
rebuild_dir=$(mktemp -d)
node experiments/138-always-passing-auth-v2/build.cjs --out "$rebuild_dir/candidates.json.gz"
cmp "$rebuild_dir/candidates.json.gz" experiments/138-always-passing-auth-v2/candidates.json.gz
```
