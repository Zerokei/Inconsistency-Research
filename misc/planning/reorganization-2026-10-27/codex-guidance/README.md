# Codex 开发说明与技能整理

项目开发统一使用 Codex：根 `AGENTS.md` 保存跨任务约定，`CONTINUE.md` 只记录当前研究状态；实验与数据规则放在各目录的 `AGENTS.md`。普通说明改动按需检查，不要求每次接续都运行全部历史实验核验。

项目技能只在 `.agents/skills/` 维护。两份漏洞报告技能保留原名称，入口只包含任务选择、证据判断和写入边界，报告模板放在各自的 `references/` 中按需读取。开发说明与实验模型提示词分开维护，历史实验输入不改写。

根 `CLAUDE.md` 和 `.claude/skills/` 镜像已移除；原件保存在 [originals/](originals/)，不再参与当前技能发现。迁移清单将其登记为已归档开发配置，不把它们注册为临时旧布局链接。

新技能优先从 curated 清单精确选案并核对源码哈希，保留分类、疑难和剔除状态；旧 raw 标签只是来源记录。没有源码、身份有歧义或证据与已有分类不符时，分别说明限制和分歧，不强迫访问控制结论，也不自动更新分类库。

核验包括技能 frontmatter、资源链接、独立行为审阅、临时布局的定向测试，以及迁移前文件的完整性清单；结果见 [validation.json](validation.json)。本轮不调用模型、不生成真实漏洞报告、不修改数据或发布网站。

目录与加载方式参考 OpenAI 官方的 [AGENTS.md 分层说明](https://learn.chatgpt.com/docs/agent-configuration/agents-md)和[项目技能约定](https://learn.chatgpt.com/docs/build-skills)。
