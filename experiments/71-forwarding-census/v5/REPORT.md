# 实验 71 v5　核对 calldata 前四字节的来源

重扫 registry 204 已冻结的 94 个项目和 150 个源码单元。证明 calldata 前四字节固定后，转发候选从 **92 条路径、37 个入口**降为 **82 条路径、30 个入口**。叠加实验 74 的 26 条冻结不可达证明后，送审规模为 **56 条路径、30 个入口**。本次复跑产生静态候选，后一道的数量按相同路径身份复算。[逐项目结果](run-1/results.json) · [独立评分](run-1/evaluation.json)

## 证明条件

每个普通 `CALL` 的候选规则检查 calldata 的前四字节。报告为接收地址、选择器操作数、其余 ABI 参数各自保存源码范围。接口方法的 `.selector` 由可解析的方法声明确定，`abi.encodeCall` 的选择器由其已解析的方法引用确定。接收地址和被编码的参数可以来自入口输入。

证明可以通过使用期间未改写的局部变量、调用位置一致的私有函数实参，以及可解析且各返回值采用同一选择器的编码函数传递。跨文件定位要求源码包一致，并核对明确的导入名和登记文件或展平区段。存在其他可能的选择器、间接调用、内存改写、循环重入同一调用点或缺少所需声明时，本轮保留原有候选。筛选规则只判定实验 71 的函数选择条件。[实现](selectors.py) · [路径口径](../PROTOCOL.md)

## 工作量变化

| 项目 | 实验 71 v4 路径 → v5 | 实验 71 v4 去重入口 → v5 | 固定选择器 |
|---|---:|---:|---|
| 88mph / NFT | 3 → 0 | 3 → 0 | `onERC721Received` |
| ALP / StableCoinVault | 14 → 11 | 6 → 6 | `approve` |
| Olas | 3 → 0 | 3 → 0 | `verifyInstanceAndGetEmissionsAmount` |
| PoolTogether Draw Auction | 1 → 0 | 1 → 0 | `rngComplete` |
| **全部 94 个项目** | **92 → 82** | **37 → 30** | 4 个调用点涉及 10 条路径 |

ALP 的三条路径共享库内调用点。上游 `forceApprove` 将 `token.approve` 编码后传入私有函数，去掉这三条证据后相关入口仍有其他候选见证。[ALP 编码](../../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L401)

PoolTogether 的编码函数来自同登记案例的命名导入，源码明确写出 `rngComplete.selector`。这个证明不要求构建完整合约，依据的是此次调用所需的选择器片段和声明。[PoolTogether 编码](../../../datasets/test_cases/pooltogether-draw-h2/buggy/RngAuctionRelayer.f1c6d14a.sol#L31)

## GT 和对照

| 冻结核对项 | 保留结果 |
|---|---:|
| 原登记 GT 018、023、036、101、173 的业务见证 | 5/5 |
| 081 Decent UTB 的条件性见证 | 2/2 |
| 源码条件相容的相邻对照，含上述 081 两条 | 10/10 |
| 实验 74 的全部保留对照 | 15/15 |
| 056 Pickle 转换器末帧 | 1/1 |

056 的完整跨 `delegatecall` 路径在 v4 和 v5 中均缺少连接证据。15 条对照由 5 条原登记业务见证和 10 条相邻对照构成。候选生成完成后，独立评分按 v4 冻结的源码位置、调用帧及路径身份核对 GT 和对照。[冻结输入](manifest.json) · [逐项保留结果](run-1/evaluation.json)

## 接入 SMTChecker 后的实际复跑

复跑入口直接读取 v5 筛选留下的 82 条路径，按实验 74 的 registry 205 编译范围、验证条件和预算重新求解。共 76 条提交求解，发起 135 次查询。6 条因编译依赖未解析保留为未知。运行耗时 28.12 秒。[接入代码](smt/run.cjs) · [运行清单](smt/manifest.json) · [本轮求解记录](smt/run-1/results.json.gz)

| SMTChecker 结果 | 路径数 |
|---|---:|
| 新求解证明不可达 | 26 |
| 条件相容，保留 | 34 |
| 未知，保留 | 22 |
| **两层筛选后保留** | **56 条，覆盖 30 个去重入口** |

独立评分在求解结果保存后读取实验 74 的历史结果，核对出相同的 26 个排除身份。82 条的判定、原因、公式哈希和查询次数均与同路径的历史记录一致。原 5 条 GT 业务见证、081 的两条条件性路径及 15 条保留对照均在本轮输出。15 条对照中 8 条条件相容、7 条未知。056 的转换器末帧继续保留，完整连接仍待核。[实际复跑评估](smt/run-1/evaluation.json)

从仓库根目录运行以下命令。第一条在独立新目录执行求解。第二条只读核验已保存的实际复跑记录、冻结对照和汇总。

```sh
node experiments/71-forwarding-census/v5/smt/run.cjs NEW_DIRECTORY
node experiments/71-forwarding-census/v5/smt/score.cjs experiments/71-forwarding-census/v5/smt/run-1
```

SMT v2 对同一批 82 条路径重新求解。补齐 ALP 和 Pickle 的同版本依赖并改进条件抽取后，22 条未知全部转为条件相容。排除和保留的路径集合与首次复跑一致。[SMT v2 复跑报告](smt/v2/REPORT.md)

## 复现

以下命令从仓库根目录运行。第一条重新扫描并逐字节核对结果，第二条只读核对评估，第三条运行定向回归。静态层的 `--output` 以及评分层的 `--write` 用于独立新目录重建结果。

```sh
uv run --offline --no-sync --no-cache python experiments/71-forwarding-census/v5/run.py --check experiments/71-forwarding-census/v5/run-1
uv run --offline --no-sync --no-cache python experiments/71-forwarding-census/v5/evaluate.py experiments/71-forwarding-census/v5/run-1
uv run --offline --no-sync --no-cache pytest -q experiments/71-forwarding-census
```
