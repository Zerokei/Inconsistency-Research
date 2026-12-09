# Scanner 源码准备情况逐项目索引

统计单位是登记案例目录。文件列保留文件在每个案例中的引用次数。所有单项的编译器、失败诊断和未找到的具名导入见 [cases.json](cases.json)。

## 正式库中主前端无法完全类型化的项目

只列本项目受影响的案例；最后一列按目录关联论文根因，不能据此断定某项 GT 漏报。

| 项目（审计或事件） | 案例 | 默认 solc 的主前端 typed 文件 | 按版本选择的主前端 typed 文件 | 关系前端 typed 文件 | 缺具名导入的案例数 | 涉及的论文根因 |
|---|---|---:|---:|---:|---:|---|
| ALP / StableCoinVault | [dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy) | 0/3 | 2/3 | 2/3 | 1 | 18、19、dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/AC-INIT-APOLLO-VAULT-01 |
| BendDAO | [benddao-h7](../../datasets/test_cases/benddao-h7/buggy) | 1/6 | 1/6 | 2/6 | 1 | 6 |
| Centrifuge | [centrifuge-m4](../../datasets/test_cases/centrifuge-m4/buggy) | 0/3 | 1/3 | 3/3 | 0 | 7 |
| Decent Bridge / Decent · UTB | [decent-bridge-m2](../../datasets/test_cases/decent-bridge-m2/buggy)、[decent-utb-m3](../../datasets/test_cases/decent-utb-m3/buggy) | 2/8 | 2/8 | 5/8 | 1 | 80、81 |
| Gondi | [gondi-m10](../../datasets/test_cases/gondi-m10/buggy) | 1/3 | 1/3 | 1/3 | 1 | 84、85 |
| GYM Network | [dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy) | 0/2 | 1/2 | 1/2 | 1 | 13、14、15 |
| Lens | [lens-m3](../../datasets/test_cases/lens-m3/buggy)、[lens-m4](../../datasets/test_cases/lens-m4/buggy) | 2/4 | 2/4 | 2/4 | 2 | 93 |
| Lybra | [lybra-h3](../../datasets/test_cases/lybra-h3/buggy) | 1/2 | 1/2 | 1/2 | 1 | 96 |
| Maia DAO · 2023-05 | [maia-2023-05-h24](../../datasets/test_cases/maia-2023-05-h24/buggy) | 1/6 | 1/6 | 2/6 | 1 | 98 |
| Maia DAO · 2023-09 | [maia-2023-09-h2](../../datasets/test_cases/maia-2023-09-h2/buggy) | 1/6 | 1/6 | 2/6 | 1 | 102 |
| Malt | [malt-m5](../../datasets/test_cases/malt-m5/buggy) | 0/2 | 1/2 | 1/2 | 1 | 104 |
| MIMO | [mimo-h2](../../datasets/test_cases/mimo-h2/buggy)、[mimo-m6](../../datasets/test_cases/mimo-m6/buggy) | 1/5 | 2/5 | 2/5 | 2 | 106 |
| OpenLeverage · RewardVaultDelegator / RewardVault | [dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report](../../datasets/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/buggy) | 0/2 | 1/2 | 1/2 | 1 | 22 |
| Pickle Finance / ControllerV4 | [dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report](../../datasets/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/buggy) | 0/3 | 1/3 | 1/3 | 1 | 56 |
| PoolTogether Draw Auction | [pooltogether-draw-h2](../../datasets/test_cases/pooltogether-draw-h2/buggy) | 1/3 | 1/3 | 1/3 | 1 | 115、116 |
| PoolTogether Prize Pool | [pooltogether-prize-m6](../../datasets/test_cases/pooltogether-prize-m6/buggy) | 1/2 | 1/2 | 1/2 | 1 | 117 |
| TIME / TokenERC20 | [dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy) | 0/6 | 1/6 | 1/6 | 1 | 68、dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/AC-FORWARD-VALUE-01、dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/AC-INIT-TOKEN-ADMIN-01 |
| Unlock | [unlock-m8](../../datasets/test_cases/unlock-m8/buggy) | 1/2 | 1/2 | 1/2 | 1 | 131、132 |
| Wildcat | [wildcat-h3](../../datasets/test_cases/wildcat-h3/buggy) | 0/3 | 1/3 | 2/3 | 1 | — |
| yAxis | [yaxis-m13](../../datasets/test_cases/yaxis-m13/buggy) | 0/1 | 0/1 | 0/1 | 1 | 171 |

