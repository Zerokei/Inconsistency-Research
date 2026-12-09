# 实验 43：authorization-program-ir-v3 最终报告

## 结论

v3 没有通过 Gate 1，但把实验 42 的三个表示缺口收敛到一个新的通用编码缺口，并区分出两个评分器问题。

| 分组 | 结果 |
|---|---:|
| 已暴露 development finding | 4/4 |
| 冻结 validation finding | 13/14 |
| 合法近邻 | 7/10 |
| validation 字节一致重建 | 14/14 |
| 模型调用 | 0 |

通过只表示关键入口、主体、检查、调用、状态与效果已进入结构化 IR，不代表已经自动判定漏洞。

## 通用增量

v3 在 v2 的确定性事实之上增加四项源码语义恢复：

1. 将 Slither 临时引用恢复到源码实参，使 `instructions.recipient` 等成员表达式重新进入 caller/effect binding；
2. 将 storage accessor 与 state-rooted member/index 赋值归一化为 WRITE；
3. 对局部 function value 建立有限定义—使用关系，恢复三元选择后的调用目标集合；
4. modifier 实现不在登记源码闭包时，明确输出 `requires_dependency_source`，不凭名称把它判成有效 guard。

四个 development regression——Revert Lend H-04、Basin H-01、Rubicon M-31、Lens M-04——全部通过。规则冻结后，才运行 14 个未参与开发的 ACTaint 严格漏报和 10 个合法近邻。validation 预检绑定 27 个登记源码文件、53,558 行，全部与 registry 和冻结 fact store 一致。

## 冻结验证失败分析

### BendDAO H-07：真实 IR 缺口

局部 `storage` 别名的成员写入仍被底层事实表示为 BIND，而不是 WRITE。IR 已保留清算 recipient 与 caller 的绑定，也能证明结算路径没有消费 recorded winner；但拍卖过程中记录 winner 的关键状态转换没有成为结构化 effect。因此 finding 为 13/14 中唯一真实表示漏项。

### Wallet V-1：真实 guard 归一化缺口

旧 Solidity 中 `if (...) throw;` 的单行分支没有被识别为阻断式 guard。源码片段在 IR 中仍可见，但 `enforcement` 未归一化为 `reverting_guard`，合法一次性初始化边界无法程序化成立。

### TraitForge M-08：Oracle 表达偏差

源码和 IR 表达的是 owner 与当前主体相等才继续，冻结 Oracle 却按相反方向的字面条件查找。这里不是生产 IR 丢证据，而是评分要求写错等式方向。

### Maia H-02：评分器唯一性假设过强

同一源码 frame 因继承/编译上下文出现两个语义等价实例。IR 两份证据均完整，评分器却要求“恰好一个 frame”，因此合法 endpoint 绑定被判失败。后继应显式表示 frame equivalence，而不是随意删除重复实例。

## 规模、稳定性与边界

四个 development 项目产生 656 个 frame、3,763 条 record 和 644 条 CHECK；14 个 validation 项目产生 2,285 个 frame、15,144 条 record 和 2,500 条 CHECK。所有 validation JSON、文本渲染及索引在第二遍 check 中逐字节一致。

生产编码器不含案例名称分支或漏洞类别字段，也没有为 arbitrary calldata、selector、delegatecall payload 等设计专用字段。输入不包含 fixed、报告、GT、预分类或评估 Oracle；模型预算和实际调用均为 0。

## 后继决策

v3 保持不可变。实验 44 只把上述真实缺口提升为通用 storage-alias WRITE 与 inline legacy terminator 规则，并把两个评分问题改为一般的等式事实匹配与 frame equivalence 查询。修复后的旧集合只能算 seen regression；是否具有泛化性必须由另一组未见 finding 验证。
