# Astrid prepared-chain 独立复核

复核日期：2026-10-30。只读检查 `prepare_astrid.py`、`prepared-chain/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report.json`、`prepared-assets/astrid/source-context.json`、`astrid/sources/source-manifest.json` 与 `additional-files-plan.json`；未修改 canonical 数据。

## 核验结果

- 80 个新增 Solidity 条目全部来自四个经 Sourcify `creationMatch` 和 `runtimeMatch` 标记为 `exact_match` 的实现：StrategyManager `0x5d25…342fb`（28 个源单元）、DelegationManager `0xf97e…75e4`（21）、Slasher `0xef31…d6d8`（15）、共用 Strategy 实现 `0xdfda…46d3`（16）。各自 `source_version` 均为 chain 1、对应实现地址、block 18448168；来源 URL 与其 Sourcify v2 地址路径匹配。
- 独立复算新增 80 项：upstream 源文件存在，SHA-256 同时匹配源清单与 prepared fixed 文件条目，行数匹配；additional-files-plan 中每个 source 都存在且其 SHA-256 正确。四组编译单元分别保留各自的 `src/` 或 `lib/` source-unit 路径、编译器版本 0.8.12 和 remappings；没有将 Git 项目 `.deps/npm` 与 EigenLayer 的 `lib/` 依赖混成一个编译根。
- 新增 80 项没有包含 `AstridProtocol.sol`。fixed 清单中已有的 `../fixed/AstridProtocol.sol` 是原 Git 修复提交 `2d02ccc…` 的项目源码文件，并非本次新加入的历史易受攻击实现；链上历史实现 `0x4d5b…` 与另一个登记地址 `0xa9f08…` 均未进入新增 fixed 源码。脚本与摘要也明确声明不证明该 Git fixed commit 曾部署到事故代理。
- 所有新增源码版本锚点都与 `versions` 中四个 chain/address/block 记录一一对应；未发现把当前 getter 冒充成攻击区块观测的字段。prepared 说明称来源是攻击区块历史 getter / EIP-1967 slot 与 Sourcify exact-match；这个身份声明应由随附 RPC 响应和 source manifest 支撑，而不是 fixed commit 部署证明。

## 必须修正的索引路径

`prepared-assets/astrid/source-context.json` 中的 `bindings` 当前只写了 RPC 文件 basename（例如 `rpc-attack-block-core-response.json`），而 additional-files-plan 把这些文件复制到同目录下的 `evidence/`。因此将索引中的 `request_record`、`raw_response` 和所有 `raw_responses` 改为 `evidence/<basename>`，避免读者按 index 相对路径查找时落空。

同一索引的 `source_bundle_manifest` 当前为 `sources/source-manifest.json`。该路径既未作为 plan 文件登记，也不是部署后 index 的同级相对路径；实际源清单在本 run 的 `astrid/sources/source-manifest.json`。应将源清单纳入 plan，复制为同一 evidence 目录下的 `source-manifest.json`，并把索引指向 `evidence/source-manifest.json`。若该 manifest 保留 `raw_response` basename 引用，还需同时复制它所引用的 Sourcify JSON 响应，或生成明确说明范围的自包含筛选清单；不能让随附 manifest 的响应链接继续指向未随案的 run archive。

在上述路径修正前，源码内容和版本锚点可核，但 neutral index 的证据链接不自足。其他核验项未发现必须阻断此次准备的错误。
