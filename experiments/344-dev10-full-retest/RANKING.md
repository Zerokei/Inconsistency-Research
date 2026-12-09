# dev10 全量报警排名

registry_version 412 修订 2。91 个场景，100 份配置，五族共 2742 条报警。每份配置仅计一次，源码位置按本配置内的文件及字节区间去重。列“变化”比较同配置在实验 340 的实际报告行。#7 在 dev10 使用普通部署配对。

| 排名 | 项目 | 编译配置 | 报警 | 占比 | 源码位置 | dev7 | 变化 | 最多的两类决定（条） |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | Maia DAO · 2023-05 | `formal-c4-maia-2023-05--1` | 208 | 7.6% | 38 | 208 | +0 | ledger credit（80）、destination（76） |
| 2 | Lybra | `formal-c4-lybra--1` | 178 | 6.5% | 65 | 180 | -2 | ledger credit（80）、destination（39） |
| 3 | Vader | `formal-c4-vader-2021-04-production-v2--1` | 140 | 5.1% | 66 | 141 | -1 | ledger credit（53）、debit（29） |
| 4 | BendDAO | `formal-c4-benddao--1` | 126 | 4.6% | 26 | 126 | +0 | ledger credit（64）、destination（41） |
| 5 | Revert Lend | `formal-c4-revert-lend--1` | 120 | 4.4% | 15 | 120 | +0 | destination（68）、instruction（28） |
| 6 | SafeMoon | `deployment-5edfef1e4e56b21b--1` | 119 | 4.3% | 16 | 119 | +0 | ledger credit（105）、debit（12） |
| 7 | NOVO | `deployment-18f6e499e53aea28--1` | 109 | 4.0% | 15 | 115 | -6 | ledger credit（99）、debit（10） |
| 8 | Spartan | `formal-c4-spartan--1` | 107 | 3.9% | 41 | 107 | +0 | destination（43）、ledger credit（43） |
| 9 | INIT Capital | `formal-c4-init-capital--1` | 72 | 2.6% | 25 | 84 | -12 | ledger credit（33）、destination（14） |
| 10 | Vader V2 | `formal-c4-vader-2021-11--1` | 67 | 2.4% | 19 | 94 | -27 | destination（26）、ledger credit（25） |
| 11 | Backd | `formal-c4-backd--1` | 63 | 2.3% | 22 | 63 | +0 | ledger credit（43）、destination（12） |
| 12 | ALP / StableCoinVault | `deployment-b64a4e91d5b71bf1--1` | 55 | 2.0% | 16 | 56 | -1 | ledger credit（28）、destination（15） |
| 12 | Curves | `formal-c4-curves--1` | 55 | 2.0% | 14 | 49 | +6 | ledger credit（17）、destination（12） |
| 14 | GYM Network | `deployment-773e4885d4024c5c--1` | 53 | 1.9% | 27 | 52 | +1 | ledger credit（30）、destination（22） |
| 14 | GYM Network | `deployment-773e4885d4024c5c--2` | 53 | 1.9% | 27 | 52 | +1 | ledger credit（30）、destination（22） |
| 16 | Gondi | `formal-c4-gondi--1` | 52 | 1.9% | 27 | 52 | +0 | destination（16）、debit（10） |
| 17 | ROIToken | `deployment-9e8ac3ea96f692b5--1` | 48 | 1.8% | 20 | 48 | +0 | ledger credit（32）、debit（14） |
| 18 | Rubicon | `formal-c4-rubicon--1` | 46 | 1.7% | 28 | 46 | +0 | destination（33）、instruction（6） |
| 19 | NFTX | `formal-c4-nftx--1` | 44 | 1.6% | 19 | 44 | +0 | destination（26）、ledger credit（6） |
| 19 | Yield | `formal-c4-yield--1` | 44 | 1.6% | 10 | 44 | +0 | destination（16）、issuance（8） |
| 21 | Behodler | `formal-c4-behodler--1` | 42 | 1.5% | 30 | 47 | -5 | ledger credit（21）、issuance（12） |
| 22 | TrustPad | `deployment-6a2833a86ad1d6e0--1` | 39 | 1.4% | 11 | 34 | +5 | ledger credit（25）、debit（6） |
| 22 | Ethena | `formal-c4-ethena--1` | 39 | 1.4% | 9 | 39 | +0 | ledger credit（13）、destination（12） |
| 24 | Centrifuge | `formal-c4-centrifuge--1` | 38 | 1.4% | 18 | 32 | +6 | ledger credit（13）、debit（10） |
| 25 | P404Token · MetaDragon | `deployment-83ebeba4ff383bc9--1` | 37 | 1.3% | 14 | 38 | -1 | ledger credit（19）、debit（7） |
| 25 | P404Token · MetaDragon | `deployment-83ebeba4ff383bc9--2` | 37 | 1.3% | 14 | 38 | -1 | ledger credit（19）、debit（7） |
| 27 | LeetSwapV2Pair | `deployment-800b5db271e518a2--1` | 34 | 1.2% | 11 | 34 | +0 | ledger credit（18）、destination（8） |
| 28 | HPAY · MintableAutoCompundRelockBonus | `deployment-3c305b2cdabb0a64--1` | 32 | 1.2% | 11 | 32 | +0 | ledger credit（20）、issuance（5） |
| 28 | Maia DAO · 2023-09 | `formal-c4-maia-2023-09--1` | 32 | 1.2% | 9 | 32 | +0 | destination（18）、ledger credit（8） |
| 30 | Axelar | `formal-c4-axelar--1` | 30 | 1.1% | 8 | 31 | -1 | destination（8）、instruction（8） |
| 31 | TempleDAO / StaxLPStaking | `deployment-d13bd8f265f0de00--1` | 29 | 1.1% | 7 | 29 | +0 | ledger credit（21）、destination（6） |
| 31 | yAxis | `formal-c4-yaxis--1` | 29 | 1.1% | 5 | 31 | -2 | destination（14）、spender（8） |
| 33 | MinterProxyV2 · Chainge Finance | `deployment-d272d460725f31cd--1` | 28 | 1.0% | 5 | 28 | +0 | destination（15）、instruction（7） |
| 33 | Decent Bridge / Decent · UTB | `formal-c4-decent--1` | 28 | 1.0% | 13 | 28 | +0 | ledger credit（8）、destination（7） |
| 35 | GFA / Reward | `deployment-cc67fa8645d21fcd--1` | 26 | 0.9% | 10 | 26 | +0 | debit（11）、ledger destination（9） |
| 35 | GFA / Reward | `deployment-cc67fa8645d21fcd--2` | 26 | 0.9% | 10 | 26 | +0 | debit（11）、ledger destination（9） |
| 37 | TIME / TokenERC20 | `deployment-87457ac024326bcf--3` | 24 | 0.9% | 9 | 24 | +0 | ledger credit（10）、destination（5） |
| 37 | ShadowFi | `deployment-ff6aff6949efa506--1` | 24 | 0.9% | 10 | 26 | -2 | ledger credit（18）、debit（4） |
| 39 | Quixotic / ExchangeV4 | `deployment-df5a4f4e082c0818--1` | 23 | 0.8% | 4 | 23 | +0 | destination（19）、instruction（4） |
| 40 | Phoenix Finance / leveragedPool | `deployment-18c26b9dd85c0d41--1` | 21 | 0.8% | 3 | 21 | +0 | instruction（13）、destination（4） |
| 41 | PoolTogether Prize Pool / PoolTogether Vault | `formal-c4-pooltogether-july--1` | 20 | 0.7% | 6 | 21 | -1 | issuance（15）、destination（3） |
| 42 | OpenLeverage · RewardVaultDelegator / RewardVault | `deployment-990d93c44f8369b1--1` | 19 | 0.7% | 3 | 19 | +0 | destination（12）、instruction（7） |
| 43 | RabbitHole | `formal-c4-rabbithole--1` | 18 | 0.7% | 13 | 24 | -6 | ledger credit（10）、debit（4） |
| 44 | The Sandbox / Land | `deployment-8916fc0604cb518c--1` | 17 | 0.6% | 10 | 17 | +0 | debit（9）、ledger destination（7） |
| 44 | Basin | `formal-c4-basin--1` | 17 | 0.6% | 4 | 17 | +0 | destination（8）、ledger credit（4） |
| 46 | Connext | `formal-c4-connext--1` | 16 | 0.6% | 5 | 16 | +0 | destination（7）、instruction（6） |
| 47 | NGFSToken | `deployment-3a454a74efac3992--1` | 15 | 0.5% | 4 | 26 | -11 | ledger credit（13）、debit（1） |
| 47 | Lens | `formal-c4-lens--1` | 15 | 0.5% | 5 | 33 | -18 | debit（8）、ledger credit（4） |
| 49 | AstridProtocol | `deployment-a4b492e55053dd22--1` | 14 | 0.5% | 11 | 14 | +0 | attesting instance（5）、destination（3） |
| 50 | LiquidXv2Zap | `deployment-41bcf654d646c940--1` | 13 | 0.5% | 7 | 13 | +0 | destination（7）、attesting instance（4） |
| 50 | V3Migrator · Biswap | `deployment-cd858ee73dbf6e44--1` | 13 | 0.5% | 4 | 13 | +0 | destination（8）、instruction（5） |
| 52 | BabySwap · BabySmartRouter | `deployment-20bc06646f3298d6--1` | 12 | 0.4% | 5 | 12 | +0 | destination（8）、instruction（4） |
| 52 | AnyswapV4Router | `deployment-b80a452a3fa7899e--1` | 12 | 0.4% | 4 | 12 | +0 | issuance（7）、destination（4） |
| 54 | Maple Fixed-Term Loan | `formal-c4-maple--1` | 11 | 0.4% | 4 | 11 | +0 | destination（8）、scalar claim transfer（2） |
| 54 | Olas | `formal-c4-olas--1` | 11 | 0.4% | 6 | 11 | +0 | spender（6）、destination（4） |
| 54 | Stader | `formal-c4-stader--1` | 11 | 0.4% | 10 | 11 | +0 | ledger credit（5）、debit（2） |
| 57 | MIMO | `formal-c4-mimo--1` | 10 | 0.4% | 4 | 10 | +0 | destination（5）、instruction（5） |
| 58 | Reaper Farm / ReaperVaultV2 | `deployment-9559d56c792cf145--1` | 9 | 0.3% | 4 | 9 | +0 | destination（5）、debit（2） |
| 58 | XBridge | `deployment-9d45ae0d6a2bbe73--1` | 9 | 0.3% | 8 | 9 | +0 | destination（5）、ledger credit（3） |
| 58 | Gro | `formal-c4-gro--1` | 9 | 0.3% | 4 | 12 | -3 | destination（4）、ledger credit（2） |
| 61 | Pickle Finance / ControllerV4 | `deployment-76df5b78a6d0dff9--1` | 8 | 0.3% | 2 | 8 | +0 | destination（4）、spender（4） |
| 61 | DODO VendingMachine | `deployment-7f265eb7a5bd0f8b--1` | 8 | 0.3% | 3 | 8 | +0 | destination（6）、allowance update（1） |
| 61 | DODO VendingMachine | `deployment-7f265eb7a5bd0f8b--2` | 8 | 0.3% | 3 | 8 | +0 | destination（6）、allowance update（1） |
| 61 | PoolTogether Draw Auction | `formal-c4-pooltogether-august--1` | 8 | 0.3% | 3 | 8 | +0 | ledger credit（5）、destination（3） |
| 65 | BancorNetwork | `deployment-2b23f261144abc57--1` | 7 | 0.3% | 2 | 7 | +0 | destination（7） |
| 65 | AISPACE | `deployment-fb0671eccdd13988--1` | 7 | 0.3% | 5 | 23 | -16 | ledger credit（5）、debit（2） |
| 67 | TSURUWrapper | `deployment-87239eb2f384c9a8--1` | 5 | 0.2% | 3 | 5 | +0 | ledger credit（4）、destination（1） |
| 67 | Munchables | `formal-c4-munchables--1` | 5 | 0.2% | 4 | 4 | +1 | ledger credit（2）、destination（1） |
| 69 | RobotBTC | `deployment-3917c57a5b73f42c--1` | 4 | 0.1% | 3 | 6 | -2 | debit（1）、destination（1） |
| 69 | Cryptbond | `deployment-c0922c8bd45ca009--1` | 4 | 0.1% | 4 | 4 | +0 | ledger credit（4） |
| 69 | LEVUSDC / LevErc20 | `deployment-d3f2675274e39e96--1` | 4 | 0.1% | 4 | 4 | +0 | debit（2）、ledger destination（1） |
| 72 | NewIntelTechMedia | `deployment-26fccd38b057746f--1` | 3 | 0.1% | 2 | 3 | +0 | ledger credit（3） |
| 72 | Visor / RewardsHypervisor | `deployment-66a2241e895593af--1` | 3 | 0.1% | 2 | 3 | +0 | destination（2）、issuance（1） |
| 72 | Loopring / ProtocolFeeVault | `deployment-f544d0a6eb18055f--1` | 3 | 0.1% | 2 | 3 | +0 | custody asset choice（2）、spender（1） |
| 72 | AIRDROPX BORN / XBORNID | `deployment-ffd0256ae489074c--1` | 3 | 0.1% | 2 | 3 | +0 | ledger credit（3） |
| 76 | TIME / TokenERC20 | `deployment-87457ac024326bcf--1` | 2 | 0.1% | 1 | 2 | +0 | destination（1）、instruction（1） |
| 76 | TIME / TokenERC20 | `deployment-87457ac024326bcf--2` | 2 | 0.1% | 1 | 2 | +0 | destination（1）、instruction（1） |
| 76 | AzukiDAO / Bean | `deployment-a6fd4e5b3ba85370--1` | 2 | 0.1% | 2 | 2 | +0 | debit（1）、ledger destination（1） |
| 76 | AurumNodePool | `deployment-f22c8923ef34c81a--1` | 2 | 0.1% | 2 | 2 | +0 | destination（2） |
| 80 | cERC20 · Melo | `deployment-047c2ee51394f0d9--1` | 1 | 0.0% | 1 | 1 | +0 | ledger credit（1） |
| 80 | BOMBBA | `deployment-11b96452fcfed789--1` | 1 | 0.0% | 1 | 1 | +0 | ledger credit（1） |
| 80 | BAFCToken | `deployment-12f70f55c67820f7--1` | 1 | 0.0% | 1 | 1 | +0 | ledger credit（1） |
| 80 | EAI_TokenERC | `deployment-17bd8c920c040773--1` | 1 | 0.0% | 1 | 2 | -1 | ledger credit（1） |
| 80 | NOVO | `deployment-18f6e499e53aea28--2` | 1 | 0.0% | 1 | 1 | +0 | instruction（1） |
| 80 | BGeoToken · BEGO | `deployment-3479e7fca30a72c8--1` | 1 | 0.0% | 1 | 1 | +0 | ledger credit（1） |
| 86 | NewIntelTechMedia | `deployment-2a7b0c55bd527d45--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | SimplePriceOracle · Rikkei | `deployment-336b9aab0f57792a--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | BTC2X / B2X | `deployment-55bb27a13928d916--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | Aurora IDXM | `deployment-6d828ad03511fe40--1` | 0 | 0.0% | 0 | 2 | -2 | — |
| 86 | Aurora DAO / AURA | `deployment-780c89f0b0d88d5e--1` | 0 | 0.0% | 0 | 2 | -2 | — |
| 86 | 88mph / NFT | `deployment-7912fa897840557a--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | WalletLibrary | `deployment-b58927eebeefc872--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | ALP / StableCoinVault | `deployment-b64a4e91d5b71bf1--2` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | ALP / StableCoinVault | `deployment-b64a4e91d5b71bf1--3` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | MorphToken | `deployment-c3fccccbb29bd830--1` | 0 | 0.0% | 0 | 2 | -2 | — |
| 86 | FLIX / LinearVesting | `deployment-f60c4ef228835d0f--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | ERCDDAToken / DDQ | `deployment-ff2cab7ecc60c3d1--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | JPEG’d | `formal-c4-jpegd--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | Superposition | `formal-c4-superposition--1` | 0 | 0.0% | 0 | 0 | +0 | — |
| 86 | Tapioca twTAP | `formal-c4-tapioca--1` | 0 | 0.0% | 0 | 0 | +0 | — |
