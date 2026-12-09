# 实验 42：授权 CHECK 语义 IR v2 扩展验证报告

## 结论

`authorization-program-ir-v2` 没有通过 Gate 1。扩大到 18 个 ACTaint 历史漏报后，结果为：

- development witness：4/4；
- frozen validation witness：11/14；
- 合法近邻：9/10；
- 结构检查：18/18；
- 两次构建逐字节一致：18/18；
- 生产编码器中的专案字段：0；
- dynamic-payload 专用字段：0；
- 模型调用：0。

因此，当前 v2 已经明显优于实验 41 的 v1：它能区分真实 guard、裸布尔表达式、被丢弃的外部布尔返回值，并能恢复多数 caller/owner/effect 与跨入口关系；但它还不能作为后续 LLM 检测层的冻结输入格式。失败集中在三类通用程序语义和一项源码闭包问题，而不是某个具体漏洞 Pattern。

机器可读结果见 [gate1-result-v4.json](evaluation/gate1-result-v4.json)，逐项 Oracle 见 [oracle-v4.json](evaluation/oracle-v4.json)。

## 样本与执行纪律

最终可执行 revision 4 仍固定为 4 个 development finding、14 个 validation finding 和 10 个合法近邻。18 个 finding 均为 ACTaint 冻结基线中的严格 FN，且根因不要求解释 arbitrary target/calldata、selector 错位、delegatecall payload 或 caller suffix transport。

revision 2 与 revision 3 没有被偷偷重算或并入分数：

1. revision 2 在 Wildcat H-03 前中止。当前 registry 后来补入一个接口文件，而实验 22 的冻结事实库早于该补充，导致源码清单无法绑定；见 [validation-run-v2-aborted.json](results/validation-run-v2-aborted.json)。
2. revision 3 的执行前预检发现 TraitForge H6 的两个登记文件字节完全相同，但旧事实库只绑定其中一个路径，因此同样未进入语义评分；见 [preflight-v3-failed.json](results/preflight-v3-failed.json)。
3. revision 4 分别以 Lens M-04 和 Decent Bridge M-02 替代上述两个不兼容 checkpoint。27/27 个登记文件与当前 registry、冻结事实库均精确绑定后才冻结并执行；见 [preflight-v4-pass.json](results/preflight-v4-pass.json)和 [revision4-freeze.json](config/revision4-freeze.json)。

上述替换没有改动 development 冻结后的语义编码器或 Schema。`build_ir_v2.py` 仍保持 SHA-256 `3fb89410...f4108`，Schema 仍保持 `d60ea121...7e9`。

## 逐案结果

| 分组 | 结果 | 案例 |
|---|---:|---|
| Development | 4/4 | Curves H-05、Lybra H3、Ethena M-01、Vader M-01 |
| Validation 通过 | 11/14 | Axelar M-06、空签名 V-1、JPEG’d M-09、MIMO H-02、Lens M-08、Olas H-02、Lens M-04、Decent Bridge M-02、TraitForge M17、Tapioca H-19、Behodler M-13 |
| Validation 未通过 | 3/14 | Revert Lend H-04、Basin H-01、Rubicon M-31 |
| 合法近邻 | 9/10 | 仅 Lens M-04 的 `whenNotPaused` 实现无法在登记源码闭包内解析 |

通过并不表示 Detector 已检出漏洞。它只表示 Oracle 要求的入口、检查、主体、调用或效果关系已经被 IR 忠实保留；漏洞判断仍属于后续语义层。

## 三个表示缺口

### 1. 结构体成员在调用绑定中退化为临时引用

Revert Lend H-04 的公开 `execute()` 会调用：

```solidity
_transferToken(instructions.recipient, ...);
```

IR 保留了完整源码语句，但调用绑定把第一个实参写成 `REF_299` 等 Slither 临时引用，没有恢复为 `instructions.recipient -> to`。因此，人仍能从源码片段看出收款人，程序化的 principal/effect binding 却不成立。这是“信息仍在文本里，但没有进入结构化关系”的典型缺口。

### 2. storage accessor 后的成员写入未被识别为效果

