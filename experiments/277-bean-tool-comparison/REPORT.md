# Bean V-1 的单案补测

Registry 257 恢复 AzukiDAO / Bean V-1。一次签名领取成功后，同一笔权益已经兑现，合约仍允许再次付款。此次按一个独立根因计分。Bean 未指定 Detector 家族。登记源码是 Solidity 0.8.6 的单文件合约，检测输入只含合约源码或原流程从中生成的证据包。[源码](../../datasets/test_cases/dc-eth-0x8189afbe7b0e81dae735ef027cd31371b3974feb-01-report/buggy/MainContractFlattened.sol#L1863) · [清单、源码哈希与预算](manifest.json) · [结构化结果](results.json)

| 工具配置 | 问题入口有最终报警 | 命中 V-1 根因 | 判据和观测 |
|---|---|---|---|
| Scanner | 是 | **是** | E1 将 `address(this)` 识别为被扣账户。终审指出，签名约束领取人、金额和截止时间，但领取后只写入标记，原签名仍能再次触发库存扣款。记系统命中 1 次，E1 记家族外命中（Other_TP）。 |
| ACTaint | 是 | **是** | 预检识别 1 个含候选的合约。两次模型调用分别完成 Sink 和 Taint 判断；最终报告明确指出两个已领取标记只写不查，同一签名可重复获付。 |
| TRACE · GPT-4o | 否 | 否 | `claim` 进入 10 个静态候选。补全后的入口保留 `whenNotPaused` 和 `nonReentrant`，作者分类器在修饰器分支返回 `Secure`，10 个候选全部无报警。 |
| TRACE · Luna 原版 | 否 | 否，端到端解析失败 | 模型返回裸 JSON，作者的提取器要求 Markdown JSON 围栏。0 个候选进入静态阶段，工具没有对入口作安全判定。 |
| TRACE · Luna 裸 JSON 兼容 | 是 | 否，仅定位入口 | 复用原版同一份识别答复，11 个候选均完成分类。`claim` 是唯一报警。最终补全将原入口简化为对签名标记赋值，删除了验签与付款，只报出一般性的状态写入。 |

Scanner 使用选定的 E1 V1 静态筛选、带源码行号的 Task Builder、编译器声明和共同 Taint 终审。E3 V2 在 Bean 的 14 个公开可变入口中列出 4 个额度相关候选，未选中 `claim`。E1 的同根因回执足以确定系统对该案的命中；其余 10 个子 Detector 本次未逐一运行。ACTaint 使用原镜像、固定编译器和实验 11 的 Codex CLI 传输。最初预检因空编译参数的编码不同而在模型派发前退出，修正为原运行器的空列表后，预检和检测均完成。[E1 原始终审](scanner/receipts/a9ad1b105c9a24291a7c24591da8f0e12018b96d4697400fb885704d0002e369-taint.json) · [E3 候选](scanner/e3-static.json) · [ACTaint 原始报告](actaint/detect/output/result.json)

TRACE 使用实验 268 的作者提示、冻结源码版本和编译分类流程，兼容组沿用实验 269 的裸 JSON 处理。两个进入静态阶段的组共完成 21 次分类，均有编译产物和原生最终裁决。两组的 `claim` 使用同一原始函数片段，模型生成了不同的待分析实现，因此入口上的报警要回到登记源码核对根因。[GPT-4o 判定](gpt-4o/static/ccfec864877aedddc692eccb.json.gz) · [Luna 兼容组判定](luna-json/static/ccfec864877aedddc692eccb.json.gz) · [兼容组补全结果](luna-json/generated/ccfec864877aedddc692eccb.json.gz)

## 历史纯模型对照

实验 01 的 GPT-5.3-Codex、Claude Opus 4.7 和 GLM-5.1 都在原报告中指出领取标记未检查导致同一签名重复获付。三份历史严格评估均为 1/1。这些是项目级输入上的已存报告，本次按 V-1 核对，未计入上述五组工具配置。[原实验口径](../01-baseline/README.md) · [严格评估索引及报告指纹](results.json)

## 核验和复用

从仓库根目录运行 `uv run --offline python experiments/277-bean-tool-comparison/verify.py`。核验会核对冻结源码、参考、原工具实现、候选、请求、回执和本案裁决，不发送模型请求。单案结果单列，主表的 registry 256 分母和各 Detector 的预设目标集保持冻结。该案在测前已经过源码复核。

需要恢复运行环境时，TRACE 上游提交、代码哈希和实验 268 的默认缓存路径见清单。临时目录丢失时，从该提交恢复 `src/` 到 `/private/tmp/trace179-upstream/src`，用 Python 3.10.18 和上游 requirements.txt 安装静态依赖，按实验 268 恢复已校验的 solc。三个组由 `TRACE_ARM` 选择，两个原生组先运行 `trace_case.py identify`，兼容组再复用已保存的 Luna 答复。需要下游判定的组依次运行 `generate`、`classify`，分类使用上述独立虚拟环境。ACTaint 的 `actaint_case.py detect` 沿用实验 11 的原镜像和限额。Scanner 的 `scanner_case.py` 组包，`scanner_case.py submit` 通过共享入口核对请求哈希并复用回执。这些入口和离线核验分开。
