# FLIX / LinearVesting：未经授权重新初始化

2026-10-22，用户确认归入 **Unauthorized Configuration Modification**，先保存本地。
通过统一更新器应用 [classification-review-input.json](classification-review-input.json)，
更新标题、漏洞描述、归类理由、代码注释与修复说明。

核心路径：公开 `init()` 没有一次性初始化约束，覆盖代理存储中的 `owner`；
攻击者接管后正常通过 `withdraw()` 的 `onlyOwner` 检查，提走托管 FLIX。
`transferOwner()` 对同一字段的正常变更要求当前 owner 授权，提供直接源码对照。
`withdraw.otherToken` 独立于 `init.token`；不将全局 periods/interval 字段覆盖
推导为已有释放计划的时序被改变。实现地址与实际持币代理身份分别保留。

保留原两个源码片段的范围与锚点，在既有范围内补充正常所有权变更的注释，
增加 init / transferOwner / withdraw 三行代码对照。修复以代理实例的一次性初始化
和创建时原子初始化为核心，锁定共享实现仅为附加措施。

来源为 [DeFiHackLabs 公开复现](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2024-02/DN404_exp.sol)。
本轮没有重新执行链上 fork，也未将源码修复建议标为已核验的项目方补丁。

统一构建、全站完整性检查和数据库测试通过。浏览器核对原报告路由与正式案例页，
分类、三行对照及 owner / withdraw / transferOwner 源码锚点正确，无横向溢出。
既有案例、分类定义及其他分类决定不变，11 份冻结文件哈希不变。
见 [classification-verification.json](classification-verification.json) 和
[classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-eth-0xe58acb560fc33e283ab70c700a0f2eed0e333e0a-01-report.html

已保存本地并更新预览，未发布线上。
