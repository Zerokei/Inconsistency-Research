# DimonCoin（CVE-2018-11411）：算术盗币范围剔除

2026-10-22，用户确认将当前盗币 finding 剔除出访问控制 GroundTruth，先保存本地。
通过统一更新器应用 [classification-review-input.json](classification-review-input.json)，
解除该候选的暂缓状态，生成正式详情及下载报告，分类标签为空。

核心路径：令 M=2^256、攻击者余额0、受害者余额100（最小单位），攻击者调用
`transferFrom(attacker, victim, M-100)`。接收方加法回绕为0，名义付款者减法下溢为100，
实际价值方向与函数参数和事件的名义方向相反。普通向零余额攻击者的直接盗转会失败。
原始披露已有正确的反向参数 PoC；修正的是本地旧模型报告的简化描述。

只修正 allowance 比较后，攻击者合法给自己足额授权，核心盗币仍然成立。
因此本条按算术回绕处理。另保留真实并存的权限问题：原始 allowance 比较写反；
`transferFrom(victim, victim, M-100)` 在顺序更新同一余额槽后使余额恢复100，
却把 victim→attacker 的额度从0改成100。剔除本条不表示整份合约没有权限缺陷，
也不将这个额度写入构造当成另一条已证实的盗币路径。

保存完整 transferFrom、正常 transfer 和 approve/allowance 三处带注释源码，
五行机制对照，以及 [六组模运算验算](arithmetic-verification.json)。
证据同时放入网站的 supplemental-evidence 并生成可下载网页，未写入冻结数据。
本轮没有执行 EVM、确认历史盗币交易、独立完成链上 runtime 比对或核验最终补丁。

原始来源：

- [CVE-2018-11411](https://www.cve.org/CVERecord?id=CVE-2018-11411)
- [Jonghyuk Song · DimonCoin 原始披露与部分 PoC](https://medium.com/coinmonks/dimoncoin-fud-erc20-token-allows-attackers-to-steal-all-victims-balances-cve-2018-11411-ba9a320604f9)

统一构建、全站完整性检查和数据库测试通过。浏览器核对原候选路由与正式案例页，
剔除标识、五行对照、三个关键代码锚点及验算链接正确，无残留 Pattern 标签或横向溢出。
既有案例、分类定义及其他决定不变，候选/CVE 身份、其他暂缓条目和原准备报告保留，
4 份冻结文件哈希不变。见 [classification-verification.json](classification-verification.json)
与 [classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-eth-0xf084d5bc3e35e3d903260267ebd545c49c6013d0-01-report.html

本地数值证据：
http://127.0.0.1:18765/evidence/dc-eth-0xf084d5bc3e35e3d903260267ebd545c49c6013d0-01-report-1.html

已保存本地并更新预览，未发布线上。
