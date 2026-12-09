# Reaper Farm / ReaperVaultV2：未经授权的份额赎回

2026-10-22，用户确认归入 **Unauthorized Asset Disposition**，先保存本地。
通过统一更新器应用 [classification-review-input.json](classification-review-input.json)，
更新标题、简述、漏洞描述、归类理由与修复说明。

核心关系为 `caller → owner 份额授权 → _burn(owner, shares) → 资产支付给 receiver`。
withdraw/redeem 共用路径没有检查本人或份额代理资格，允许攻击者扣除受害者份额并向
自选接收者付款。额度应为 owner 对 caller 的金库份额 allowance，单位为 shares，
不能混成底层代币授权或 owner 对金库地址的授权。内部 burn 的余额检查与 nonReentrant
不承担这一职责。

保留原两个源码片段与锚点，新增 redeem、_burn、正常 transferFrom 和 _spendAllowance
四处对照。修复示意在共用路径的 burn 前校验并消费份额授权，保留本人操作、合法代理
和自选接收者语义；不将其标为项目方已核验补丁。本轮没有重新执行 fork 测试。

主要来源：

- [DeFiHackLabs 公开复现](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2022-08/ReaperFarm_exp.sol)
- [ERC-4626 withdraw](https://eips.ethereum.org/EIPS/eip-4626#withdraw)
- [ERC-4626 redeem](https://eips.ethereum.org/EIPS/eip-4626#redeem)

统一构建、全站完整性检查和数据库测试通过。浏览器核对分类标签、旧报告路由、
两条入口、销毁与付款代码、份额额度和四行操作对照，无页面横向溢出。
既有案例与分类决定未变，23 份冻结文件哈希不变。
见 [classification-verification.json](classification-verification.json) 和
[classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report.html

已保存本地并刷新预览，未发布线上。
