# 按编译配置统计的授权图报警数

registry_version 412，清单修订 2。每行对应一个审计场景中的一份编译配置，计数来自 C1、C2、E1、E2、E3 的实际报告行。同一权限问题可以涉及多个入口或操作。源码位置在各配置内按文件和字节区间去重。同条数并列。

## dev10 本次复测的 7 份配置

分母为实验 343 的 294 条报警。表内沿用原始 7 份配置。Centrifuge 按普通部署配对单独扫描时有 38 条，较表中多 2 条，来自同一 GT 的两个外层入口。[实验 343 结果](results.json)

| 排名 | 项目 | 配置 | 报警数 | 占比 | 源码位置数 | 最多的两类决定（条） |
|---:|---|---|---:|---:|---:|---|
| 1 | Vader | `formal-c4-vader-2021-04-production-v2--1` | 140 | 47.6% | 66 | ledger credit（53）、debit（29） |
| 2 | GYM Network | `deployment-773e4885d4024c5c--1` | 52 | 17.7% | 26 | ledger credit（30）、destination（22） |
| 3 | Centrifuge | `formal-c4-centrifuge--1` | 36 | 12.2% | 18 | ledger credit（13）、debit（10） |
| 4 | GFA / Reward | `deployment-cc67fa8645d21fcd--1` | 26 | 8.8% | 10 | debit（11）、ledger destination（9） |
| 5 | PoolTogether Prize Pool / PoolTogether Vault | `formal-c4-pooltogether-july--1` | 20 | 6.8% | 6 | issuance（15）、destination（3） |
| 6 | NGFSToken | `deployment-3a454a74efac3992--1` | 15 | 5.1% | 4 | ledger credit（13）、debit（1） |
| 7 | Munchables | `formal-c4-munchables--1` | 5 | 1.7% | 4 | ledger credit（2）、destination（1） |

## dev7 全量 100 份配置

分母为实验 340 同版运行的 2,847 条报警。报警数中位数为 13.5。按 Tukey 上界（第 75 百分位加 1.5 倍四分位距，采用线性插值）筛出报警量异常高的配置，阈值为 80.875 条。前 10 份均超过阈值，合计 1,294 条。后续复测列记录同一配置最近一次有数据的版本及报警数。[全量运行](../340-claim-funded-payout/REPORT.md) · [dev8 复测](../341-scoped-transfer-authority/REPORT.md) · [dev9 复测](../342-transfer-credit-authority/REPORT.md) · [dev10 复测](REPORT.md)

