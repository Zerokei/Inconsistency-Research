# 实验 163 · 正常业务测试给出了哪些授权证据

在 registry_version 236 的 32 个开发入口和实验 155 的 7 个项目对照上，复用 162 的初判。按开发中遇到的争议选择 Vader 和 Decent 两个项目。通过比对函数体的精确字节，将 8 个 Vader 入口、3 个 Decent 入口绑定到原版本。来自同一项目的入口获得相同的普通业务测试片段。测试和原始生产源码进入审查，GT、报告及评估标签仅用于评分。这里审阅的是测试代码及其断言，未运行链上交易或执行原协议测试套件。[预登记](manifest.json) · [代码片段、版本和哈希](evidence.json)

- Vader 的 11 个测试文件里共有 26 次 `router.addLiquidity`，直接调用 `pools.addLiquidity` 和 `pools.sync` 均为 0。部分断言读取入金后的池余额和 LP 份额。测试没有断言既存余额应归谁。[Router 测试](https://github.com/code-423n4/2021-04-vader/blob/3041f20c920821b89d01f652867d5207d18c8703/vader-protocol/test/3_router.js#L90-L110)
- Decent 的 UTB 正常路由测试显式设置非零协议费，并检查收费器余额。底层 Router 的独立用例则直接由 Alice 发起桥接，检查余额变化与目标处理。两者使用独立设置，后者未断言它欠 UTB 的同一笔费。[UTB 测试](https://github.com/code-423n4/2024-01-decent/blob/011f62059f3a0b1f3577c8ccd1140f0cf3e7bb29/test/UTBExactOutRoutesTestEth2Eth.t.sol#L196-L231) · [收费断言](https://github.com/code-423n4/2024-01-decent/blob/011f62059f3a0b1f3577c8ccd1140f0cf3e7bb29/test/helpers/UTBCommonAssertions.sol#L19-L40) · [Router 测试](https://github.com/decentxyz/decent-bridge/blob/7f90fd4489551b69c20d11eeecb17a3f564afb18/test/DecentEthRouterEth2Eth.t.sol#L45-L59)

7 个入口触发双次复核，14 份新回执中 11 份通过语义格式校验，3 份引用未通过逐字校验。对未形成双次一致证据的主张保留初判。32 项有有效初判，9 TP、2 FP、3 Other_TP、1 FN，家族 Precision 81.82%、Recall 90%。7 个项目对照无新增报警。开发集未取得净收益。[逐项回执判定](decisions.json) · [根因评分](results.json)

从仓库根目录只读复算。还原原始片段时，向 `sources.py verify` 提供 Vader 的固定提交目录、UTB 固定 Git 树清单和对应源码压缩包。固定提交与输入文件的摘要见证据表及程序。

```sh
uv run --offline python experiments/163-receiver-normal-tests/trial.py verify | diff - experiments/163-receiver-normal-tests/decisions.json
uv run --offline python experiments/163-receiver-normal-tests/score.py | diff - experiments/163-receiver-normal-tests/results.json
```
