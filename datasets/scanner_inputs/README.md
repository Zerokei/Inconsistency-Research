# Scanner 的补充源码

重审有已登记输入的项目时，使用[项目清单](r405/projects/index.json)。PoolTogether 七月和八月保留各自的原审范围。NOVO、ALP 和 DODO 按已核验的历史区块组织项目，WalletLibrary 使用原验证版本 solc 0.4.10。Vader V1 标记编译依赖为兼容版本。运行入口同时核对范围、来源、编译配置与编译器指纹。[取证和复测结果](../../experiments/295-project-input-recovery/REPORT.md)

扫描保留输出目录旁的 `.input` 目录，其中有报告指向的实际源码。已有同名输入时会核对全套文件。

```sh
uv run --offline python misc/dataset-workbench/project_inputs.py scan \
  formal-c4-pooltogether-august --detectors A2 --static-only --output /tmp/scanner-pooltogether-august
```

### PoolTogether 八月的同链部署

项目的同链集成测试在构造 `RngRelayAuction` 时传入同次创建的 `RngAuctionRelayerDirect`。要按这个部署分析，选用 `direct-integration-r1.json`。配置给出构造完成后 `auction.rngAuctionRelayer` 这个 immutable 字段的值。正常测试用作构造参数的依据，生产审计范围为 17 份源码，另有 97 份编译依赖。[部署配置](../test_cases/pooltogether-draw-h2/description/assets/audit-fixtures/direct-integration-r1.json) · [构造参数](../test_cases/pooltogether-draw-h2/description/assets/audit-fixtures/docs/scenario/DirectIntegration.t.sol.txt#L54)

```sh
uv run --offline python misc/dataset-workbench/project_inputs.py scan \
  formal-c4-pooltogether-august --detectors A2 --static-only \
  --instance-state datasets/test_cases/pooltogether-draw-h2/description/assets/audit-fixtures/direct-integration-r1.json \
  --output /tmp/scanner-pooltogether-direct
```

`export` 也接受同一选项。导出目录中的 `instance-state.json` 可直接交给 `scanner state`。项目入口按配置中的 SHA-256 核验实例源码和依据，随导出保留引用的文件。[实例查询](../../Scanner/README.md#给审计提供部分实例状态)

[r405 输入索引](r405/index.json)保存正式案例和待人工复核案例的补源包与编译结果。[逐案表](../../experiments/282-scanner-source-intake/CASES.md)可按项目查找可导出的包和待补的依赖。每个包对应一个可兼容的编译上下文，同案不同版本、链或部署有独立记录。原始案例、人工复核状态和论文样本身份仍由各自的 registry 提供。

这些包用于登记组件范围的检测。开展项目级评测时，按原审清单或当期部署另行核实、冻结生产文件范围，把清单和对应版本的源码交给 Scanner。仅删除旧包的合约白名单无法恢复原审涵盖的其他源码。[项目级输入方式](../../Scanner/README.md#选择源码与编译器)

## 按原审范围导出 Foundry 项目

新一轮审计使用[当前项目索引](r405/projects/index.json)选择已核验的输入。PoolTogether 2023 年 7 月的项目 ID 为 `formal-c4-pooltogether-july`。下面的命令在本地导出 14 份生产源码和沿导入找到的 56 份编译依赖，同时核对文件角色、源码指纹及 solc 实际绑定的导入。项目包已保存所需源码，导出时无需 GitHub 或 Forge。[范围与来源](r405/projects/pooltogether-july/provenance.json)

```sh
uv run --offline python misc/dataset-workbench/foundry_project.py export formal-c4-pooltogether-july --output /tmp/pooltogether-july-audit
```

将导出目录的 `project/`、`scope.txt` 和 `build.json` 分别交给 Scanner 的项目参数、`--audit-scope` 和 `--config`，使用 solc 0.8.17。同一份清单适用于所有 Detector。其他含 Foundry 子模块的原审项目可用同一工具的 `prepare` 从固定提交和原审清单生成新包。[完整命令与四组对照](../../experiments/293-foundry-project-inputs/REPORT.md)

## 历史部署与登记组件

registry 405 的历史部署可按项目名导出或扫描。GYM 的 Bank 和 Pool 同属生产范围，各自的源码来源、编译配置和共同依赖均可追溯。跨链或相互替代的版本通过场景名区分。[项目清单和运行方法](../../experiments/291-project-audit-scope/REPORT.md)

`ready` 表示 Scanner 已按指定版本取得全部类型树，编译后实际选中的生产声明与该包的白名单逐项相符。`context_only` 表示该组源码仅供理解生产合约的上下文，`incomplete_imports` 表示仍有导入缺口。案例可以同时有完整的局部包与待补的项目包。可读重建与分析报告在原案例中查阅。

从仓库根目录导出一个就绪包。最后一个参数指定新的本地目录。

```sh
uv run --offline python experiments/282-scanner-source-intake/inputs.py export \
  pending_review/1inch-fusion-v1-2025-03/sourcify-1-a88800cd213da5ae406ce248380802bd53b47647.json \
  --output /tmp/scanner-fusion-input
```

导出目录中的 `project/` 是 Solidity 源码，`scope.json` 给出生产文件、允许的合约声明、仅作依赖的文件与展平段，`solc.cjs` 在本机研究环境加载该包的已核验编译器。运行现有 Scanner 时同时指定三者：

```sh
(cd Scanner && uv run --offline python -m scanner scan /tmp/scanner-fusion-input/project \
  --config /tmp/scanner-fusion-input/scope.json --solc-js /tmp/scanner-fusion-input/solc.cjs \
  --static-only --output /tmp/scanner-fusion-output)
```

[r405/objects](r405/objects) 按未压缩内容的 SHA-256 去重保存原字节。导出会重新核对源码和范围；来源、审核记录和 GT 不写入 Scanner 输入。完整的编译器恢复、来源版本和限制见[实验 282](../../experiments/282-scanner-source-intake/REPORT.md)。
