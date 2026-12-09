# 全量候选送审

沿用实验 203 的 registry_version 247 固定快照和输入范围。恢复所有非零批次的源码输出，核对原回执哈希。对每个 A、B 和具体谓词建一个复核项，保留名次供对照，按完整队列送审。人工核对谓词作用对象、A 的等价检查、不同操作阶段与原始 finding。分别记录已登记问题、源码反证与证据不足，按入口与 GT 去重。本次无模型调用，未将人工复核当作自动终审。[输入清单](../203-guarded-write-pair-volume/manifest.json) · [家族记录](../../misc/planning/detector-families.md)