Basin H-01 的实现槽更新为：

```solidity
StorageSlotUpgradeable.getAddressSlot(_IMPLEMENTATION_SLOT).value = newImplementation;
```

当前 IR 将它编码为一次 `getAddressSlot` CALL，未生成 `WRITE`。入口、`_authorizeUpgrade`、结构检查以及后续升级调用均已恢复，但最关键的受保护对象——实现槽——没有形成 effect 记录。

### 3. 局部函数指针分派没有恢复为调用边

Rubicon M-31 通过条件表达式选择函数：

```solidity
fn = matchingEnabled ? _offeru : super.offer;
return fn(...);
```

IR 保留 `matchingEnabled` 分支和两行源码，但没有生成四参数 `offer -> _offeru` 的 CALL 边。结果是模型可以尝试从文本重建，但关系索引无法把公开替代入口和未排序订单路径直接连起来。

三项都适合用通用机制修复：表达式别名恢复、l-value 效果提取、局部 callable dataflow。它们不应实现成 Revert、Basin 或 Rubicon 专用规则。

## 合法近邻失败

Lens M-04 的 `LensHub.unfollow()` 明确带有 `whenNotPaused`，而两个 FollowNFT 替代入口及共享 `_unfollow` 效果都已恢复。但是登记的两份源码没有包含继承来的 modifier 实现，IR 只能输出：

```text
APPLIES whenNotPaused implementation=unknown body_gate=unknown
```

这准确反映了输入证据上限，却不能证明该合法近邻是一个真实阻断 guard，所以不能计入 10/10。该问题应通过依赖源码闭包或显式 evidence ceiling 解决，不能仅凭 modifier 名称把它强行标成安全。

## 已验证的增量能力

扩展集确认 v2 的以下改进是通用的，而非只适用于 Curves：

- `if (...) return`、`if (...) revert`、`require`、loop control 与普通 branch 可以分开表达；
- 空签名数组的 vacuous success、Axelar 的提前放行、Tapioca 的缺失链约束均可恢复；
- Olas 两个入口传给同一 sink 的真实来源与配置常量可以精确对比；
- MIMO 的 owner/proxy/零值映射关系、TraitForge 的 operator/owner 查询错位、Behodler 的生命周期 gate 与公开参数写入均可表达；
- Decent 的收费完整流程、`onlyUtb` 合法边界和公开 Router 子步骤可跨六个文件恢复；
- JPEG’d 的 `extcodesize` assembly 没有被伪解释，而是连同精确源码和 `UNRESOLVED[assembly_semantics]` 一起保留。

## 规模与稳定性

revision 4 覆盖 18 案、27 个登记源码文件、47,762 行。生成：

- 2,559 个 frame；
- 13,382 条 IR record；
- 1,985 条 CHECK；
- 1,003 个外部入口；
- 8,459,797 bytes JSON IR；
- 2,873,815 bytes 中性文本 IR。

第二遍 `--check` 对 18 个 JSON、18 个文本输入及索引全部逐字节一致。13 项定向测试通过；独立 evaluator 的保存结果也通过字节复核。输入文本只使用 `dev-NNN` / `val-NNN`，不含 case ID 或 finding ID。

## 研究结论与下一步边界

扩大样本量是必要的：如果仍停留在四个 development case，v2 会得到 4/4 的误导性全通过结论。新增验证把缺陷定位到了更本质的程序表示边界，而非继续堆叠 DeFi 业务 Pattern。

下一版不应回写 v2。合理的 IR v3 开发项是：

1. 从静态变量表、AST 或源码表达式恢复 struct/member/index 实参，不把 `REF_*` 当作最终 principal；
2. 以通用 l-value 规则补全 accessor/member/index 写入效果；
3. 为局部函数值建立定义—使用链和有限 target set；
4. 对未纳入登记源码的 modifier/callee 明确输出 dependency evidence ceiling；
5. 将本轮四个失败点转为 development regression，另选未参与设计的新 validation cohort，再决定是否进入模型理解实验。

在上述 Gate 再次通过前，不运行 Luna，也不声称 Detector recall、precision 或优于 ACTaint。
