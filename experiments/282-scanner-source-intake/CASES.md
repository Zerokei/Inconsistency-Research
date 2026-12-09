# 逐案补源与 Scanner 范围验收

表中的“已通过”指本次取得的编译上下文通过 Scanner 的类型和目标声明核验。单独的部署关系、外部业务操作及限制见[报告](REPORT.md)。点击包名可查看原始文件哈希、生产声明、依赖与来源。

## 正式库，本次涉及的案例

已通过 25，原始实现待补 2。

| 案例 | 结论 | 源码包 |
|---|---|---|
| benddao-h7 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/benddao-h7/project.json)（ready） |
| centrifuge-m4 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/centrifuge-m4/project.json)（ready） |
| dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/project.json)（ready） |
| dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/project.json)（ready）、[router-context](../../datasets/scanner_inputs/r405/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/router-context.json)（context_only） |
| dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/dc-bsc-0x7bacb1c805cbbf7c4f74556a4b34fde7793d0887-01-report/project.json)（ready） |
| dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report/project.json)（ready） |
| dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report | 原始实现待补 | Carrot Pool |
| dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/dc-bsc-0xef1f39d8391cddcaee62b8b383cb992f46a6ce4f-01-report/project.json)（ready） |
| dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report/project.json)（ready） |
| dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report | 已通过 | [forwarder](../../datasets/scanner_inputs/r405/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/forwarder.json)（ready）、[project](../../datasets/scanner_inputs/r405/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/project.json)（ready） |
| decent-bridge-m2 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/decent-bridge-m2/project.json)（ready） |
| decent-utb-m3 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/decent-utb-m3/project.json)（ready） |
| gondi-m10 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/gondi-m10/project.json)（ready） |
| landnft-v1 | 原始实现待补 | LAND NFT Minter |
| lens-m3 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/lens-m3/project.json)（ready） |
| lens-m4 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/lens-m4/project.json)（ready） |
| lybra-h3 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/lybra-h3/project.json)（ready） |
| maia-2023-05-h24 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/maia-2023-05-h24/project.json)（ready） |
| maia-2023-09-h2 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/maia-2023-09-h2/project.json)（ready） |
| malt-m5 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/malt-m5/project.json)（ready） |
| mimo-h2 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/mimo-h2/project.json)（ready） |
| mimo-m6 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/mimo-m6/project.json)（ready） |
| pooltogether-draw-h2 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/pooltogether-draw-h2/project.json)（ready） |
| pooltogether-prize-m6 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/pooltogether-prize-m6/project.json)（ready）、[registered-flat](../../datasets/scanner_inputs/r405/test_cases/pooltogether-prize-m6/registered-flat.json)（ready） |
| unlock-m8 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/unlock-m8/project.json)（ready） |
| wildcat-h3 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/wildcat-h3/project.json)（ready） |
| yaxis-m13 | 已通过 | [project](../../datasets/scanner_inputs/r405/test_cases/yaxis-m13/project.json)（ready） |

## 待复核区，Code4rena

已通过 113，依赖待补 6，仅局部可用 3，编译待补 2。

