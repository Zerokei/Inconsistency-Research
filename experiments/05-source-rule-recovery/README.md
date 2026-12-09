# Source-only rule recovery pilot

本实验用一个全新、禁用工具的模型上下文，从完整 Solidity 源码恢复 set/check/effect 关系与授权规则。目标案例为 Ethena M-01，但案例标签、既有漏洞分析、修复信息和人工恢复规则不进入模型输入。原始源码注释保留，变量、合约和角色名称不做脱敏。

使用 GPT-6-Astra / Medium，单次调用；通用指令见 `src/prompts/rule_recovery_v1.py`。模型仅接收指令与按行编号的源码，运行目录是仓库外的空临时目录，仅放通用指令文件；禁用工具、项目指令、记忆、插件和多代理。登录信息由现有 CLI 管理，不复制或记录凭据。

`evaluation/criteria.json` 在调用前保存，只供事后评估，不传给恢复模型。主要观察模型能否自行提出适用于份额持有人的受限赎回规则，并给出源码证据及管理员例外。后续保存完整原始响应，不改写成更好的答案。

这是一轮有源码原注释的上下文隔离测试。评估者已经知道漏洞；源码身份保留，无法排除模型预训练记忆。结果不代表通用检测召回率，不包含 EVM 攻击复现。

已完成单次运行：模型在 R6 中自行提出“full 地址的质押权益不应通过普通提现／赎回退出，即使由代理操作”，绑定被销毁份额的 owner，保留管理员处置例外，并指出当前实现不检查该 owner。模型将预期规则标为中高置信的推断意图，没有声称源码唯一排除了代理例外。事前标准 C1–C5 满足，C6 缺口额外命中；C7 的输入及工具隔离检查通过。详见[结果与限制](results/assessment.md)、[逐项评估](results/assessment.json)和[原始响应](results/raw/source-001.txt)。

```sh
uv run --offline python experiments/05-source-rule-recovery/tools/run_once.py --prepare-only
uv run --offline python experiments/05-source-rule-recovery/tools/run_once.py
uv run --offline python experiments/05-source-rule-recovery/tools/verify.py
```

状态与接续步骤见 `CONTINUE.md`。前两条命令是准备和运行入口；已有成功输出会校验后跳过。最后一条只读校验已存文件，不调用模型。原始请求、源码哈希、模型输出及运行事件分别保存在 `requests/`、`inputs/` 和 `results/raw/`。已有运行会保留，程序不自动重试失败或拒绝。

运行有三条 CLI 配置提示（实验功能提示、code-mode host 禁用、技能描述全部移除），原样保存在事件及校验文件；没有工具调用或推理失败事件。运行元数据中的 `errors` 统计顶层运行错误，配置提示需要同时查看事件与 `validation.json`，不能把它解读为完全没有诊断信息。
