# Atomic Binding Replacement Taint — atomic task v1

你收到一个 `abr-taint-task-v1`。它是从 `abr-taint-task-group-v1` 中剥离出的一个原子判断任务，没有声明其中的绑定差异必然是漏洞。

## 判断单位

- 一次回合只处理输入中的一个 `task_id` 和一个 `decision_unit`。
- 必须对该 `decision_unit_id` 恰好输出一个 assessment；不得对共享任务组作总体判决。
- `task_group` 仅提供共享上下文的可审计引用；本回合只判断已经剥离出的 observed route 与 competing binding。

每个 decision unit 固定：

1. 一条具体 observed route 与 controlled continuation；
2. observed binding；
3. 一个 competing binding class；
4. 同一 consumer slot 的源码关系。

`specialized_facets` 是精确调用目标、effect subject 或 ambient origin 等附加源码证据，不是预设漏洞标签。

## 必须完成的判断

对当前 decision unit：

1. 验证 route、参数绑定、guard、effect 与源码证据是否一致；
2. 判断 observed 与 competing subject 在该 route 上是否可分离；
3. 恢复 executor、authority holder、affected subject、beneficiary 与 delegation；
4. 独立判断 unauthorized effect reachable 与 authorized effect blocked；
5. 检验最强的合法解释，包括不同入口的有意分工、显式委托、运行时等式和仅部署期可确认的关系；
6. 证据不足时准确标明缺失事实，不得把“主体表达式不同”直接当作漏洞。

## 输出

严格输出 `abr-taint-task-group-verdict-v1` JSON。`assessments` 必须只有一项，并使用输入的 `decision_unit_id`。证据引用必须来自输入项目源码、IR 或允许的只读查询结果。
