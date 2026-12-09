# Pickle Finance / ControllerV4：外部 Jar 身份校验缺失

2026-10-22，用户确认将该案例归入 **Missing External Contract Authentication**，先保存本地。

通过 `vulnerability-atlas/tools/update_case.py` 应用
[classification-review-input.json](classification-review-input.json)，更新标题、简述、漏洞描述、
归类理由和修复说明。保留原三个代码片段及锚点，新增可信 Jar 登记、正常提款身份检查、
转换器内部调用、策略授权检查与伪 Jar 转账的源码对照。

核心依据是 `setJar()` 建立受控的 `jars[token]` 登记，正常提款也校验这一身份，
而换仓入口直接信任任意 `_fromJar`、`_toJar`。完整路径保留已批准转换器对内部目标及
selector 的控制缺口：Controller 上下文中的普通外部调用取得策略认可，资产进入
Controller 后，再由获额度的伪 Jar `deposit()` 转走。没有将其写成任意未批准转换器的
直接 delegatecall，也未声称只补 Jar 白名单即可修复所有问题。

## 原始材料与复现边界

- [original-evil-jar-readme.md](original-evil-jar-readme.md)：联合技术复盘，固定提交
  `f6a90498282e679c859f489c9caee8826b80c21b`，区分原始多阶段攻击与简化复现。
- 完整 `Pickle_exp.sol` 保存于
  `vulnerability-atlas/content/supplemental-source/pickle-controller/`，固定提交
  `4b55dffe3e9fd35099c95af728b4af58b75c6b2b`；SHA-256
  `946d7bd20228980ed6a84a463adc0ca28ea25d5df188a75bc807a247d5595597`。
- [source-provenance.json](source-provenance.json)：来源、提交和原始字节保存依据。
- CurveProxyLogic、StrategyBase 为同库存档模块对照，未独立比对其攻击时部署的 runtime。
  本次没有重新执行 fork 测试，也未独立核验历史 allowlist 或应急处置交易。

## 保存与验证

统一构建、全站完整性检查及数据库测试通过。浏览器核对了分类标签、旧报告路由、
五行操作对照、旧代码锚点及伪 Jar 的真实转账代码，没有页面横向溢出。
其他既有案例与分类决定、冻结候选身份及 77 份原始文件哈希未变。
详见 [classification-verification.json](classification-verification.json) 和
[classification-preview.png](classification-preview.png)。

本地详情：
http://127.0.0.1:18765/cases/dc-eth-0x6847259b2b3a4c17e7c43c54409810af48ba5210-01-report.html

已保存本地，未发布。