| 排名 | 项目 | 配置 | 报警数 | 占比 | 源码位置数 | 最多的两类决定（条） | 后续复测 |
|---:|---|---|---:|---:|---:|---|---|
| 1 | Maia DAO · 2023-05 | `formal-c4-maia-2023-05--1` | 208 | 7.3% | 38 | ledger credit（80）、destination（76） | — |
| 2 | Lybra | `formal-c4-lybra--1` | 180 | 6.3% | 66 | ledger credit（82）、destination（39） | 178（dev9） |
| 3 | Vader | `formal-c4-vader-2021-04-production-v2--1` | 141 | 5.0% | 67 | ledger credit（53）、debit（30） | 140（dev10） |
| 4 | BendDAO | `formal-c4-benddao--1` | 126 | 4.4% | 26 | ledger credit（64）、destination（41） | — |
| 5 | Revert Lend | `formal-c4-revert-lend--1` | 120 | 4.2% | 15 | destination（68）、instruction（28） | — |
| 6 | SafeMoon | `deployment-5edfef1e4e56b21b--1` | 119 | 4.2% | 16 | ledger credit（105）、debit（12） | 119（dev9） |
| 7 | NOVO | `deployment-18f6e499e53aea28--1` | 115 | 4.0% | 17 | ledger credit（99）、debit（13） | 109（dev9） |
| 8 | Spartan | `formal-c4-spartan--1` | 107 | 3.8% | 42 | ledger credit（45）、destination（43） | — |
| 9 | Vader V2 | `formal-c4-vader-2021-11--1` | 94 | 3.3% | 21 | destination（26）、ledger credit（26） | 67（dev9） |
| 10 | INIT Capital | `formal-c4-init-capital--1` | 84 | 3.0% | 27 | ledger credit（33）、destination（14） | 72（dev9） |
| 11 | Backd | `formal-c4-backd--1` | 63 | 2.2% | 22 | ledger credit（43）、destination（12） | 63（dev9） |
| 12 | ALP / StableCoinVault | `deployment-b64a4e91d5b71bf1--1` | 56 | 2.0% | 17 | ledger credit（29）、destination（15） | 55（dev9） |
| 13 | GYM Network | `deployment-773e4885d4024c5c--1` | 52 | 1.8% | 26 | ledger credit（30）、destination（22） | 52（dev10） |
| 13 | GYM Network | `deployment-773e4885d4024c5c--2` | 52 | 1.8% | 26 | ledger credit（30）、destination（22） | 52（dev9） |
| 13 | Gondi | `formal-c4-gondi--1` | 52 | 1.8% | 27 | destination（16）、debit（10） | — |
| 16 | Curves | `formal-c4-curves--1` | 49 | 1.7% | 13 | ledger credit（17）、destination（12） | — |
| 17 | ROIToken | `deployment-9e8ac3ea96f692b5--1` | 48 | 1.7% | 20 | ledger credit（32）、debit（14） | 48（dev9） |
| 18 | Behodler | `formal-c4-behodler--1` | 47 | 1.7% | 32 | ledger credit（25）、issuance（12） | 42（dev9） |
| 19 | Rubicon | `formal-c4-rubicon--1` | 46 | 1.6% | 28 | destination（33）、instruction（6） | — |
| 20 | NFTX | `formal-c4-nftx--1` | 44 | 1.5% | 19 | destination（26）、ledger credit（6） | 44（dev9） |
| 20 | Yield | `formal-c4-yield--1` | 44 | 1.5% | 10 | destination（16）、issuance（8） | — |
| 22 | Ethena | `formal-c4-ethena--1` | 39 | 1.4% | 9 | ledger credit（13）、destination（12） | — |
| 23 | P404Token · MetaDragon | `deployment-83ebeba4ff383bc9--1` | 38 | 1.3% | 14 | ledger credit（20）、debit（7） | 37（dev9） |
| 23 | P404Token · MetaDragon | `deployment-83ebeba4ff383bc9--2` | 38 | 1.3% | 14 | ledger credit（20）、debit（7） | 37（dev9） |
| 25 | TrustPad | `deployment-6a2833a86ad1d6e0--1` | 34 | 1.2% | 10 | ledger credit（25）、destination（6） | — |
| 25 | LeetSwapV2Pair | `deployment-800b5db271e518a2--1` | 34 | 1.2% | 11 | ledger credit（18）、destination（8） | 34（dev9） |
| 27 | Lens | `formal-c4-lens--1` | 33 | 1.2% | 7 | debit（17）、ledger destination（12） | 15（dev8） |
| 28 | HPAY · MintableAutoCompundRelockBonus | `deployment-3c305b2cdabb0a64--1` | 32 | 1.1% | 11 | ledger credit（20）、issuance（5） | — |
| 28 | Centrifuge | `formal-c4-centrifuge--1` | 32 | 1.1% | 16 | ledger credit（13）、debit（6） | 36（dev10） |
| 28 | Maia DAO · 2023-09 | `formal-c4-maia-2023-09--1` | 32 | 1.1% | 9 | destination（18）、ledger credit（8） | — |
| 31 | Axelar | `formal-c4-axelar--1` | 31 | 1.1% | 8 | destination（8）、instruction（8） | — |
| 31 | yAxis | `formal-c4-yaxis--1` | 31 | 1.1% | 6 | destination（14）、spender（8） | — |
| 33 | TempleDAO / StaxLPStaking | `deployment-d13bd8f265f0de00--1` | 29 | 1.0% | 7 | ledger credit（21）、destination（6） | — |
| 34 | MinterProxyV2 · Chainge Finance | `deployment-d272d460725f31cd--1` | 28 | 1.0% | 5 | destination（15）、instruction（7） | — |
| 34 | Decent Bridge / Decent · UTB | `formal-c4-decent--1` | 28 | 1.0% | 13 | ledger credit（8）、destination（7） | — |
| 36 | NGFSToken | `deployment-3a454a74efac3992--1` | 26 | 0.9% | 6 | ledger credit（22）、debit（3） | 15（dev10） |
| 36 | GFA / Reward | `deployment-cc67fa8645d21fcd--1` | 26 | 0.9% | 10 | debit（11）、ledger destination（9） | 26（dev10） |
| 36 | GFA / Reward | `deployment-cc67fa8645d21fcd--2` | 26 | 0.9% | 10 | debit（11）、ledger destination（9） | 26（dev9） |
| 36 | ShadowFi | `deployment-ff6aff6949efa506--1` | 26 | 0.9% | 10 | ledger credit（20）、debit（4） | 24（dev9） |
| 40 | TIME / TokenERC20 | `deployment-87457ac024326bcf--3` | 24 | 0.8% | 9 | ledger credit（10）、destination（5） | — |
| 40 | RabbitHole | `formal-c4-rabbithole--1` | 24 | 0.8% | 15 | ledger credit（10）、debit（7） | 18（dev9） |
| 42 | Quixotic / ExchangeV4 | `deployment-df5a4f4e082c0818--1` | 23 | 0.8% | 4 | destination（19）、instruction（4） | 23（dev8） |
| 42 | AISPACE | `deployment-fb0671eccdd13988--1` | 23 | 0.8% | 6 | ledger credit（18）、debit（5） | 7（dev9） |
| 44 | Phoenix Finance / leveragedPool | `deployment-18c26b9dd85c0d41--1` | 21 | 0.7% | 3 | instruction（13）、destination（4） | — |
| 44 | PoolTogether Prize Pool / PoolTogether Vault | `formal-c4-pooltogether-july--1` | 21 | 0.7% | 6 | issuance（15）、destination（3） | 20（dev10） |
| 46 | OpenLeverage · RewardVaultDelegator / RewardVault | `deployment-990d93c44f8369b1--1` | 19 | 0.7% | 3 | destination（12）、instruction（7） | — |
| 47 | The Sandbox / Land | `deployment-8916fc0604cb518c--1` | 17 | 0.6% | 10 | debit（9）、ledger destination（7） | — |
| 47 | Basin | `formal-c4-basin--1` | 17 | 0.6% | 4 | destination（8）、ledger credit（4） | — |
| 49 | Connext | `formal-c4-connext--1` | 16 | 0.6% | 5 | destination（7）、instruction（6） | — |
| 50 | AstridProtocol | `deployment-a4b492e55053dd22--1` | 14 | 0.5% | 11 | attesting instance（5）、destination（3） | — |
| 51 | LiquidXv2Zap | `deployment-41bcf654d646c940--1` | 13 | 0.5% | 7 | destination（7）、attesting instance（4） | — |
| 51 | V3Migrator · Biswap | `deployment-cd858ee73dbf6e44--1` | 13 | 0.5% | 4 | destination（8）、instruction（5） | — |
| 53 | BabySwap · BabySmartRouter | `deployment-20bc06646f3298d6--1` | 12 | 0.4% | 5 | destination（8）、instruction（4） | — |
| 53 | AnyswapV4Router | `deployment-b80a452a3fa7899e--1` | 12 | 0.4% | 4 | issuance（7）、destination（4） | — |
| 53 | Gro | `formal-c4-gro--1` | 12 | 0.4% | 4 | destination（4）、ledger credit（4） | 9（dev9） |
| 56 | Maple Fixed-Term Loan | `formal-c4-maple--1` | 11 | 0.4% | 4 | destination（8）、scalar claim transfer（2） | — |
| 56 | Olas | `formal-c4-olas--1` | 11 | 0.4% | 6 | spender（6）、destination（4） | — |
| 56 | Stader | `formal-c4-stader--1` | 11 | 0.4% | 10 | ledger credit（5）、debit（2） | — |
| 59 | MIMO | `formal-c4-mimo--1` | 10 | 0.4% | 4 | destination（5）、instruction（5） | — |
| 60 | Reaper Farm / ReaperVaultV2 | `deployment-9559d56c792cf145--1` | 9 | 0.3% | 4 | destination（5）、debit（2） | — |
| 60 | XBridge | `deployment-9d45ae0d6a2bbe73--1` | 9 | 0.3% | 8 | destination（5）、ledger credit（3） | — |
| 62 | Pickle Finance / ControllerV4 | `deployment-76df5b78a6d0dff9--1` | 8 | 0.3% | 2 | destination（4）、spender（4） | — |
| 62 | DODO VendingMachine | `deployment-7f265eb7a5bd0f8b--1` | 8 | 0.3% | 3 | destination（6）、allowance update（1） | — |
| 62 | DODO VendingMachine | `deployment-7f265eb7a5bd0f8b--2` | 8 | 0.3% | 3 | destination（6）、allowance update（1） | — |
| 62 | PoolTogether Draw Auction | `formal-c4-pooltogether-august--1` | 8 | 0.3% | 3 | ledger credit（5）、destination（3） | — |
| 66 | BancorNetwork | `deployment-2b23f261144abc57--1` | 7 | 0.2% | 2 | destination（7） | — |
| 67 | RobotBTC | `deployment-3917c57a5b73f42c--1` | 6 | 0.2% | 5 | ledger destination（2）、debit（1） | — |
| 68 | TSURUWrapper | `deployment-87239eb2f384c9a8--1` | 5 | 0.2% | 3 | ledger credit（4）、destination（1） | — |
| 69 | Cryptbond | `deployment-c0922c8bd45ca009--1` | 4 | 0.1% | 4 | ledger credit（4） | — |
| 69 | LEVUSDC / LevErc20 | `deployment-d3f2675274e39e96--1` | 4 | 0.1% | 4 | debit（2）、ledger destination（1） | — |
| 69 | Munchables | `formal-c4-munchables--1` | 4 | 0.1% | 3 | ledger credit（2）、destination（1） | 5（dev10） |
| 72 | NewIntelTechMedia | `deployment-26fccd38b057746f--1` | 3 | 0.1% | 2 | ledger credit（3） | — |
| 72 | Visor / RewardsHypervisor | `deployment-66a2241e895593af--1` | 3 | 0.1% | 2 | destination（2）、issuance（1） | — |
| 72 | Loopring / ProtocolFeeVault | `deployment-f544d0a6eb18055f--1` | 3 | 0.1% | 2 | custody asset choice（2）、spender（1） | — |
| 72 | AIRDROPX BORN / XBORNID | `deployment-ffd0256ae489074c--1` | 3 | 0.1% | 2 | ledger credit（3） | — |
| 76 | EAI_TokenERC | `deployment-17bd8c920c040773--1` | 2 | 0.1% | 2 | ledger credit（1）、ledger destination（1） | — |
| 76 | Aurora IDXM | `deployment-6d828ad03511fe40--1` | 2 | 0.1% | 2 | ledger credit（1）、ledger destination（1） | — |
| 76 | Aurora DAO / AURA | `deployment-780c89f0b0d88d5e--1` | 2 | 0.1% | 2 | ledger credit（1）、ledger destination（1） | — |
| 76 | TIME / TokenERC20 | `deployment-87457ac024326bcf--1` | 2 | 0.1% | 1 | destination（1）、instruction（1） | — |
| 76 | TIME / TokenERC20 | `deployment-87457ac024326bcf--2` | 2 | 0.1% | 1 | destination（1）、instruction（1） | — |
| 76 | AzukiDAO / Bean | `deployment-a6fd4e5b3ba85370--1` | 2 | 0.1% | 2 | debit（1）、ledger destination（1） | — |
| 76 | MorphToken | `deployment-c3fccccbb29bd830--1` | 2 | 0.1% | 2 | ledger credit（2） | 0（dev9） |
| 76 | AurumNodePool | `deployment-f22c8923ef34c81a--1` | 2 | 0.1% | 2 | destination（2） | — |
| 84 | cERC20 · Melo | `deployment-047c2ee51394f0d9--1` | 1 | 0.0% | 1 | ledger credit（1） | — |
| 84 | BOMBBA | `deployment-11b96452fcfed789--1` | 1 | 0.0% | 1 | ledger credit（1） | — |
| 84 | BAFCToken | `deployment-12f70f55c67820f7--1` | 1 | 0.0% | 1 | ledger credit（1） | — |
| 84 | NOVO | `deployment-18f6e499e53aea28--2` | 1 | 0.0% | 1 | instruction（1） | — |
| 84 | BGeoToken · BEGO | `deployment-3479e7fca30a72c8--1` | 1 | 0.0% | 1 | ledger credit（1） | — |
| 89 | NewIntelTechMedia | `deployment-2a7b0c55bd527d45--1` | 0 | 0.0% | 0 | — | — |
| 89 | SimplePriceOracle · Rikkei | `deployment-336b9aab0f57792a--1` | 0 | 0.0% | 0 | — | — |
| 89 | BTC2X / B2X | `deployment-55bb27a13928d916--1` | 0 | 0.0% | 0 | — | — |
| 89 | 88mph / NFT | `deployment-7912fa897840557a--1` | 0 | 0.0% | 0 | — | — |
| 89 | WalletLibrary | `deployment-b58927eebeefc872--1` | 0 | 0.0% | 0 | — | — |
| 89 | ALP / StableCoinVault | `deployment-b64a4e91d5b71bf1--2` | 0 | 0.0% | 0 | — | — |
| 89 | ALP / StableCoinVault | `deployment-b64a4e91d5b71bf1--3` | 0 | 0.0% | 0 | — | — |
| 89 | FLIX / LinearVesting | `deployment-f60c4ef228835d0f--1` | 0 | 0.0% | 0 | — | — |
| 89 | ERCDDAToken / DDQ | `deployment-ff2cab7ecc60c3d1--1` | 0 | 0.0% | 0 | — | — |
| 89 | JPEG’d | `formal-c4-jpegd--1` | 0 | 0.0% | 0 | — | — |
| 89 | Superposition | `formal-c4-superposition--1` | 0 | 0.0% | 0 | — | — |
| 89 | Tapioca twTAP | `formal-c4-tapioca--1` | 0 | 0.0% | 0 | — | — |
