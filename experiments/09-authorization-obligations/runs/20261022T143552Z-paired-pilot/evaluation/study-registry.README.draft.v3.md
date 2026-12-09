# 统一研究清单草稿 v3

本版只将 v2 的固定选择和 family 拆分绑定到最终 v7 输入，不改变目标命题或资格口径。主集保持 **45 个目标／40 个 family**：开发 12 个目标／10 个 family，验证 33 个目标／30 个 family；22 个真实配对、23 个仅 buggy。另有 2 个次级目标、11 个排除项。

主集共有 67 条案例 × 版本记录、66 个独立源码快照、65 份去重中性输入。连同次级集，入选共 71 条记录、68 份明确来源清单、67 份完整输入；最终跨开发／验证集的相同输入为 0。v7 的四条 Bancor／DODO 入选版本因已冻结的测试辅助角色资格而改变输入，另外 67 条入选版本的正文与 v6 相同。

输入绑定来源为 C4 `final-inputs-c4.v4.json` 与 DC `final-inputs-dc.v3.json`；源码构造器 SHA256 为 `b7372339a09f990200ffd782f67bb48a56ab632b38e0232c154ced04c0f36fe0`，角色资格清单 SHA256 为 `35d7d0d7e1067bf0da300df60f2062bacf25b7b8f928df862abee4d14ef0f030`。逐来源、角色资格文件、完整文本与 Stader 父来源／环境链均已核对。

所有旧清单、拆分、绑定和排除理由保留。构造成功不代表整个项目可编译、依赖语义完整，或 fixed 项目不存在其他漏洞。`final_requests` 仍为空，待根代理冻结阶段请求与最终模型配置。

清单 SHA256：`8b461b95bca0481727736eca3d0db62f00f211baf6b9a73c9673d90c2f2d1780`。同版本 selection、validation、integrity 记录与 `family-leakage-final-input-check.v2.json` 保存核对细节。

本轮清单整理、源码范围判断与核对均由 assistant 完成，未经过人类复核；没有调用检测模型、网络，或读取真实检测／验证输出。历史“人工”措辞的勘误见 `family-leakage-audit.errata.v1.md`。
