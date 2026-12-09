# 经济 Detector 离线验收

```sh
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline --project Scanner python Scanner/validation/economics.py . --output /private/tmp/scanner-economic-validation.json
```

以 registry_version 247 的冻结入口对照 Scanner 的候选、源码证据、编译器声明、请求 SHA-256 和回执裁决。输出包含源码 SHA-256、入口行号、候选数和各阶段结果。命令使用已有本地编译器和回执，模型调用为零。

| 家族 | 冻结入口 | 验收结果 |
|---|---|---|
| E1 | ShadowFi L664、L961，Safemoon L922，RToken L2226 | 4 份候选与请求一致。Safemoon 的 20,000 token 回执命中缓存，保留 `excluded`。 |
| E2 | AnyswapV4Router L264、L389、L483，Join L1963、L2050 | 5 份候选与请求一致。Anyswap 的 3 份 20,000 token 回执命中缓存，均为 `confirmed`。 |
| E3 | TSURUWrapper L1821、L1833、L1860 | 3 份效果、源码片段和请求一致。缓存复核为 1 个 `confirmed` 和 2 个 `excluded`。 |

5 份历史回执的预算为 4,000 token。验收核对其原始请求与裁决，同一入口的 20,000 token 请求保持 `missing_receipt`。E1 的 RToken 来自实验 220 的补充面板，验收时显式指定该合约。E2 的 Anyswap 使用实际版本为 0.8.1 的本地编译器。

```sh
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline --project Scanner python Scanner/validation/economics_contexts.py . --output /private/tmp/scanner-economic-context-validation.json
```

E3 的 10 个多文件源码按冻结指纹补齐本地依赖后，31 个候选入口全部匹配。将文档编号解引用到源码后，31 个入口的结构化效果与片段一致。原始效果指纹逐字节匹配 10 个入口，其余 21 个入口的编译器 AST 编号不同。BasePortfolioV2 的 5 个入口使用冻结清单中显式指定的抽象合约。多文件对照止于静态证据阶段。

## 全量冻结队列

| 家族 | 源码候选 | 结构化效果 | 20,000 token 请求 |
|---|---|---|---|
| E1 · 220 | 18 个入口一致，含 3 个空队列 | 15 个组包入口逐字节一致 | 15 份与冻结包升至当前预算后的字节一致 |
| E2 · 251 | 33 个候选一致，含 27 个生产入口与 6 个历史补充 | 33 个逐字节一致 | 33 个逐字节一致，对应 27 个唯一请求 |
| E3 · 248 | 513 个候选一致 | 492 个冻结效果指纹一致，21 个效果在解引用文档编号后相同 | 510 个可组包入口中 487 个逐字节一致，21 个仅 AST 编号有差异，1 个补齐同编译器项目后等价，1 个跨编译器上下文有缺口 |

E3 使用 215 的编译上下文。对继承的入口，宿主源码按冻结清单核对，声明源码按同一次编译的依赖核对。`InvestmentManager` L500 同时提供 `LiquidityPool` 及其原始依赖即可恢复实现片段，合并编译分配的 AST 编号不同。`MinterReconstructed` L27 在原队列同时使用 Solidity 0.8.19 与 0.8.0 的独立编译结果，本地单编译器运行缺少 `landNFT` 实现片段。3 个原始组包失败是 `LiquidXv2Zap` L400 与 `RabbitHoleTickets` L2044、L2053。所有不同字节的请求均保留独立哈希。

```sh
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline --project Scanner python Scanner/validation/economics_full.py . --output /private/tmp/scanner-economic-full
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline --project Scanner python Scanner/validation/economics_wire.py . /private/tmp/scanner-economic-full --output /private/tmp/scanner-economic-wires.json
UV_CACHE_DIR=/private/tmp/pair-uv uv run --offline python Scanner/validation/economics_scores.py .
```

234、238、248 和 251 的原评分校验通过。234 与 251 的 #77 任务 `b4dc3c6429c7c805c659` 引用仓库现行内容不同的 `case.json`，评分脚本在独立进程内使用 Git 中 SHA-256 与清单相符的字节，其余引用直接读取工作区。冻结数据与工作区资料均保持原样。

E2 的 27 个生产候选中，原评测有 4 个缺少可用回执，23 个有裁决的入口里 20 个沿用旧预算。上表的 33 个请求比较的是同一预算下重建的字节；不同预算的原始回执只用于核对当次历史记录。
