# 按项目审计独立归档的部署源码

GYM 的 Bank 和 Pool 分别有自己的验证记录、编译目标和构建配置。实验 284 以一次部署为一个审计任务，每次只把该部署的生产目标交给 Detector。这样可以核对每一份代码的出处，但 A2 在两次扫描中都看不到完整的 Bank、Pool 关系。实验 291 使用相同两份原始部署源码和同一版 Scanner，只改变审计范围。[原部署编目](../284-scanner-audit-scope/deployments/README.md) · [实验设置](manifest.json)

| GYM 的生产范围 | 生产文件 | 编译依赖文件 | A2 对应 #13 的静态候选 |
|---|---:|---:|---:|
| 只审 Pool | 1 | 15 | 0 |
| 只审 Bank | 1 | 13 | 0 |
| 同审 Bank 和 Pool | 2 | 21 | 1 |

三种范围均运行全部 12 个 Detector。两份原构建都使用 solc 0.8.12，编译设置有差别。合并范围后分别采用两份设置，A2 两次都在 `contracts/GymSinglePool.sol` 第 286 行定位到同一入口。其调用边依据为 `compatible_interface`。本轮没有提供 `singlePoolAddress` 的历史值。A2 仍将项目标记为 `incomplete`，因为另有调用缺少可解析的生产实现。表中只计问题入口的静态候选，未运行 Decider 或 Taint。[逐配置结果与诊断](gym.json) · [登记源码上的独立对照](../290-a2-scope-state/REPORT.md)

## registry 405 的历史部署范围

原部署索引涵盖 58 个正式库案例和 23 个待复核案例。按两个冻结清单的项目字段整理，81 个项目共含 101 份部署构建。以前有 14 个项目拥有多份独立构建。本轮有 11 个项目将多份构建放进同一场景，另有 3 个项目各保留两个独立场景，合计 84 个场景。Code4rena 的原审范围沿用审计提交与文件清单。[逐项目范围、来源指纹及角色](scopes.json)

| 项目 | 本次的范围选择 |
|---|---|
| GFA | 同审主代币和 Reward。构造函数直接创建的合约先在原构建内定位，随后汇入共同清单。 |
| ALP | Vault 实现和代理为生产组件，外部聚合路由作依赖。Vault 的两份同内容归档共用源码，代理使用的异版 OpenZeppelin 依赖保留在自己的导入路径。 |
| UNCX | Ethereum 和 Base 各有一套部署，各建一个场景。 |
| Huma、NETM | 两个项目均保存了同名实现的不同源码。按各自部署版本建场景，缺少把它们作为同一运行配置的依据。 |

逐构建核对了原始源码、角色、配置和编译器包装的指纹，导出后按每份编译配置读回项目范围并复核导入指向。100 份构建完成构造阶段的生产合约核验。WalletLibrary 的旧源码在原编译器下报错，保留其已核实范围以及这次诊断。原编目已有 16 份局部构建、12 个有已知资料缺口的项目，逐项标记保存在范围清单中。这里统计的是可交付的审计输入，漏洞 Recall 仍须通过正式裁决测量。[原部署范围和缺口](../284-scanner-audit-scope/deployments/index.json) · [本轮清单](scopes.json)

## 使用与复核

从仓库根目录按项目名运行。省略 `--detectors` 会执行全部 Detector 的静态阶段。多场景项目从 `list` 的第二列选择 `--scenario`，每个场景中的所有配置共用同一份生产清单。已有的本地实例配置可以通过 `scan --instance-state` 传入，导出源码路径以该场景的 `provenance.json` 为准。

```sh
uv run --offline python experiments/291-project-audit-scope/projects.py list
uv run --offline python experiments/291-project-audit-scope/projects.py export "GYM Network" --output /tmp/gym-audit-input
uv run --offline python experiments/291-project-audit-scope/projects.py scan "GYM Network" --detectors A2 --output /tmp/gym-audit-run
```

各轮报告保存在输出目录的 `profile-*/report.json`。任一 Detector 标记为 `incomplete` 时，`scan` 返回退出码 2，报告仍保留已生成的候选和缺失证据。

从现有材料只读复算两份冻结结果。命令使用本机原始源码和已安装的历史编译器，各版本的定位方式见[实验 282](../282-scanner-source-intake/REPORT.md)。

```sh
uv run --offline python experiments/291-project-audit-scope/projects.py check
uv run --offline python experiments/291-project-audit-scope/gym.py
```

独立版支持用 `scanner project-scope` 组合其他项目的部署成员。旧 Scanner 0.3.4 的源代码与依赖锁另存为本目录的 `scanner-0.3.4.tar.gz`，源码和归档指纹见实验设置。[独立版项目清单格式](../../Scanner/README.md#按项目组织多份部署源码)
