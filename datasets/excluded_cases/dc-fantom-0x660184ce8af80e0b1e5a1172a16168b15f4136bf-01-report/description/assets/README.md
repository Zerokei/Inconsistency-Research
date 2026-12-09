# Grim Finance / GrimBoostVault：重入记账范围剔除

2026-10-22，用户确认剔除出访问控制 GroundTruth，先保存本地。
通过统一更新器应用 [classification-review-input.json](classification-review-input.json)，
更新标题、漏洞描述、剔除理由、代码注释及修复说明，分类标签为空。

核心机制：`depositFor()` 在外部调用前记录资产快照，允许恶意 token 的
`transferFrom()` 回调递归进入存款。最深层仅存入一次真实 want LP，
各层返回时又分别用各自的旧快照将同一增量重复归属并发行份额。
随后 `withdrawAll()` 消耗攻击者自己被错误放大的份额，造成超额赎回。

剔除依据是执行原子性和存款记账错误，而不是身份、管理员角色或代理授权缺失。
`balance()` 仍汇总真实 want 与策略资产，假 token 空转账不会在本复现中直接
按申报金额铸造正额份额；不因出现恶意外部合约就单独归入外部身份认证缺失。
普通 deposit 与 depositFor 的重入保护差异不等于授权约束不一致。

保留原两个源码片段及锚点，追加实际资产核算、本人份额销毁与本人收款的源码对照。
修复建议保留公开存款与代存，重点恢复共享重入保护及一次入金只计入一次的记账关系。
使用“避免可成功完成的嵌套存款”表述，适配本地 counter 式 ReentrancyGuard。

主要来源：[DeFiHackLabs 公开复现](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2021-12/Grim_exp.sol)。
本轮未重新运行链上 fork，也未核验项目方最终补丁；剔除不否认攻击事件及资金影响。

统一构建、全站完整性检查和数据库测试通过。浏览器核对原报告链接与正式案例页，
已剔除标识、四行代码对照及新增源码锚点正确，无残留 Pattern 标签或横向溢出。
既有案例、分类定义及其他分类决定不变，4 份冻结文件哈希不变。
见 [classification-verification.json](classification-verification.json) 和
[classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-fantom-0x660184ce8af80e0b1e5a1172a16168b15f4136bf-01-report.html

已保存本地并更新预览，未发布线上。
