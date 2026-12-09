# AstridProtocol：官方 restaked 凭证认证缺失

2026-10-22，用户确认归入 **Missing External Contract Authentication**，先保存本地。
通过统一更新器应用 [classification-review-input.json](classification-review-input.json)，
更新标题、漏洞描述、归类理由、代码注释与修复建议。

直接身份依据：管理员在 `stakedTokens` 登记底层资产与官方 restaked 凭证，
正常 `deposit()` 通过登记凭证铸币。反向 `withdraw()` 却只检查用户凭证自报的
底层资产是否在白名单，没有核对凭证地址是否等于治理登记的对应地址。
假币的余额、授权和转账通过，不证明它具有官方兑换资格。

攻击链为假凭证进入请求 → 假凭证控制份额换算及销毁 → 建立真实资产领取额度 →
`claim()` 正常核对本人请求后支付真实资产。公开 PoC 的 `scaledBalanceOf()` 恒零，
但换算函数可为零份额返回预设的正额兑付；过程无需重入。
候选实现与实际持币代理的地址及执行上下文分别保留。

原三个源码片段及锚点保留，将第一处扩展为完整 `withdraw()`，追加官方映射结构、
受权登记和正常存款铸币三处源码，并补充五行操作对照。
修复示意要求输入凭证等于登记地址，保留普通用户提现及本人领取语义。
将份额差额准确描述为计算，明确原入口没有要求结果为正。

主要来源：[DeFiHackLabs 公开复现](https://github.com/SunWeb3Sec/DeFiHackLabs/blob/main/src/test/2023-10/Astrid_exp.sol)。
本轮未重新执行链上 fork，修复示意不作为已核验的项目方最终补丁。

统一构建、全站完整性检查和数据库测试通过。浏览器核对原报告路由与正式案例页，
分类、五行代码对照和官方映射/铸币/请求/兑付锚点正确，无页面横向溢出。
既有案例、分类定义及其他分类决定不变，35 份冻结文件哈希不变。
见 [classification-verification.json](classification-verification.json) 和
[classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report.html

已保存本地并更新预览，未发布线上。
