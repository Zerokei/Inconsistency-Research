# 接续

实验已完成：

1. 18 个项目的 v4 IR、28 条人工 focus 与输入均可确定性重建；
2. 28/28 Oracle 关键帧覆盖，0 标签泄漏；
3. 28 个 Sink 与 26 个 Taint 回合全部成功，0 重试、0 工具事件；
4. 新增 finding 为 5/18 strict TP、17/18 Sink target、14/18 complete path；
5. 新增 controls 为 5 TN / 5 abstain / 0 FP；
6. 与实验48聚合为14/32 strict TP、10 TN / 9 abstain / 1 FP，总验收失败。

后继实验不得修改实验 42、47–49 的历史工件，也不得把人工 focus 表述为自动 Detector
recall。下一步应优先修正 authorization-decision sink 与 Taint 的主体绑定/跨入口比较协议，
再对冻结的 32 条做新版本回放；不要继续用同一 Prompt 扩样。
