# 实验 360 · 将入口身份和本次出资绑定到具体决定

默认 Scanner dev18 在三个开发项目上把 **48 条报警降到 30 条**。消掉的是实验 359 已逐条确认的 18 条 FP，剩余 23 条已确认 FP。原来的 7 条其余报警全部保留。把每张已消警图中的新增 B 单独拿掉，18 张图都会重新报警；加入 B 后 18 条路径仍然可行。D 的身份按入口、家族、决定、源码字节位置、效果和操作数逐项匹配。[逐决定图与源码证据](results.json) · [撤去依据的求解核验](verify.py)

| 项目 | dev17 报警 | dev18 报警 | 原确认 FP | 剩余确认 FP | 保留的其余报警 |
|---|---:|---:|---:|---:|---:|
| TrustPad | 31 | 17 | 29 | 15 | 2 |
| Munchables | 5 | 1 | 4 | 0 | 1 |
| LiquidXv2Zap | 12 | 12 | 8 | 8 | 4 |
| 合计 | 48 | 30 | 41 | 23 | 7 |

## 一次角色检查覆盖哪项操作

TrustPad 在本合约账本的增记、扣减以及动用合约自有资金前都执行了同一项检查。

```solidity
owner() == _msgSender() || hasRole(DEFAULT_ADMIN_ROLE, _msgSender())
```

两个 helper 返回值经编译器绑定回本地状态。左侧将 caller 与地址声明 419 比较，右侧读取声明 39 中固定角色下以 caller 为键的成员位。同一 host 的入口显示，地址的轮换和成员的授予本身受身份控制。抽取器保留声明、字段、角色选择值、守卫位置和维护写入位置。OR 的每个可放行分支都必须给出身份依据，控制本地余额或支出决定的成功路径才获得这一项 B。公开入会、以其他人的成员身份通过、普通布尔开关放行、由本合约代扣第三方账户，都有单独的对照。[角色及维护关系](../../Scanner/scanner/authorization/identity_policy.py) · [实际修饰器](../../datasets/test_cases/dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/buggy/MainContractFlattened.sol#L1988)

在同一角色表含安装写入时，本轮支持一种可静态核对的部署后情形：该分支先将一个整数状态置为固定值，已建模的写入口都只能写入同一值；在该状态及已部署代码条件下，安装守卫不能再次通过。当前证据描述源码中角色门槛的作用域。实际部署时由谁完成初始化属于另一个问题。[实现与边界](../../Scanner/scanner/authorization/identity_policy.py)

## 一笔出资入哪本账，一笔扣账支持哪次兑付

Munchables 的 `lock` 和 `lockOnBehalf` 共享入账。原生币分支以币种键为零且 `msg.value == _quantity` 为成功条件。代币分支将同一币种、同一数量从 caller 转入当前合约。最终增加的是同一仓位单元的数量，受益账户可以由 caller 指定。dev18 给这两条增记补上原生币分支的付款依据，记录两个条件的位置、代币转入位置、入账位置和币种键的下标。[入金条件](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2756) · [转入与记账](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2805)

`unlock` 在同一账本、同一字段按 `[msg.sender][_tokenContract]` 扣减。付款与扣减共享数量来源，实际收款人为 caller。币种键为零时支付原生币，非零时支付该键指向的 ERC-20，两个分支互斥。于是两条收款决定有了消费本人仓位的依据。代存者改写他人 `unlockTime` 的 #110 仍由不同效果上的 D 命中。数量身份只用来连接本次操作，整个过程不求解汇率或估值。[兑付源码](../../datasets/test_cases/munchables-h1/buggy/LockManager.sol#L2833) · [存取共用的账户坐标](../../Scanner/scanner/authorization/asset_account.py)

## 剩余样本与适用范围

按实验 359 的主因，仍有 10 条出资或同账户权益流转、6 条已有仓位收益结算、4 条字段用途、3 条协议限定实例或名单。其中 LiquidXv2Zap 的 8 条涉及 LP、退款和兑付等输出跟随哪个账户，以及 factory 返回的实例由谁限定。本轮新增依据需要能绑定到具体角色检查或币种键与仓位字段。这些剩余决定仍保留给下一轮研究。[原 48 行裁决及源码](../359-three-project-alert-review/REPORT.md)

按 registry_version 412、cohort 修订 2，使用实验 358 同一组 12 份真实配置、同一编译器和生产源码，通过默认 CLI 编译并求解五个图家族。总体报警 **334 → 316**，减少的 18 条全部来自上述开发项目。其余 9 份配置的报警决定逐项一致。原有 10 个独立 GT（#4、#8、#18、#23、#31、#55、#72、#95、#110、#166）在 15 条旧证据上精确匹配并重新求解。三个开发项目保留的另外 7 条为完整 GT 2 条、部分 GT 1 条、登记外风险 1 条、证据不足 3 条。114 条语义请求全部命中缓存，线上调用为零。原有编译诊断与 Detector 完成状态逐份一致，12 份配置中有 6 份仍含部分分析状态。本轮只衡量已选开发与回归面板。[冻结输入、模型及预算](manifest.json) · [默认 CLI 运行入口](evaluate.py)

可运行 `uv run --offline python experiments/360-scoped-authorization-bases/verify.py` 复核冻结结果。另用编译后的正反例覆盖可公开写入的角色表、业务 OR、第三方扣款、不同币种或账户、支付两次、入账两次、手续费与本金来源不同，以及转出本次原生币的情况。同一账本上 E2 单开和 E2、E3 合开得到相同的兑付决定和依据。[定向回归](../../Scanner/tests/test_scoped_authorization_bases.py)
