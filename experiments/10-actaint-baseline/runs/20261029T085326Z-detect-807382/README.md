# 单 case 实跑结果

`ACTaint + GPT-6 Luna High + Codex harness` 已对固定 case `dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report` 完成检测。源码为完整登记的 `MainContractFlattened.sol`，Solidity 0.4.24；模型只收到源码、上游静态候选和上游提示词内容。

## 检测结果

上游 SinkAgent 识别 `owned()` 对 `owner` 的无权限写入，TaintAgent 报告 `msg.sender → owner`：任何调用者都能通过公开的 `owned()` 覆盖管理身份。对照源码 L19–21、L23–26 及检测结束后读取的参考说明，根因匹配。合法 constructor 已完成也不影响该入口后续被反复调用。

原始报告见 [output/result.json](output/result.json)，两阶段原始 CLI 最终回答在 `output/calls/0001.cli-final.txt` 和 `0002.cli-final.txt`。人工复核独立保存在 `../../evaluation/reviews/20261029T085326Z-detect-807382.json`，没有回写分类库。Taint 文本漏写了提示词要求的 `Description:` 字段，但根因和函数明确；原版 TaintAgent 不做该字段的结构化校验，输出保持原样。

本次两个阶段共 2 个 CLI 任务、2 个完成的 turn；CLI 报告输入 12,549 tokens、输出 402 tokens，合计 12,951。实际检测约 23.4 秒。这是单 case 流程验证，不是总体召回率、精确率或链上攻击复现。

## harness 与原论文的差别

- 请求模型别名为 `gpt-6-luna`，High，CLI 0.165.0，使用已登录 ChatGPT 的订阅通道；没有外部 API key 或 API 计费调用。
- 保留 ACTaint 原始检测主程序、静态筛选、Sink/Taint 顺序和提示词内容。系统内容通过 `model_instructions_file` 替换 Codex 内置指令；原 user 内容与原 assistant 格式指令合并成一次 CLI 用户输入，消息角色结构发生变化。
- 每阶段独立临时目录、独立临时会话；忽略用户配置，关闭额外 AGENTS 内容、技能说明、shell、插件、浏览器、子代理等能力。实际事件只有模型回答与已知的工具禁用启动提示，未观察到工具调用。
- temperature、top_p 没有通过 CLI 应用；服务端上下文、实际模型快照和内部 HTTP 重试不可完全观测。即使没有工具调用，也不能等同于同模型的裸 API 请求。
- 因此本结果应称为 `ACTaint + Luna + Codex harness`，不能当作原论文 GPT-4o 基线的直接复现。

每次实际 CLI 输入、系统内容、完整事件、最终回答、CLI 参数和 usage 均保存在 `output/calls/`。`.request.json` 是上游消息与参数；`.response.json` 是为原 OpenAI SDK 兼容接口生成的 CLI 回答封装，并非服务端原始 API 响应。模型字段来自请求别名，不声称识别出服务端快照。

## 预算与先前失败

此前 `20261029T085130Z-detect-bcf649` 已完成 1 次 Sink 推理，但适配器误将模型 turn 开始前的“Code Mode host 已禁用”能力提示视为失败，未进入 Taint。修正只接受这一明确的启动提示，真实工具活动和推理失败仍拒绝；原记录保留。

用户授权总上限为 4 个 CLI 任务。首轮 1 个，加本轮 2 个，共 3 个、3 个完成的模型 turn；包括失败尝试的 CLI token 总数为 19,667。内部 HTTP 尝试次数不可观测，不用 CLI 任务数冒充精确网络请求数，也不把 token 数换算为订阅费用或周额度百分比。
