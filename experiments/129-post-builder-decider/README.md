# 实验 129 · 在 TaskBuilder 之后接入 Perplexity Decider

当前入口为 `build(projectId, sources, options)`。实验 128 先完成静态筛选和组包，Decider 随后对每个首轮包作一次入口级判断，最后将原包交给 Taint。默认 `mode: 'shadow'` 会保留全队列，同时返回模型建议；选择 `mode: 'apply'` 才按保守规则调整队列。`live: true` 允许调用已配置的 OpenRouter Decisions 接口，默认回放已有回执，`receipts` 可指定回执目录。配置复核队列单独交付。[构建入口](build.cjs) · [Decider 阶段](stage.py)

## 冻结队列与判断规则

registry_version 235。实验 128 的 87 个首轮任务包括 40 个已知可排除入口、27 个有条件排除入口、9 个其他待核入口和 11 个开发 GT。每项输入包括 B 的函数签名、已收录 A 的生产调用点、带中性路径和行号的原始源码片段及证据不全标志。任务 ID、项目标签、GT 和人工判定不发给模型。冻结裁决题、模型版本、端点和请求编码沿用实验 118，避免把题目变化和组包位置混为同一个实验因素。[问题](../118-source-authorization-screening/decider-questions.json) · [请求哈希清单](cohort.json) · [实验协议](manifest.json)

`concern` 与 `insufficient` 继续送审。`compliant` 或 `out_of_scope` 可建议暂缓；只有 TaskBuilder 明确给出覆盖完整且未截断、回执身份及版本匹配时，才允许应用这个建议。覆盖标记只描述收录材料，无法保证实际部署配置正确。缺答、通信失败、未确认的派发、无效回执均保留。当前 47 包完整、40 包截断。40 个已知可排除目标中有 21 个包完整。因此只用当前材料和这项规则，最多能恢复其中 21 项。[按复核组统计](results.json)

## 这次实际得到的结果

共核对 87 份包和请求。3 份与实验 118 的有效回执逐字节匹配，其中两个开发 GT 选择继续审查，一个人工可排除入口被模型建议暂缓，但该包标记证据截断，应用规则后仍保留。**本次新取得的有效在线回执为 0，目前送 Taint 为 87 份。** 其余 84 份缺少有效回执。沙箱内首次连接失败，针对 OpenRouter 的联网升级被自动审批拦截，理由是尚缺向该外部端点发送本地源码片段的明确授权。仅有这三个历史实测答复，无法估计完整 87 项的误排率或额外削减率。未运行 Taint 推理。[逐项状态](decisions.json) · [交叉统计](results.json)

两种模式均对全部 87 份任务包做过本地回放。另从 Decent 项目的源码经实验 128 的静态 Detector 和 TaskBuilder 重新构建，核对了 6 个首轮入口的身份、顺序和回执。1 个 JavaScript 测试和 2 个 Python 测试覆盖分流、回执绑定、版本、截断与缺答。

## 复算

在仓库根目录，把实验 128 重建结果的 review 子目录赋给 `packet_dir`。以下均为只读验证。

```sh
node --test experiments/129-post-builder-decider/build.test.cjs
uv run --offline pytest -q experiments/129-post-builder-decider/stage_test.py
uv run --offline python experiments/129-post-builder-decider/freeze.py "$packet_dir" | diff - experiments/129-post-builder-decider/cohort.json
uv run --offline python experiments/129-post-builder-decider/stage.py "$packet_dir" --frozen | diff - experiments/129-post-builder-decider/decisions.json
uv run --offline python experiments/129-post-builder-decider/evaluate.py | diff - experiments/129-post-builder-decider/results.json
```

后续经授权的在线运行应新建回执目录，通过 `--frozen --live --receipts 新目录` 对同一清单提交请求。该命令允许重用已验证的 118 回执。新的运行应单独保存逐项结果和交叉统计。出现不可确定的已发送状态不自动重采样。[静态基线和任务包重建](../128-receiver-exclusion-proofs/README.md)
