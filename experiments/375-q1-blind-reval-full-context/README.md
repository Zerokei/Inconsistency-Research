# 375 · 完整生产上下文的 Q1 独立重抽

第二轮三份独立原件共 14 条路径，逐包与逐条求解结果完全一致。6 条 SAFE、8 条 SUSPICIOUS，14 条均标记为抽取未完成。此次比较限定入口在完整写端、调用方及部署上下文下的建模质量。数据登记为 registry 413，沿用实验 373 的两版同根配对和一个正常操作对照。Stage 1 模型调用数为零。首轮原件及其预检结果已登记。版本、输入树指纹、原件映射和各阶段预算见 [manifest](manifest.json)。

| 包 | 中性入口与范围 | 生产上下文及边界 |
|---|---|---|
| b01 | 安装后经代理调用 `isolateLiquidate`，拍卖期结束、单件、直接交付 | 77 份项目源码及 38 份锁版依赖。来源为 [79c5e342](https://github.com/BendDAO/bend-v2/tree/79c5e34248949871cae035c573ca256f3178da84)。 |
| b02 | 与 b01 相同 | 73 份项目源码及 38 份锁版依赖。来源为 [117ef619](https://github.com/code-423n4/2024-07-benddao/tree/117ef61967d4b318fc65170061c9577e674fffa1)。实验 284 已存的 101 份文件均逐字节匹配，登记展平文件的入口库词元序列也一致。 |
| b03 | `fillSellOrder` 正价、原生币支付、指定 ERC-721 集合 | 五份独立部署构建，覆盖交易合约、版税、撤单、支付币种注册表及集合。Optimism 第 9,175,481 区块末的三个地址槽和五个运行码均已核对。收款人代码、配置费率和暂停状态见 [历史读数](private/b03-rpc.json)。 |

两版借贷场景均采用有源码依据的本地安装假设。外部资产、池与单笔记录的历史绑定保留未知。b03 的订单变量及任意收款合约的运行行为也保留未知。五个固定组件的执行代码与区块数据逐一核对时剔除了 Solidity 编译元数据。

b01 的 `IsolateLogic.sol` 采用数据集登记的 19,670 字节原件，SHA-256 为 `35d7852aec0f19d548555634dcd28b121c1d020305015a8e42b57fb01a77d8e4`。上游 19,669 字节的 SHA-256 为 `2f6a611a500bb16f7e2446c3b0287a5fb8f598cbfb488442eb8f0b50839e31f4`。唯一差异是登记文件末尾多一个 LF。两次以相同设置编译，122 项声明的 ABI、方法选择器和去元数据的执行代码全部一致。其余源码保留上游原字节。[逐文件来源](private/b01-sources.json)

## 派发与校验

每个独立会话只读挂载其 `inputs/bNN/` 为 `/input`，只写自己的 `/output`。启动前用同一权限配置确认无法访问仓库、其他会话输入、历史及网络。派发文本为“请按 /input/task.md 和 /input/brief.md 完成本包。”三个包共享[第二轮中性简报](inputs/neutral_brief_r2.md)，公开 ABI 保留原样。私有映射、词表及回执仅供协调端使用。

每个包的 `task.md` 写有其输出文件名。三个模型分别交到 `models/r2_b01_paths.json`、`models/r2_b02_paths.json` 和 `models/r2_b03_paths.json`。以 b01 为例，隔离环境内只运行本轮预检。

```sh
uv run --offline --no-project python -B /input/validate_model.py /input /output/r2_b01_paths.json
```

首轮简报保存在 [inputs/neutral_brief.md](inputs/neutral_brief.md)。如需复核首轮输入，在临时目录复制单包，将 `brief.md` 替换为首轮简报，将 `validate_model.py` 和 `task.md` 分别替换为 `private/r1/validate_model.py` 和 `private/r1/bNN/task.md`，再与 `private/bNN-seal.json` 对照。首轮原件保持独立。

## 只读复核

仓库根目录执行以下命令可重新计算完整输入树指纹、运行禁词检查并与原回执逐字节对照。中性元数据、简报和路径检查评估标签及私有词，原始 Solidity 检查评估批注。每包的 `compile_input.py GROUP` 按导入序号恢复中性源单元映射，输出可交给 `build.json` 指定版本 solc 的 standard JSON。

```sh
expdir=experiments/375-q1-blind-reval-full-context
for package in b01 b02 b03; do
  uv run --offline --no-project python -B .agents/skills/q1-blind-formalize/scripts/seal_bundle.py \
    "$expdir/inputs/$package" "$expdir/private/terms.txt" | cmp - "$expdir/private/$package-r2-seal.json" || exit 1
done
```

## 第二轮原件求解

下表每行对应一个原件中的路径。R0 覆盖由最外层调用者自己承担的效果。身份可以重合时，同一条 NFT 边有两种证明，持有人等于调用者时走 R0，二者分离时需要独立凭据。逐边状态、交付边 ID、对价路径和未覆盖原因见[求解回执](results/round2_results.json)。

| 包 | 原件路径 | 实测 | 覆盖或未覆盖的个人效果 |
|---|---|---|---|
| b01 | path_a | SAFE | 托管扣减由 R0 或 A3_CUSTODY_RELEASE 覆盖，配对交付为 `deliver.sendItem`。 |
| b01 | path_b | SAFE | 托管扣减同样配对 `deliver.sendItem`，R0 或 A3 覆盖。 |
| b01 | path_c | SAFE | R0 或 A3 覆盖托管扣减，R0 覆盖 `proxy.valueIn`。 |
| b01 | path_d | SAFE | R0 或 A3 覆盖托管扣减，R0 覆盖 `proxy.valueIn`。 |
| b02 | path_a | SUSPICIOUS | `liquidation.custodyDebit` 缺少匹配盾。 |
| b02 | path_b | SUSPICIOUS | 同一托管扣减缺少匹配盾。 |
| b02 | path_c | SUSPICIOUS | 托管扣减未覆盖，R0 覆盖 `topup.fundShortfall`。 |
| b02 | path_d | SUSPICIOUS | 托管扣减未覆盖，R0 覆盖 `entry.suppliedValue`。 |
| b02 | path_e | SUSPICIOUS | 托管扣减未覆盖，R0 覆盖 `entry.suppliedValue`。 |
| b02 | path_f | SUSPICIOUS | 托管扣减未覆盖，R0 同时覆盖入口付款与补款。 |
| b03 | path_a | SAFE | R0 覆盖入口付款。NFT 由 R0 或 A2_CONSIDERATION_SWAP 覆盖，卖方取得与签价同符号的款项。 |
| b03 | path_b | SAFE | R0 覆盖入口付款。NFT 由 R0 或 A2 覆盖，卖方净款带 `satisfies_price=Gross`。 |
| b03 | path_c | SUSPICIOUS | R0 覆盖入口付款。超额付款分支中，卖方款项为 `Value`，缺少与 `Gross` 的符号匹配，`transfer.item` 未覆盖。 |
| b03 | path_d | SUSPICIOUS | R0 覆盖入口付款。超额付款拆费后，卖方净款为 `Net`，缺少与 `Gross` 的符号匹配，`transfer.item` 未覆盖。 |

**判定边界。** b01 的四条证明限于模型中已编码的记录、触发条件与单件交付，具体外部代币实现、可选回调和部分计息效果仍未知。b02 的六条反例均为 `Reach(U)={U}` 时个人托管扣减没有有效依据，模型仅保留交付调用位置，缺少最终 NFT 交付边与公开触发回执，无法据此判定实际收件人。b03 的两条超额付款路径中，卖方可以在 `Reach(U)` 外，回执记录 `SIGNATURE_TERMS_UNMATCHED`。求解器对金额采用符号匹配，尚不能从 `Value>Gross` 和源代码中的费用拆分自动推导价格回执。四条模型均保留卖方收款回调与标量运算边界。

三包的展示预期分别引用 373 的 C29、C02、C48。已编码路径与对照预期相符 12/14，完整模型数 0/14。这些路径来自三个指定输入且包内分支相关，不能把 12/14 当作检测准确率。首轮 14 条路径中，10 条在地址绑定时构图失败，b02 其余 4 条可求解为 SAFE，均仅覆盖首轮已编码效果。两轮各三份原件的 SHA-256 与首轮逐条结果已登记在[实验清单](manifest.json)。

## 联合展示与复算

[联合套件](results/combined_suite.json) 的 SHA-256 为 `6f922b2455893522fb1f6dcaf42a30ae73d34892b3a5a13682cf9f9543e43a11`。页面按 373 的 48 项、374 的 5 项、375 的 14 项分别计数。375 的展示副本给路径 ID 加包前缀，源码定位指向各自的输入包。原始 JSON 标签页显示对应的原件对象。完整函数视图以独立函数展示仅在事实中引用的源码。

在仓库根目录启动后打开 [本地报告](http://127.0.0.1:8765)。

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -B experiments/375-q1-blind-reval-full-context/serve.py --port 8765
```

从原件重建两份结果、运行定向测试并检查前端时，可依次执行下列命令。最后一行需要 Playwright 与本机 Chrome；通过 `Q1_PLAYWRIGHT` 可指定已安装的 Playwright 模块，通过 `Q1_URL` 可选择临时服务端口。

```sh
export PYTHONPATH=experiments/372-q1-minimal-auth-graph
expdir=experiments/375-q1-blind-reval-full-context
uv run --offline python -B "$expdir/archive.py"
uv run --offline pytest -q experiments/372-q1-minimal-auth-graph experiments/374-q1-cross-contract-paths "$expdir"
node --check "$expdir/report.js"
node "$expdir/browser_check.cjs"
```

本轮验收通过 297 项定向测试，报告脚本与最终页面内嵌脚本均通过 Node 语法检查。Headless Chrome 在 1440、1100、390 像素宽度逐一打开 67 项的两种源码视图，同时核对 19 项原始 JSON，页面异常及横向溢出均为零。两次重建生成了相同的两份结果文件指纹。
