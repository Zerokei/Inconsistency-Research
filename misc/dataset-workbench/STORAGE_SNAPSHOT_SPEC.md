# 案例的链上 storage 快照

案例的 `storage-snapshots/` 收录两种证据。读到历史存储槽时，一份文件记录一个时点的实际槽值。研究者的归档执行能确认某个主体的操作获准时，一份执行观察记录这次调用及支持材料。两种文件分别登记和选用。

## 先确定手里的材料能说明什么

| 已经确认的事实 | 登记位置 |
|---|---|
| 案例中一个地址字段指向哪个合约实例或部署账户，缺少精确区块时点也能确认这项实例绑定 | 案例的 `description/assets/instance-bindings.json`，使用 [v1 实例绑定](../../datasets/README.md#案例快照中的实例绑定) |
| 某条链在指定时点、指定地址和槽的实际 32 字节值 | 案例的 `description/assets/storage-snapshots/<名称>.json`，使用本页的 v2 |
| 研究者的归档执行表明某个调用者发起的具体操作被目标合约接受 | 同目录的 `kind: "execution_observation"` 文件。保存本次执行的授权关系、相关原文摘录及原始附件引用 |
| 只有外层交易成功、只有一般性角色说明或缺少时点的 getter 返回 | 保留原始材料，待能对应到具体操作或槽值后再登记相应事实 |

已归档的 #36 Carrot 是区分这三种事实的历史例子。已有 v1 确认 `Carrot.pool` 指向 Pool，研究者轨迹支持在记录的执行中 Pool 接受了 Carrot 的调用。历史字节码显示，owner 和特定模式下获授权的地址能够通过检查。仅凭调用成功，无法唯一确定此前的 `Pool.currentOwner` 或某个名单项的值。归档记录保留了相应槽值未知的状态。[036 实例绑定](../../datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/instance-bindings.json) · [该项 GT 的证据边界](../../datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/evaluation-reference.json)

## 执行观察

[036 的登记实例](../../datasets/excluded_cases/dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/description/assets/storage-snapshots/owner-change-observation-r1.json)记录了研究者复现中 Pool 接受 Carrot 发起的 owner 变更。`at.scope = archived_reproduction` 将事实限定在所引执行。`instances` 定位双方，`observation` 的 `caller`、`callee`、`operation`、`outcome` 明确谁发起什么操作、由谁接受。`evidence[]` 以案例相对路径和 SHA-256 引用同案已登记的原始材料，可用 `excerpt` 内嵌逐行核对的相关原文。工作台校验文件和引文。维护者确认材料确实覆盖所述的内层操作及结果。

执行观察使用 `schema_version: 2` 和 `kind: "execution_observation"`，不含 `storage`、假定的区块或交易哈希。日后取得同案物理读数时，再登记相应时点的槽值文件。需要给模型提供历史执行上下文的实验可显式选取这条有范围的观察，标记输入包含执行证据；原始复盘、评估材料和摘录留在评估侧。

## 物理槽值文件格式

| 字段 | 维护约定 |
|---|---|
| `schema_version` | 整数 `2`。v2 使用单独的快照文件，可与同一案例已登记的 v1 并存。 |
| `at` | `chain_id`、`block_number`、`block_hash` 和 `position`。区块末使用 `block_end`。目标交易执行前、执行后分别使用 `before_tx`、`after_tx`，两者都要填写 `transaction_hash`。 |
| `instances` | 案例内的实例 ID 对应链上地址，已知源码时成对填写 `source_unit` 和 `contract`。路径从案例目录起算，指向已登记的 `buggy/` 源文件。已有 v1 时复用指代同一实例的 ID。 |
| `storage[]` | 每条写 `instance`、最终物理槽号 `slot` 和完整读数 `word`。同一快照的一个实例和槽只登记一次。地址用 20 字节，槽号、槽值和哈希用 32 字节，均为小写、带 `0x` 前缀的十六进制。 |
| `storage[].fields[]` | 可选的源码解释。每个字段给出 `source_unit`、`declaring_contract`、`name`、`offset_bytes` 和 `type`。偏移从槽的最低有效字节算起，类型决定宽度。支持 `address`、`bool` 和 `uint8` 至 `uint256` 的整字节类型。静态键 mapping 可用 `key_words` 按从外到内的索引顺序记录编码后的 32 字节键。 |

字段值由 `word` 解码，只写一次。多个字段共享一个槽时，共用同一条 `word`。有实际读数但字段名、解码类型或布局未核实时，只登记原始槽。没有读取的槽可以省略；实际观察到零值则保存完整的零字。一个零值名单项仅说明该键。使用代理时，`instance` 定位实际持有 storage 的地址，`fields` 可引用该时点实现或基类的字段声明。映射条目的 `slot` 填具体键对应的最终槽。动态键、复杂结构等暂可按原始槽记录。[Solidity 官方 storage 布局](https://docs.soliditylang.org/en/latest/internals/layout_in_storage.html)

读数和问题的时点必须一致。按区块哈希读取通常得到区块末状态。同区块的其他交易可能改变字段，上一块末也不能自动代表目标交易前。登记交易前后值时，使用能够定位到该交易边界的状态资料，并核对交易所在区块。如果问题涉及交易内部的某个调用，还需检查同一交易在它之前是否写过该槽。区块哈希、交易哈希和链 ID 由维护者对照来源核实。原始状态资料可保存在案例证据附件，快照本身无需置信度、风险或 finding 字段。[EIP-1898 区块哈希定位](https://eips.ethereum.org/EIPS/eip-1898)

## 可复制的例子

[完整 JSON 模板](examples/storage-snapshot-v2.json) 使用虚构的本地链与地址。假设 `Vault` 依次声明 `address peer`、`uint8 mode`、`mapping(address => bool) enrolled`。第一个槽的低 20 字节解码为 `adapter` 的地址，第 20 字节偏移处取值为 `1`。第二条记录是 `enrolled[adapter]` 的实际槽，值为 `false`。模板中的区块、地址、读数和源码路径均需替换为对应案例的实际数据。

## 在数据集中登记

1. 选择需要回答的问题。记录槽值时核对时点、地址、布局和读数。记录执行观察时核对具体调用、效果和已登记的原始材料。挑选中性名称，如 `pre-tx-01-r1.json` 或 `owner-change-observation-r1.json`。
2. 在该案例的 `description/assets/storage-snapshots/` 创建快照，从仓库根目录执行以下命令。先只读检查，再登记并核验清单。

```sh
case_id='替换为案例的稳定ID'
name='pre-tx-01-r1.json'
uv run --offline python misc/dataset-workbench/workbench.py register-storage-snapshot --case "$case_id" --file "$name" --check
uv run --offline python misc/dataset-workbench/workbench.py register-storage-snapshot --case "$case_id" --file "$name"
uv run --offline python misc/dataset-workbench/workbench.py validate
```

3. 首次登记会在新 registry 中保存附件路径、字节数和 SHA-256，并封存父清单。相同文件重复登记为零变更。补充或更正同一时点时，另存完整修订（如 `pre-tx-01-r2.json`）。实验选用明确的 registry、一个快照文件及其哈希，避免将多个修订混合。要比较前后状态，分别选择两个明确的时点。

离线工具会校验字段格式、地址与槽唯一性、登记源码路径、字节边界和重叠。它无法认证历史读数的真实性、重算 mapping 槽，或证明源码布局对应当时的部署。使用快照的实验应显式选择文件及所需字段。漏洞判断、研究者结论和 GT 留在评估侧。
