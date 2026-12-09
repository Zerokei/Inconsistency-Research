# 历史部署范围

本目录按 registry 405 盘点正式区的 58 个历史部署案例和待复核区的 23 个 DeFiHackLabs 事件。每个 job 以可独立核实的一次历史部署构建为单位，登记原始编译目标、生产 Solidity 文件与编译依赖。单个部署范围无法推出整个协议或全部市场的完整审计范围。

已核对 101 个构建，覆盖全部 81 个案例，其中 85 个完整构建、16 个局部构建。12 个案例还有历史实例或源码缺口，详见 [index.json](index.json) 中的 `gaps`。

- 正式区优先使用 Git 树 `1f4e981c325a27283d28a96027b953b49e83ce10` 中按链和地址保存的 Explorer 验证响应。保留 `SourceCode` 原始内容，使用归档编译器版本，并核对目标 ABI。多源文件归档只保留该编译目标的传递导入。Sourcify 或独立的历史部署附件提供额外有证据的构建，见 [formal-evidence.json](formal-evidence.json)。
- 待复核区以归档 Sourcify `compilationTarget` 定位生产文件，重新按 Keccak-256 核对每个源码单元，并用原编译器检查声明和导入闭包。复用实验 282 的内容对象恢复原字节。Secured Finance 使用官方 `1.5.0` 的三份部署工件，其事发逐市场实例绑定仍待确认。
- 同一生产文件中的其他声明与独立的展平依赖段按原文件 SHA-256 划为依赖。特殊历史编译器、代理或多链部署的未核实部分写入 `gaps`。Carrot Pool 和 LAND NFT Minter 缺匹配的原始源码，索引中的局部范围分别来自可核实的 Carrot Token 与 landNFT 历史构建。重建文本不进入部署任务。
- #48 MorphToken 的历史 Explorer 源和对应 ABI 均通过核对。实际输入保留 CRLF 和原始 pragma；数据集展平版的其余 222 行与原归档逐行相同。坐标对应关系独立保存在 [morph-source-map.json](morph-source-map.json)。

在仓库根目录离线恢复和核对输入。

```sh
uv run --offline python experiments/284-scanner-audit-scope/deployments/prepare.py
```

编译器由实验 282 的本地加载入口固定。脚本生成 [index.json](index.json) 和 `.inputs/`，并使用 Scanner 的源码读取器核对生产文件及输入指纹。整个过程使用本地文件，不调用模型、不发送链上请求。