## 全部待复核项目

源码映射指本机可对照历史编译元数据并闭合导入的完整合约编译输入，部分证据只存在于缓存。此列按案例去重，保留同案某个合约已有映射、其余合约尚待核查的情形。

| 项目（审计或事件） | 案例 | 默认 solc 的主前端 typed 文件 | 按版本选择的主前端 typed 文件 | 关系前端 typed 文件 | 缺具名导入的案例数 | 有完整编译源码映射的案例数 |
|---|---|---:|---:|---:|---:|---|
| 1inch Fusion V1 Settlement | [1inch-fusion-v1-2025-03](../../datasets/pending_review/1inch-fusion-v1-2025-03/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Abracadabra | [abracadabra-cauldron-2025-10](../../datasets/pending_review/abracadabra-cauldron-2025-10/buggy) | 0/3 | 0/3 | 0/3 | 1 | 1 |
| AlkemiEarn | [alkemi-earn-public-2026-03](../../datasets/pending_review/alkemi-earn-public-2026-03/buggy) | 0/1 | 1/1 | 1/1 | 0 | 1 |
| Alkimiya_IO | [alkimiya-silica-2025-03](../../datasets/pending_review/alkimiya-silica-2025-03/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| BakerFi | [bakerfi-2024-12-h02](../../datasets/pending_review/bakerfi-2024-12-h02/buggy)、[bakerfi-2024-12-h05](../../datasets/pending_review/bakerfi-2024-12-h05/buggy)、[bakerfi-2024-12-h06](../../datasets/pending_review/bakerfi-2024-12-h06/buggy)、[bakerfi-2024-12-h07](../../datasets/pending_review/bakerfi-2024-12-h07/buggy)、[bakerfi-2024-12-m06](../../datasets/pending_review/bakerfi-2024-12-m06/buggy)、[bakerfi-2024-12-m07](../../datasets/pending_review/bakerfi-2024-12-m07/buggy)、[bakerfi-2024-12-m09](../../datasets/pending_review/bakerfi-2024-12-m09/buggy) | 0/23 | 0/23 | 6/23 | 7 | 0 |
| BitVault | [bitvault-2025-04-m02](../../datasets/pending_review/bitvault-2025-04-m02/buggy) | 0/2 | 0/2 | 0/2 | 1 | 0 |
| Blackhole | [blackhole-2025-05-h02](../../datasets/pending_review/blackhole-2025-05-h02/buggy)、[blackhole-2025-05-m07](../../datasets/pending_review/blackhole-2025-05-m07/buggy)、[blackhole-2025-05-m11](../../datasets/pending_review/blackhole-2025-05-m11/buggy)、[blackhole-2025-05-m15](../../datasets/pending_review/blackhole-2025-05-m15/buggy)、[blackhole-2025-05-m17](../../datasets/pending_review/blackhole-2025-05-m17/buggy)、[blackhole-2025-05-m20](../../datasets/pending_review/blackhole-2025-05-m20/buggy) | 0/18 | 0/18 | 1/18 | 6 | 0 |
| Brix Money | [brix-money-2025-11-m01](../../datasets/pending_review/brix-money-2025-11-m01/buggy) | 0/3 | 0/3 | 0/3 | 1 | 0 |
| Chakra | [chakra-2024-08-h03](../../datasets/pending_review/chakra-2024-08-h03/buggy)、[chakra-2024-08-h07](../../datasets/pending_review/chakra-2024-08-h07/buggy)、[chakra-2024-08-h10](../../datasets/pending_review/chakra-2024-08-h10/buggy)、[chakra-2024-08-h14](../../datasets/pending_review/chakra-2024-08-h14/buggy)、[chakra-2024-08-m10](../../datasets/pending_review/chakra-2024-08-m10/buggy)、[chakra-2024-08-m12](../../datasets/pending_review/chakra-2024-08-m12/buggy) | 0/16 | 0/16 | 0/16 | 6 | 0 |
| DeltaPrime | [deltaprime-2024-11-reward](../../datasets/pending_review/deltaprime-2024-11-reward/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Ekubo | [ekubo-2025-11-m01](../../datasets/pending_review/ekubo-2025-11-m01/buggy)、[ekubo-2025-11-m02](../../datasets/pending_review/ekubo-2025-11-m02/buggy) | 0/5 | 0/5 | 0/5 | 2 | 0 |
| Ethena Labs | [ethena-labs-2024-11-m01](../../datasets/pending_review/ethena-labs-2024-11-m01/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| EtherFiAtomicQueue | [etherfi-atomicqueue-2026-09](../../datasets/pending_review/etherfi-atomicqueue-2026-09/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
| Fenix Finance | [fenix-2024-09-m06](../../datasets/pending_review/fenix-2024-09-m06/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| Flare FAsset | [flare-fasset-2025-08-m02](../../datasets/pending_review/flare-fasset-2025-08-m02/buggy)、[flare-fasset-2025-08-m03](../../datasets/pending_review/flare-fasset-2025-08-m03/buggy) | 0/9 | 0/9 | 0/9 | 2 | 0 |
| GiddyVaultV3 | [giddy-vault-v3-2026-04](../../datasets/pending_review/giddy-vault-v3-2026-04/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| GTE Perps and Launchpad | [gte-perps-2025-08-h03](../../datasets/pending_review/gte-perps-2025-08-h03/buggy)、[gte-perps-2025-08-h04](../../datasets/pending_review/gte-perps-2025-08-h04/buggy)、[gte-perps-2025-08-h05](../../datasets/pending_review/gte-perps-2025-08-h05/buggy)、[gte-perps-2025-08-h06](../../datasets/pending_review/gte-perps-2025-08-h06/buggy)、[gte-perps-2025-08-m01](../../datasets/pending_review/gte-perps-2025-08-m01/buggy)、[gte-perps-2025-08-m04](../../datasets/pending_review/gte-perps-2025-08-m04/buggy)、[gte-perps-2025-08-m13](../../datasets/pending_review/gte-perps-2025-08-m13/buggy)、[gte-perps-2025-08-m14](../../datasets/pending_review/gte-perps-2025-08-m14/buggy)、[gte-perps-2025-08-m17](../../datasets/pending_review/gte-perps-2025-08-m17/buggy)、[gte-perps-2025-08-m21](../../datasets/pending_review/gte-perps-2025-08-m21/buggy) | 0/25 | 0/25 | 0/25 | 10 | 0 |
| GTE Spot CLOB and Router | [gte-spot-2025-07-h03](../../datasets/pending_review/gte-spot-2025-07-h03/buggy)、[gte-spot-2025-07-m03](../../datasets/pending_review/gte-spot-2025-07-m03/buggy) | 0/4 | 0/4 | 0/4 | 2 | 0 |
| HumaFinance | [huma-v1-polygon-2026-05](../../datasets/pending_review/huma-v1-polygon-2026-05/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Hybra Finance | [hybra-finance-2025-10-m04](../../datasets/pending_review/hybra-finance-2025-10-m04/buggy)、[hybra-finance-2025-10-m06](../../datasets/pending_review/hybra-finance-2025-10-m06/buggy)、[hybra-finance-2025-10-m09](../../datasets/pending_review/hybra-finance-2025-10-m09/buggy) | 0/6 | 0/6 | 0/6 | 3 | 0 |
| IdolsNFT | [idols-nft-2025-01](../../datasets/pending_review/idols-nft-2025-01/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
| Intuition | [intuition-2026-03-m01](../../datasets/pending_review/intuition-2026-03-m01/buggy)、[intuition-2026-03-m02](../../datasets/pending_review/intuition-2026-03-m02/buggy) | 0/5 | 0/5 | 0/5 | 2 | 0 |
| IQ AI | [iq-ai-2025-01-m03](../../datasets/pending_review/iq-ai-2025-01-m03/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| Kame | [kame-sei-2025-09](../../datasets/pending_review/kame-sei-2025-09/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Karak | [karak-2024-07-h04](../../datasets/pending_review/karak-2024-07-h04/buggy)、[karak-2024-07-m03](../../datasets/pending_review/karak-2024-07-m03/buggy) | 0/8 | 0/8 | 1/8 | 2 | 0 |
| Kinetiq | [kinetiq-2025-04-m02](../../datasets/pending_review/kinetiq-2025-04-m02/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| Lambo.win | [lambowin-2024-12-m06](../../datasets/pending_review/lambowin-2024-12-m06/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| LeverageSIR | [sir-vault-2025-03](../../datasets/pending_review/sir-vault-2025-03/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| Liquid Ron | [liquid-ron-2025-01-h01](../../datasets/pending_review/liquid-ron-2025-01-h01/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| LoopFi | [loopfi-2024-07-h01](../../datasets/pending_review/loopfi-2024-07-h01/buggy)、[loopfi-2024-07-h02](../../datasets/pending_review/loopfi-2024-07-h02/buggy)、[loopfi-2024-07-h08](../../datasets/pending_review/loopfi-2024-07-h08/buggy)、[loopfi-2024-07-m11](../../datasets/pending_review/loopfi-2024-07-m11/buggy)、[loopfi-2024-07-m15](../../datasets/pending_review/loopfi-2024-07-m15/buggy)、[loopfi-2024-07-m22](../../datasets/pending_review/loopfi-2024-07-m22/buggy)、[loopfi-2024-07-m23](../../datasets/pending_review/loopfi-2024-07-m23/buggy)、[loopfi-2024-07-m29](../../datasets/pending_review/loopfi-2024-07-m29/buggy)、[loopfi-2024-07-m36](../../datasets/pending_review/loopfi-2024-07-m36/buggy) | 0/14 | 0/14 | 0/14 | 9 | 0 |
| Megapot | [megapot-2025-11-h01](../../datasets/pending_review/megapot-2025-11-h01/buggy)、[megapot-2025-11-m01](../../datasets/pending_review/megapot-2025-11-m01/buggy)、[megapot-2025-11-m06](../../datasets/pending_review/megapot-2025-11-m06/buggy) | 0/4 | 0/4 | 0/4 | 3 | 0 |
| MetaPool | [metapool-2025-06-mpeth](../../datasets/pending_review/metapool-2025-06-mpeth/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Monetrix | [monetrix-2026-04-m01](../../datasets/pending_review/monetrix-2026-04-m01/buggy) | 0/4 | 0/4 | 0/4 | 1 | 0 |
| Moonhacker | [moonhacker-2024-12-vault](../../datasets/pending_review/moonhacker-2024-12-vault/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
| Next Generation | [next-generation-2025-01-h01](../../datasets/pending_review/next-generation-2025-01-h01/buggy)、[next-generation-2025-01-m01](../../datasets/pending_review/next-generation-2025-01-m01/buggy)、[next-generation-2025-01-m02](../../datasets/pending_review/next-generation-2025-01-m02/buggy) | 0/5 | 0/5 | 0/5 | 3 | 0 |
| NOYA | [noya-2024-04-h08](../../datasets/pending_review/noya-2024-04-h08/buggy)、[noya-2024-04-h16](../../datasets/pending_review/noya-2024-04-h16/buggy)、[noya-2024-04-m23](../../datasets/pending_review/noya-2024-04-m23/buggy)、[noya-2024-04-m32](../../datasets/pending_review/noya-2024-04-m32/buggy)、[noya-2024-04-m47](../../datasets/pending_review/noya-2024-04-m47/buggy)、[noya-2024-04-m56](../../datasets/pending_review/noya-2024-04-m56/buggy) | 0/12 | 0/12 | 0/12 | 6 | 0 |
| Nudge.xyz | [nudge-2025-03-m02](../../datasets/pending_review/nudge-2025-03-m02/buggy) | 0/3 | 0/3 | 0/3 | 1 | 0 |
| Olas | [olas-2026-01-h06](../../datasets/pending_review/olas-2026-01-h06/buggy)、[olas-2026-01-h09](../../datasets/pending_review/olas-2026-01-h09/buggy)、[olas-2026-01-m01](../../datasets/pending_review/olas-2026-01-m01/buggy)、[olas-2026-01-m09](../../datasets/pending_review/olas-2026-01-m09/buggy) | 0/7 | 0/7 | 0/7 | 4 | 0 |
| Panoptic: Next Core | [panoptic-2025-12-h01](../../datasets/pending_review/panoptic-2025-12-h01/buggy)、[panoptic-2025-12-h02](../../datasets/pending_review/panoptic-2025-12-h02/buggy)、[panoptic-2025-12-m02](../../datasets/pending_review/panoptic-2025-12-m02/buggy)、[panoptic-2025-12-m09](../../datasets/pending_review/panoptic-2025-12-m09/buggy)、[panoptic-2025-12-m12](../../datasets/pending_review/panoptic-2025-12-m12/buggy) | 0/11 | 0/11 | 0/11 | 5 | 0 |
| Phi | [phi-2024-08-h01](../../datasets/pending_review/phi-2024-08-h01/buggy)、[phi-2024-08-h02](../../datasets/pending_review/phi-2024-08-h02/buggy)、[phi-2024-08-h05](../../datasets/pending_review/phi-2024-08-h05/buggy)、[phi-2024-08-h07](../../datasets/pending_review/phi-2024-08-h07/buggy)、[phi-2024-08-m01](../../datasets/pending_review/phi-2024-08-m01/buggy)、[phi-2024-08-m03](../../datasets/pending_review/phi-2024-08-m03/buggy)、[phi-2024-08-m04](../../datasets/pending_review/phi-2024-08-m04/buggy)、[phi-2024-08-m05](../../datasets/pending_review/phi-2024-08-m05/buggy) | 0/18 | 0/18 | 0/18 | 8 | 0 |
| Ramses Exchange | [ramses-2024-10-m01](../../datasets/pending_review/ramses-2024-10-m01/buggy) | 0/4 | 0/4 | 0/4 | 1 | 0 |
| Recall | [recall-2025-02-h01](../../datasets/pending_review/recall-2025-02-h01/buggy)、[recall-2025-02-h05](../../datasets/pending_review/recall-2025-02-h05/buggy)、[recall-2025-02-h08](../../datasets/pending_review/recall-2025-02-h08/buggy)、[recall-2025-02-m03](../../datasets/pending_review/recall-2025-02-m03/buggy) | 0/12 | 0/12 | 0/12 | 4 | 0 |
| Reserve | [reserve-2024-07-m01](../../datasets/pending_review/reserve-2024-07-m01/buggy) | 0/2 | 0/2 | 0/2 | 1 | 0 |
| ResupplyFi | [resupply-2025-06-wstusr](../../datasets/pending_review/resupply-2025-06-wstusr/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Rubicon | [rubicon-2023-04-h03](../../datasets/pending_review/rubicon-2023-04-h03/buggy)、[rubicon-2023-04-h05](../../datasets/pending_review/rubicon-2023-04-h05/buggy)、[rubicon-2023-04-h09](../../datasets/pending_review/rubicon-2023-04-h09/buggy)、[rubicon-2023-04-m07](../../datasets/pending_review/rubicon-2023-04-m07/buggy)、[rubicon-2023-04-m11](../../datasets/pending_review/rubicon-2023-04-m11/buggy) | 0/6 | 0/6 | 0/6 | 5 | 0 |
| RWAVault | [yieldcore-rwavault-2026-04](../../datasets/pending_review/yieldcore-rwavault-2026-04/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| SecondSwap | [secondswap-2024-12-h02](../../datasets/pending_review/secondswap-2024-12-h02/buggy)、[secondswap-2024-12-h03](../../datasets/pending_review/secondswap-2024-12-h03/buggy)、[secondswap-2024-12-m04](../../datasets/pending_review/secondswap-2024-12-m04/buggy)、[secondswap-2024-12-m10](../../datasets/pending_review/secondswap-2024-12-m10/buggy)、[secondswap-2024-12-m11](../../datasets/pending_review/secondswap-2024-12-m11/buggy)、[secondswap-2024-12-m12](../../datasets/pending_review/secondswap-2024-12-m12/buggy)、[secondswap-2024-12-m15](../../datasets/pending_review/secondswap-2024-12-m15/buggy)、[secondswap-2024-12-m17](../../datasets/pending_review/secondswap-2024-12-m17/buggy)、[secondswap-2024-12-m20](../../datasets/pending_review/secondswap-2024-12-m20/buggy) | 0/16 | 0/16 | 0/16 | 9 | 0 |
| SecuredFi | [secured-finance-2026-09-orderbook](../../datasets/pending_review/secured-finance-2026-09-orderbook/buggy) | 0/5 | 0/5 | 0/5 | 1 | 1 |
| Sequence | [sequence-2025-10-h01](../../datasets/pending_review/sequence-2025-10-h01/buggy)、[sequence-2025-10-h02](../../datasets/pending_review/sequence-2025-10-h02/buggy)、[sequence-2025-10-m01](../../datasets/pending_review/sequence-2025-10-m01/buggy) | 0/12 | 0/12 | 0/12 | 3 | 0 |
| Silo Finance | [silo-2025-03-m05](../../datasets/pending_review/silo-2025-03-m05/buggy) | 0/3 | 0/3 | 0/3 | 1 | 0 |
| SorStaking | [sorra-staking-2025-01](../../datasets/pending_review/sorra-staking-2025-01/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
| SukukFi | [sukukfi-2025-11-h01](../../datasets/pending_review/sukukfi-2025-11-h01/buggy) | 0/2 | 0/2 | 0/2 | 1 | 0 |
| SuperRare | [superrare-2025-07](../../datasets/pending_review/superrare-2025-07/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
| THORWallet | [thorwallet-2025-02-h2](../../datasets/pending_review/thorwallet-2025-02-h2/buggy) | 0/3 | 0/3 | 0/3 | 1 | 0 |
| TokenHolder | [tokenholder-bsc-2025-10](../../datasets/pending_review/tokenholder-bsc-2025-10/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| UNCXSmartTokenVesting | [uncx-vesting-v2-2026-10](../../datasets/pending_review/uncx-vesting-v2-2026-10/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
| Unilend | [unilend-v2-pool-2025-01](../../datasets/pending_review/unilend-v2-pool-2025-01/buggy) | 0/1 | 0/1 | 0/1 | 1 | 0 |
| Union Finance | [union-finance-2021-10-m03](../../datasets/pending_review/union-finance-2021-10-m03/buggy) | 0/2 | 0/2 | 0/2 | 1 | 0 |
| Virtuals Protocol | [virtuals-2025-04-h01](../../datasets/pending_review/virtuals-2025-04-h01/buggy)、[virtuals-2025-04-h02](../../datasets/pending_review/virtuals-2025-04-h02/buggy)、[virtuals-2025-04-h04](../../datasets/pending_review/virtuals-2025-04-h04/buggy)、[virtuals-2025-04-m11](../../datasets/pending_review/virtuals-2025-04-m11/buggy) | 0/7 | 0/7 | 0/7 | 4 | 0 |
| WETC | [wetc-2025-07](../../datasets/pending_review/wetc-2025-07/buggy) | 0/2 | 0/2 | 0/2 | 1 | 1 |
| Wildcat / The Wildcat Protocol | [wildcat-2024-08-h01](../../datasets/pending_review/wildcat-2024-08-h01/buggy)、[wildcat-2024-08-m02](../../datasets/pending_review/wildcat-2024-08-m02/buggy)、[wildcat-2024-08-m05](../../datasets/pending_review/wildcat-2024-08-m05/buggy) | 0/6 | 0/6 | 0/6 | 3 | 0 |
| XLootStaking | [lootbot-xloot-staking-2026-04](../../datasets/pending_review/lootbot-xloot-staking-2026-04/buggy) | 0/1 | 0/1 | 0/1 | 1 | 1 |
