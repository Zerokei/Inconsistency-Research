# 实验 341 · 已授权的 NFT 转记还会报多少次警

以实验 340 的 2847 条实际报警为起点。8 份专项配置原有 449 条报警，本版 Scanner 从源码重跑得到 **383 条**，减少 **66 条（14.7%）**，新增 0 条。33 个宿主入口各少报一项扣账和一项收款人决定。按场景、文件和字节区间合并后涉及 12 个源码位置。面板内原有 6 个同根因 GT 的见证全部保留。其余 92 份配置沿用上轮归档，本轮没有测得新版全库报警数或新版全库 recall。[逐行变动和 GT 见证](results.json)

## 如何选样

先读 registry_version 412 修订 2 的全部冻结报告。2847 条中有 1154 条账本增记、776 条付款目的地、325 条扣账。按授权线索进一步分组，162 条报警的图中出现了 NFT 单项授权或全局操作员查询，分布于 7 个审计场景、8 份配置。选择这 8 份配置的全部 449 条报警作前后对照。选样可以识别接口名，运行中的授权判断只采信编译得到的查询与实际账本的关系。[固定输入、筛选条件与预算](manifest.json)

| 审计配置 | 原报警 | 本轮 | 消掉 |
|---|---:|---:|---:|
| Vader 2021-11 | 94 | 70 | 24 |
| Lens | 33 | 15 | 18 |
| Init Capital | 84 | 72 | 12 |
| RabbitHole | 24 | 18 | 6 |
| 含 NovoNFT 的部署配置 | 115 | 109 | 6 |
| 含 P404NFT 的两份配置 | 76 | 76 | 0 |
| 含 ExchangeV4 的部署配置 | 23 | 23 | 0 |
| **合计** | **449** | **383** | **66** |

## 哪一项授权覆盖了哪两个决定

以 Vader 的 BasePoolV2 为例。继承的 ERC721 实现第 158 行要求 caller 是该 token 的持有人、单项获准者或持有人的操作员；第 334 行确认转出方是该 token 的持有人；第 342–344 行从转出方扣一单位、给收款方加一单位、把同一 token 的所有权写给该收款方。原图分别对第 342 行的扣账和第 343 行的收款人选择报警。

新抽取器先在当前编译宿主上解析所有权、授权与余额查询实际返回的存储位置，再从成功路径确认授权门槛、token 身份、两端账户和所有权写入。两个决定各获得指向本次转记的依据。另一项资产、另一个 token 或同一入口的附带操作仍需要各自的依据。转记前的未建模调用会中止证明，转记完成后才发生的回调与汇编可以按执行顺序区分。匿名图规则与 Decider 提示词沿用上轮。[查询投影](../../Scanner/scanner/authorization/collection_views.cjs) · [操作绑定](../../Scanner/scanner/authorization/collection_transfer.py)

对所有发生变化的决定逐一重解，单独移除新依据后恢复旧风险位。66 条中 33 条是 E1 扣账、33 条是 E2 目的地。消掉的行均来自 162 条选样线索；其余 96 条仍然报警。若直接过滤所有带这条线索的报警，#77 和荷兰拍买方同意这两个 GT 的原有见证会全部消失。本轮实际保留了两者及面板内另外四个同根因 GT。[逐图消融和计分程序](evaluate.py)

源码构造对照按正常 Scanner 入口编译，验证了同 token 授权、检查另一个 token、可绕过的检查、扣账账户未绑定、两侧单位不一致、同一入口的额外扣账，以及未建模操作出现在转记前后的区别。独立的源码测试套件通过 49 项测试与 48 个子测试。专项复用 77 份不同的语义回执，新增模型请求为 0。[源码对照](../../Scanner/tests/test_collection_transfer.py)

## 接续

本轮选取的是含 NFT 授权查询的配置，14.7% 是该面板报告行的降幅。其余 92 份配置和全部剩余 FP 的数量未在本轮验收。另一批更大的候选来自 1154 条账本增记，其中 785 条的图没有生成任何依据，涉及 58 个场景。在这 785 条中，111 条来自三参数的 `transferFrom`，68 条来自两参数的 `transfer`。适合先验证一次转账中能否把付款账户的扣减传递给收方增记，以及附带手续费和独立增记能否正确区分。这 179 条是选样范围，实际消警数待测。

## 复算

在仓库根目录执行。第一行约一秒，可用于修改绑定规则后的第一轮回归；第二行从冻结结果复算报告，无需重扫。项目扫描默认跑一个正常 NFT 转记项目和一个带相似授权检查的真实 GT 项目。加 `--panel` 才重跑全部 8 份配置，同一版本已产出的项目结果会复用。

```sh
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_collection_transfer.py
uv run --offline python experiments/341-scoped-transfer-authority/evaluate.py
uv run --offline python experiments/341-scoped-transfer-authority/run.py /tmp/scanner-item-panel
uv run --offline python experiments/341-scoped-transfer-authority/run.py /tmp/scanner-item-panel --panel
```

[归档指纹](artifacts.json)固定了本轮源码扫描与计分数据。还原旧版时在单独检出目录用本实验 `original/` 的四份文件覆盖 Scanner 授权模块的对应文件，并移出新增的 `collection_views.cjs` 与 `collection_transfer.py`。还原的实现 SHA-256 已与实验 340 的 dev7 指纹核对。
