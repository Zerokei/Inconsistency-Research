# ⑥-B 业务配置地址写入端到端开发集复测

registry_version 237。四个开发项目从登记源码、固定 solc 编译、静态选材、五个入口的模型审阅到逐根因复核全部完成。四个登记问题均得到终审确认。第五个入口是同合约对照，模型识别管理员检查，对初始角色取得时的部署条件弃权。[五份裁决](results.json) · [逐根因核对](adjudications.json) · [得分与回执校验](scores.json)

| GT 或对照 | 入口 | 首轮 181 | 复测 182 | 复测结果中的依据 |
|---|---|---|---|---|
| #9 Curves | setCurves | confirmed | confirmed | 任意替换共享账本，持有人费用申领依赖其余额和供应量 |
| #37 Rikkei | setOracleData | confirmed | confirmed | 任意替换指定资产的价格源，getUnderlyingPrice 使用该地址 |
| #39 HPAY | setToken | confirmed | confirmed | 任意改写质押和奖励资产，后续存取及发奖依赖相同配置 |
| #59 EtherCartel | DrugDealer | refuted | confirmed | 编译器判定为普通公开函数，可重复改写买卖手续费收款方 |
| HPAY 权限对照 | setTaxAddresses | refuted | unresolved | 识别 DEFAULT_ADMIN_ROLE 检查，提出初始管理员归属依赖部署事实 |

## 如何解读

按四个登记目标和一个同项目对照，4 个模型报警逐项匹配到 4 个已登记授权根因，4 TP、0 Other_TP、0 FP、0 FN。开发集家族 Precision 为 4/4，Recall 为 4/4。5 个完整回执中另有 1 个 unresolved，未产生报警；它也不能作为已确认的真阴性。HPAY 的同一 setToken 入口改写两个地址，统计时合并。上述数字只描述四个已知开发项目。正式 Scanner 覆盖矩阵仍采用已选家族的冻结结果。

首轮给出的源码已包含合约名称和函数声明，模型却把 EtherCartel 的函数判成了构造函数。本轮只向每份模型输入追加一项固定版本 solc 的声明信息，包含生产合约、声明合约、可见性、函数种类和构造函数标志。证据由同一源码的编译结果生成，对所有入口一视同仁。五项均重新请求，无历史答复或 GT 进入模型；同一模型和预算下每个输入只采样一次。编译器证据的普遍增益及待核对照的分流稳定性仍需独立样本测量。[首轮报告](../181-business-config-e2e/REPORT.md) · [确切输入与预算](manifest.json)

## 运行与核验

在仓库根目录，`uv run --offline python experiments/182-business-config-compiler-facts/e2e182.py run` 是本开发集的 E2E 入口。它从四份原始归档源码重建选材，复核输入哈希，逐入口执行或复用同请求的真实裁决。初次执行模型请求需要既有 OpenAI 服务凭据和网络访问。逐根因复核独立存于 adjudications.json。

只读复核与回归检查如下。verify 重新编译、重建输入、核对请求身份并解析原始模型回执；score 再比对登记根因、回执哈希和指标。两条命令均离线运行。

```sh
uv run --offline python experiments/182-business-config-compiler-facts/e2e182.py verify
uv run --offline python experiments/182-business-config-compiler-facts/e2e182.py score
node --test experiments/182-business-config-compiler-facts/test.cjs
uv run --offline pytest -q experiments/181-business-config-e2e/test_e2e.py
```