| 案例 | 结论 | 源码包 |
|---|---|---|
| bakerfi-2024-12-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-h02/c4-1.json)（ready） |
| bakerfi-2024-12-h05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-h05/c4-1.json)（ready） |
| bakerfi-2024-12-h06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-h06/c4-1.json)（ready） |
| bakerfi-2024-12-h07 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-h07/c4-1.json)（ready） |
| bakerfi-2024-12-m06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-m06/c4-1.json)（ready） |
| bakerfi-2024-12-m07 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-m07/c4-1.json)（ready） |
| bakerfi-2024-12-m09 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bakerfi-2024-12-m09/c4-1.json)（ready） |
| bitvault-2025-04-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/bitvault-2025-04-m02/c4-1.json)（ready） |
| blackhole-2025-05-h02 | 依赖待补 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-h02/c4-1-partial.json)（incomplete_imports） |
| blackhole-2025-05-m07 | 依赖待补 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m07/c4-1-partial.json)（incomplete_imports） |
| blackhole-2025-05-m11 | 依赖待补 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m11/c4-1-partial.json)（incomplete_imports） |
| blackhole-2025-05-m15 | 依赖待补 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m15/c4-1-partial.json)（incomplete_imports） |
| blackhole-2025-05-m17 | 仅局部可用 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m17/c4-1-partial.json)（incomplete_imports）、[c4-1-closed-subset](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m17/c4-1-closed-subset.json)（ready） |
| blackhole-2025-05-m20 | 仅局部可用 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m20/c4-1-partial.json)（incomplete_imports）、[c4-1-closed-subset](../../datasets/scanner_inputs/r405/pending_review/blackhole-2025-05-m20/c4-1-closed-subset.json)（ready） |
| brix-money-2025-11-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/brix-money-2025-11-m01/c4-1.json)（ready） |
| chakra-2024-08-h03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h03/c4-1.json)（ready） |
| chakra-2024-08-h07 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h07/c4-1.json)（ready）、[c4-2](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h07/c4-2.json)（ready） |
| chakra-2024-08-h10 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h10/c4-1.json)（ready）、[c4-2](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h10/c4-2.json)（ready） |
| chakra-2024-08-h14 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h14/c4-1.json)（ready）、[c4-2](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-h14/c4-2.json)（ready） |
| chakra-2024-08-m10 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-m10/c4-1.json)（ready）、[c4-2](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-m10/c4-2.json)（ready） |
| chakra-2024-08-m12 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/chakra-2024-08-m12/c4-1.json)（ready） |
| ekubo-2025-11-m01 | 编译待补 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/ekubo-2025-11-m01/c4-1.json)（blocked） |
| ekubo-2025-11-m02 | 编译待补 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/ekubo-2025-11-m02/c4-1.json)（blocked） |
| ethena-labs-2024-11-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/ethena-labs-2024-11-m01/c4-1.json)（ready） |
| fenix-2024-09-m06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/fenix-2024-09-m06/c4-1.json)（ready） |
| flare-fasset-2025-08-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/flare-fasset-2025-08-m02/c4-1.json)（ready） |
| flare-fasset-2025-08-m03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/flare-fasset-2025-08-m03/c4-1.json)（ready） |
| gte-perps-2025-08-h03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-h03/c4-1.json)（ready） |
| gte-perps-2025-08-h04 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-h04/c4-1.json)（ready） |
| gte-perps-2025-08-h05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-h05/c4-1.json)（ready） |
| gte-perps-2025-08-h06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-h06/c4-1.json)（ready） |
| gte-perps-2025-08-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-m01/c4-1.json)（ready） |
| gte-perps-2025-08-m04 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-m04/c4-1.json)（ready） |
| gte-perps-2025-08-m13 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-m13/c4-1.json)（ready） |
| gte-perps-2025-08-m14 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-m14/c4-1.json)（ready） |
| gte-perps-2025-08-m17 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-m17/c4-1.json)（ready） |
| gte-perps-2025-08-m21 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-perps-2025-08-m21/c4-1.json)（ready） |
| gte-spot-2025-07-h03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-spot-2025-07-h03/c4-1.json)（ready） |
| gte-spot-2025-07-m03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/gte-spot-2025-07-m03/c4-1.json)（ready） |
| hybra-finance-2025-10-m04 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/hybra-finance-2025-10-m04/c4-1.json)（ready） |
| hybra-finance-2025-10-m06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/hybra-finance-2025-10-m06/c4-1.json)（ready） |
| hybra-finance-2025-10-m09 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/hybra-finance-2025-10-m09/c4-1.json)（ready） |
| intuition-2026-03-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/intuition-2026-03-m01/c4-1.json)（ready） |
| intuition-2026-03-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/intuition-2026-03-m02/c4-1.json)（ready） |
| iq-ai-2025-01-m03 | 依赖待补 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/iq-ai-2025-01-m03/c4-1-partial.json)（incomplete_imports） |
| karak-2024-07-h04 | 依赖待补 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/karak-2024-07-h04/c4-1-partial.json)（incomplete_imports） |
| karak-2024-07-m03 | 仅局部可用 | [c4-1-partial](../../datasets/scanner_inputs/r405/pending_review/karak-2024-07-m03/c4-1-partial.json)（incomplete_imports）、[c4-1-closed-subset](../../datasets/scanner_inputs/r405/pending_review/karak-2024-07-m03/c4-1-closed-subset.json)（ready） |
| kinetiq-2025-04-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/kinetiq-2025-04-m02/c4-1.json)（ready） |
| lambowin-2024-12-m06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/lambowin-2024-12-m06/c4-1.json)（ready） |
| liquid-ron-2025-01-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/liquid-ron-2025-01-h01/c4-1.json)（ready） |
| loopfi-2024-07-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-h01/c4-1.json)（ready） |
| loopfi-2024-07-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-h02/c4-1.json)（ready） |
| loopfi-2024-07-h08 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-h08/c4-1.json)（ready） |
| loopfi-2024-07-m11 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-m11/c4-1.json)（ready） |
| loopfi-2024-07-m15 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-m15/c4-1.json)（ready） |
| loopfi-2024-07-m22 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-m22/c4-1.json)（ready） |
| loopfi-2024-07-m23 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-m23/c4-1.json)（ready） |
| loopfi-2024-07-m29 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-m29/c4-1.json)（ready） |
| loopfi-2024-07-m36 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/loopfi-2024-07-m36/c4-1.json)（ready） |
| megapot-2025-11-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/megapot-2025-11-h01/c4-1.json)（ready） |
| megapot-2025-11-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/megapot-2025-11-m01/c4-1.json)（ready） |
| megapot-2025-11-m06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/megapot-2025-11-m06/c4-1.json)（ready） |
| monetrix-2026-04-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/monetrix-2026-04-m01/c4-1.json)（ready） |
| next-generation-2025-01-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/next-generation-2025-01-h01/c4-1.json)（ready） |
| next-generation-2025-01-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/next-generation-2025-01-m01/c4-1.json)（ready） |
| next-generation-2025-01-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/next-generation-2025-01-m02/c4-1.json)（ready） |
| noya-2024-04-h08 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/noya-2024-04-h08/c4-1.json)（ready） |
| noya-2024-04-h16 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/noya-2024-04-h16/c4-1.json)（ready） |
| noya-2024-04-m23 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/noya-2024-04-m23/c4-1.json)（ready） |
| noya-2024-04-m32 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/noya-2024-04-m32/c4-1.json)（ready） |
| noya-2024-04-m47 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/noya-2024-04-m47/c4-1.json)（ready） |
| noya-2024-04-m56 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/noya-2024-04-m56/c4-1.json)（ready） |
| nudge-2025-03-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/nudge-2025-03-m02/c4-1.json)（ready） |
| olas-2026-01-h06 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/olas-2026-01-h06/c4-1.json)（ready） |
| olas-2026-01-h09 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/olas-2026-01-h09/c4-1.json)（ready） |
| olas-2026-01-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/olas-2026-01-m01/c4-1.json)（ready） |
| olas-2026-01-m09 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/olas-2026-01-m09/c4-1.json)（ready） |
| panoptic-2025-12-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/panoptic-2025-12-h01/c4-1.json)（ready） |
| panoptic-2025-12-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/panoptic-2025-12-h02/c4-1.json)（ready） |
| panoptic-2025-12-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/panoptic-2025-12-m02/c4-1.json)（ready） |
| panoptic-2025-12-m09 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/panoptic-2025-12-m09/c4-1.json)（ready） |
| panoptic-2025-12-m12 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/panoptic-2025-12-m12/c4-1.json)（ready） |
| phi-2024-08-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-h01/c4-1.json)（ready） |
| phi-2024-08-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-h02/c4-1.json)（ready） |
| phi-2024-08-h05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-h05/c4-1.json)（ready） |
| phi-2024-08-h07 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-h07/c4-1.json)（ready） |
| phi-2024-08-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-m01/c4-1.json)（ready） |
| phi-2024-08-m03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-m03/c4-1.json)（ready） |
| phi-2024-08-m04 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-m04/c4-1.json)（ready） |
| phi-2024-08-m05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/phi-2024-08-m05/c4-1.json)（ready） |
| ramses-2024-10-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/ramses-2024-10-m01/c4-1.json)（ready） |
| recall-2025-02-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/recall-2025-02-h01/c4-1.json)（ready） |
| recall-2025-02-h05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/recall-2025-02-h05/c4-1.json)（ready） |
| recall-2025-02-h08 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/recall-2025-02-h08/c4-1.json)（ready） |
| recall-2025-02-m03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/recall-2025-02-m03/c4-1.json)（ready） |
| reserve-2024-07-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/reserve-2024-07-m01/c4-1.json)（ready） |
| rubicon-2023-04-h03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/rubicon-2023-04-h03/c4-1.json)（ready） |
| rubicon-2023-04-h05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/rubicon-2023-04-h05/c4-1.json)（ready） |
| rubicon-2023-04-h09 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/rubicon-2023-04-h09/c4-1.json)（ready） |
| rubicon-2023-04-m07 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/rubicon-2023-04-m07/c4-1.json)（ready） |
| rubicon-2023-04-m11 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/rubicon-2023-04-m11/c4-1.json)（ready） |
| secondswap-2024-12-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-h02/c4-1.json)（ready） |
| secondswap-2024-12-h03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-h03/c4-1.json)（ready） |
| secondswap-2024-12-m04 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m04/c4-1.json)（ready） |
| secondswap-2024-12-m10 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m10/c4-1.json)（ready） |
| secondswap-2024-12-m11 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m11/c4-1.json)（ready） |
| secondswap-2024-12-m12 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m12/c4-1.json)（ready） |
| secondswap-2024-12-m15 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m15/c4-1.json)（ready） |
| secondswap-2024-12-m17 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m17/c4-1.json)（ready） |
| secondswap-2024-12-m20 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/secondswap-2024-12-m20/c4-1.json)（ready） |
| sequence-2025-10-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/sequence-2025-10-h01/c4-1.json)（ready） |
| sequence-2025-10-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/sequence-2025-10-h02/c4-1.json)（ready） |
| sequence-2025-10-m01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/sequence-2025-10-m01/c4-1.json)（ready） |
| silo-2025-03-m05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/silo-2025-03-m05/c4-1.json)（ready） |
| sukukfi-2025-11-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/sukukfi-2025-11-h01/c4-1.json)（ready） |
| thorwallet-2025-02-h2 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/thorwallet-2025-02-h2/c4-1.json)（ready） |
| union-finance-2021-10-m03 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/union-finance-2021-10-m03/c4-1.json)（ready） |
| virtuals-2025-04-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/virtuals-2025-04-h01/c4-1.json)（ready） |
| virtuals-2025-04-h02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/virtuals-2025-04-h02/c4-1.json)（ready） |
| virtuals-2025-04-h04 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/virtuals-2025-04-h04/c4-1.json)（ready） |
| virtuals-2025-04-m11 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/virtuals-2025-04-m11/c4-1.json)（ready） |
| wildcat-2024-08-h01 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/wildcat-2024-08-h01/c4-1.json)（ready） |
| wildcat-2024-08-m02 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/wildcat-2024-08-m02/c4-1.json)（ready） |
| wildcat-2024-08-m05 | 已通过 | [c4-1](../../datasets/scanner_inputs/r405/pending_review/wildcat-2024-08-m05/c4-1.json)（ready） |

