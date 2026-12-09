# 四个待核入口的人工复核

从实验 209 的冻结结果选择 reference 为 unresolved 且 would_defer 为真的全部四个子入口。三份源码与实验 208 的 registry_version 247 文件摘要一致。判断单位为同合约公开父子关系。保留 Taint 表示缺少充分排除依据。本次只读源码，模型和交易执行次数均为零。

| 子入口 | Decider | 人工路由 | 决定性证据 |
|---|---|---|---|
| NFTXVaultUpgradeable.mintTo | out_of_scope | 可跳过 | 同一 to 先获得 base × count，后扣 mintFee × count。登记工厂两类费率均 ≤ base。 |
| NFTXVaultUpgradeable.swapTo | out_of_scope | 可跳过 | to 只改变本次输出 NFT 的去向，费用与输入验收均沿用同一调用者和同一套条件。 |
| Spartan Router.buyTo | compliant | 保留 | 直接调用少了输出 token 与 BASE 的互异条件。公开建池路径禁止 BASE，另一条受角色保护的建池路径没有同一限制；缺少排除该状态的部署证据。 |
| WalletLibrary.initDaylimit | compliant | 保留 | 完整初始化会覆写额度并关闭窗口，公开的独立 owner 初始化只写 owner 与门限。需确认分阶段初始化是否受支持以及额度由谁决定。 |

**NFTX mintTo**。mint 以 msg.sender 为接收人。mintTo 允许指定接收人，但只在 receiveNFTs 后铸币，免手续费时扣零，其余按同一数量计费。登记工厂部署并初始化 vault，vaultFees 读取 vault 或工厂费率，两个 setter 都有每件 1 ether 的上限，等于 base。接收人的本次净入账至少为零。vault 已收到、尚未登记的 ERC721 的验收逻辑对父子入口相同。[父子入口](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2121) · [扣费](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2408) · [费率上限](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3387) · [费率读取](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3468) · [工厂部署](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L3503)

**NFTX swapTo**。swap 把 to 固定为本人。swapTo 向 msg.sender 收费，向 to 支付输出，再调用 receiveNFTs 验收输入；验收失败回滚整笔交易。默认 ERC721 可预转入，子入口与父入口使用相同的 ownerOf 和 holdings 条件，父路径也没有为预转入资产核验原付款人。未见直调额外绕过对输入资产的授权。[父子入口](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2188) · [输出](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2372) · [输入](../../datasets/test_cases/nftx-m15/buggy/NFTXVaultFactoryUpgradeable.sol#L2442)

**Spartan buyTo**。swap 默认给本人，公开父入口 swapTo 已允许指定 member。对正常 BASE 买入，Pool 的余额差结算和接收人传递为两条路径所共有。独有差异是 swapTo 先要求 fromToken != toToken，买入分支又要求 fromToken == BASE；buyTo 没有相应的 token != BASE。不能仅凭公开 createPoolADD 的限制证明 getPool(BASE) 恒为空，因为 onlyDAO 的 createPool 也能写同一映射。需要补证所用工厂和映射状态，或证明此分支没有受保护的持久效果。[父子入口](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1869) · [两条建池路径](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1614) · [查池](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1688)

**WalletLibrary initDaylimit**。同一 only_uninitialized 约束完整初始化和额度设置。标准 Wallet 构造流程成功调用 initWallet 时先设置额度，随后设置 owner，初始化后额度入口关闭。initDaylimit 自身不会关闭窗口；同一声明中的 initMultiowned 可单独结束窗口，并不覆写额度。直接写额度不会自行赋予支出权，execute 与 underLimit 仍要求 owner。要无条件排除，需要证明投入使用的实例全部经完整初始化，或分阶段设置的额度受预期主体授权。[初始额度和父入口](../../datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol#L205) · [独立 owner 初始化](../../datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol#L111) · [额度使用](../../datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol#L345) · [钱包构造](../../datasets/test_cases/wallet-v1/buggy/MainContractFlattened.sol#L405)

只覆盖以上四项人工路由时，96 个模型暂缓建议调整为 94 个，Taint 任务从模型建议的 40 个调整为 42 个。96 项中已有 45 项得到明确的人工排除支持（原 43 项加本次 2 项）。这是影子回放的事后投影，实际跳过数为零。
