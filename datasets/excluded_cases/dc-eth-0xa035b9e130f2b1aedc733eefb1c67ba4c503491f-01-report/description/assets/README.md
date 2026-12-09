# Compound / cTUSD：TUSD 双入口兼容性问题剔除

2026-10-22，用户确认将该案例剔除出访问控制 GroundTruth，并更新本地预览。
通过统一更新器应用 [classification-review-input.json](classification-review-input.json)，
状态为 `excluded`，Pattern 为空；保留原候选身份、原始资料和源码锚点。

剔除依据：公开回收非底层误转代币是原有设计，admin 为固定收款人，underlying 则
不应被任何调用者通过此入口扫走。地址不等式不能识别 TUSD 的两个入口实际操作同一
资产，属于资产身份识别与多入口代币兼容性错误。正确保护底层资产后可保留公开调用。

汇率依据真实现金余额计算，现金先被误转走才导致后续经济影响；没有据此硬归入
Economic Input Manipulation 或 Unauthorized Asset Disposition。页面区分了
admin 限制建议、余额不变量保护与实际 TUSD 侧禁用旧转发调用的修复。

主要来源：

- [ChainSecurity 原始披露](https://www.chainsecurity.com/blog/trueusd---compound-vulnerability/)：双入口、误转机制及修复建议。
- [OpenZeppelin 复盘](https://www.openzeppelin.com/news/compound-tusd-integration-issue-retrospective)：实际 TUSD 侧修复与没有资金损失的记录。
- [DeFiHackLabs 公开 PoC](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2022-03/CompoundTusd_exp.sol)：历史状态下的余额变化演示，未重新执行，不标为真实盗币交易。

统一构建、全站完整性检查与数据库测试通过。浏览器核对剔除状态、空 Pattern、四行
代码对照和旧报告链接，无页面横向溢出。既有案例及分类决定未变，15 份冻结文件哈希
保持不变。见 [classification-verification.json](classification-verification.json) 和
[classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-eth-0xa035b9e130f2b1aedc733eefb1c67ba4c503491f-01-report.html

已保存本地并刷新预览，未发布线上。