## 待复核区，历史事件

已通过 23。

| 案例 | 结论 | 源码包 |
|---|---|---|
| 1inch-fusion-v1-2025-03 | 已通过 | [sourcify-1-a88800cd213da5ae406ce248380802bd53b47647](../../datasets/scanner_inputs/r405/pending_review/1inch-fusion-v1-2025-03/sourcify-1-a88800cd213da5ae406ce248380802bd53b47647.json)（ready） |
| abracadabra-cauldron-2025-10 | 已通过 | [sourcify-1-a9b386dcd598acf3ce53460631feefbba730cbf3](../../datasets/scanner_inputs/r405/pending_review/abracadabra-cauldron-2025-10/sourcify-1-a9b386dcd598acf3ce53460631feefbba730cbf3.json)（ready）、[sourcify-1-5e70f7acb8ec0231c00220d11c74dc2b23187103](../../datasets/scanner_inputs/r405/pending_review/abracadabra-cauldron-2025-10/sourcify-1-5e70f7acb8ec0231c00220d11c74dc2b23187103.json)（ready） |
| alkemi-earn-public-2026-03 | 已通过 | [sourcify-1-85a948fd70b2b415bda93324581fb5fff1293df7](../../datasets/scanner_inputs/r405/pending_review/alkemi-earn-public-2026-03/sourcify-1-85a948fd70b2b415bda93324581fb5fff1293df7.json)（ready） |
| alkimiya-silica-2025-03 | 已通过 | [sourcify-1-f3f84ce038442ae4c4dcb6a8ca8bacd7f28c9bde](../../datasets/scanner_inputs/r405/pending_review/alkimiya-silica-2025-03/sourcify-1-f3f84ce038442ae4c4dcb6a8ca8bacd7f28c9bde.json)（ready） |
| deltaprime-2024-11-reward | 已通过 | [sourcify-42161-d6002c3f5a53107cb11cc0b8de5f76f61f18cb5d](../../datasets/scanner_inputs/r405/pending_review/deltaprime-2024-11-reward/sourcify-42161-d6002c3f5a53107cb11cc0b8de5f76f61f18cb5d.json)（ready） |
| etherfi-atomicqueue-2026-09 | 已通过 | [sourcify-1-d45884b592e316eb816199615a95c182f75dea07](../../datasets/scanner_inputs/r405/pending_review/etherfi-atomicqueue-2026-09/sourcify-1-d45884b592e316eb816199615a95c182f75dea07.json)（ready） |
| giddy-vault-v3-2026-04 | 已通过 | [sourcify-1-5f0ad32c00641d1d2bb628ff341e0d4bb4494318](../../datasets/scanner_inputs/r405/pending_review/giddy-vault-v3-2026-04/sourcify-1-5f0ad32c00641d1d2bb628ff341e0d4bb4494318.json)（ready） |
| huma-v1-polygon-2026-05 | 已通过 | [sourcify-137-57107d02c2b70e09ad77240dbde7ad77fe91ea1c](../../datasets/scanner_inputs/r405/pending_review/huma-v1-polygon-2026-05/sourcify-137-57107d02c2b70e09ad77240dbde7ad77fe91ea1c.json)（ready）、[sourcify-137-2cffaaf7885530e1c5a9684ebbe397d6f1de48d8](../../datasets/scanner_inputs/r405/pending_review/huma-v1-polygon-2026-05/sourcify-137-2cffaaf7885530e1c5a9684ebbe397d6f1de48d8.json)（context_only） |
| idols-nft-2025-01 | 已通过 | [sourcify-1-439cac149b935ae1d726569800972e1669d17094](../../datasets/scanner_inputs/r405/pending_review/idols-nft-2025-01/sourcify-1-439cac149b935ae1d726569800972e1669d17094.json)（ready） |
| kame-sei-2025-09 | 已通过 | [sourcify-1329-14bb98581ac1f1a43fd148db7d7d793308dc4d80](../../datasets/scanner_inputs/r405/pending_review/kame-sei-2025-09/sourcify-1329-14bb98581ac1f1a43fd148db7d7d793308dc4d80.json)（ready） |
| lootbot-xloot-staking-2026-04 | 已通过 | [sourcify-1-f3a3648bb1da9d3aea107da77e6f5ba9cf313127](../../datasets/scanner_inputs/r405/pending_review/lootbot-xloot-staking-2026-04/sourcify-1-f3a3648bb1da9d3aea107da77e6f5ba9cf313127.json)（ready） |
| metapool-2025-06-mpeth | 已通过 | [sourcify-1-3747484567119592ff6841df399cf679955a111a](../../datasets/scanner_inputs/r405/pending_review/metapool-2025-06-mpeth/sourcify-1-3747484567119592ff6841df399cf679955a111a.json)（ready） |
| moonhacker-2024-12-vault | 已通过 | [sourcify-10-d9b45e2c389b6ad55dd3631abc1de6f2d2229847](../../datasets/scanner_inputs/r405/pending_review/moonhacker-2024-12-vault/sourcify-10-d9b45e2c389b6ad55dd3631abc1de6f2d2229847.json)（ready） |
| resupply-2025-06-wstusr | 已通过 | [sourcify-1-6e90c85a495d54c6d7e1f3400fef1f6e59f86bd6](../../datasets/scanner_inputs/r405/pending_review/resupply-2025-06-wstusr/sourcify-1-6e90c85a495d54c6d7e1f3400fef1f6e59f86bd6.json)（ready） |
| secured-finance-2026-09-orderbook | 已通过 | [release-1.5.0-eth-lendingmarket](../../datasets/scanner_inputs/r405/pending_review/secured-finance-2026-09-orderbook/release-1.5.0-eth-lendingmarket.json)（context_only）、[release-1.5.0-eth-lendingmarketcontroller](../../datasets/scanner_inputs/r405/pending_review/secured-finance-2026-09-orderbook/release-1.5.0-eth-lendingmarketcontroller.json)（context_only）、[release-1.5.0-eth-tokenvault](../../datasets/scanner_inputs/r405/pending_review/secured-finance-2026-09-orderbook/release-1.5.0-eth-tokenvault.json)（ready） |
| sir-vault-2025-03 | 已通过 | [sourcify-1-b91ae2c8365fd45030aba84a4666c4db074e53e7](../../datasets/scanner_inputs/r405/pending_review/sir-vault-2025-03/sourcify-1-b91ae2c8365fd45030aba84a4666c4db074e53e7.json)（ready） |
| sorra-staking-2025-01 | 已通过 | [sourcify-1-5d16b8ba2a9a4eca6126635a6ffbf05b52727d50](../../datasets/scanner_inputs/r405/pending_review/sorra-staking-2025-01/sourcify-1-5d16b8ba2a9a4eca6126635a6ffbf05b52727d50.json)（ready） |
| superrare-2025-07 | 已通过 | [sourcify-1-ffb512b9176d527c5d32189c3e310ed4ab2bb9ec](../../datasets/scanner_inputs/r405/pending_review/superrare-2025-07/sourcify-1-ffb512b9176d527c5d32189c3e310ed4ab2bb9ec.json)（ready） |
| tokenholder-bsc-2025-10 | 已通过 | [sourcify-56-8c7f34436c0037742aecf047e06fd4b27ad01117](../../datasets/scanner_inputs/r405/pending_review/tokenholder-bsc-2025-10/sourcify-56-8c7f34436c0037742aecf047e06fd4b27ad01117.json)（ready） |
| uncx-vesting-v2-2026-10 | 已通过 | [sourcify-8453-7ca3de7d58a0bcad115184597553485a919320c5](../../datasets/scanner_inputs/r405/pending_review/uncx-vesting-v2-2026-10/sourcify-8453-7ca3de7d58a0bcad115184597553485a919320c5.json)（ready）、[sourcify-1-a98f06312b7614523d0f5e725e15fd20fb1b99f5](../../datasets/scanner_inputs/r405/pending_review/uncx-vesting-v2-2026-10/sourcify-1-a98f06312b7614523d0f5e725e15fd20fb1b99f5.json)（ready） |
| unilend-v2-pool-2025-01 | 已通过 | [sourcify-1-c86d2555f8c360d3c5e8e4364f42c1f2d169330e](../../datasets/scanner_inputs/r405/pending_review/unilend-v2-pool-2025-01/sourcify-1-c86d2555f8c360d3c5e8e4364f42c1f2d169330e.json)（ready） |
| wetc-2025-07 | 已通过 | [sourcify-56-e7f12b72bfd6e83c237318b89512b418e7f6d7a7](../../datasets/scanner_inputs/r405/pending_review/wetc-2025-07/sourcify-56-e7f12b72bfd6e83c237318b89512b418e7f6d7a7.json)（ready） |
| yieldcore-rwavault-2026-04 | 已通过 | [sourcify-1-317aa10528ff675ef4c358ea6a5b7b5494325733](../../datasets/scanner_inputs/r405/pending_review/yieldcore-rwavault-2026-04/sourcify-1-317aa10528ff675ef4c358ea6a5b7b5494325733.json)（ready） |

