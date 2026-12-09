# 根目录清理 · 2026-10-27

根目录正式业务目录仅保留 `datasets/`、`experiments/`、`misc/`；依赖配置、工作约定和隐藏的开发环境目录继续留在根目录。`datasets/` 只保留 `raw/`、`curated/` 和导航说明。

已移除 71 个旧路径链接，包括根目录的 `src`、`tests`、`docs`、`tools`、`sites`、`exa-results`、`related_papers`、`vulnerability-atlas`，以及旧数据集入口。链接目标中的源码、实验、数据和文献仍在正式位置；唯一实际导航文件 `docs/README.md` 已保存在 [originals/docs/README.md](originals/docs/README.md)。测试缓存转入 `misc/.cache/pytest/`。

[retired-paths.json](retired-paths.json) 保存移除前的路径映射。[原始文件快照](originals/)保存本轮路径适配前的文件；主迁移清单的 `retired_compatibility_links` 与 `compatibility_links` 分别记录已撤下和实验内部仍需保留的链接。

共享代码从 `experiments/_shared/src/` 加载。当前工具在读取时解析旧记录中的来源路径，不改写冻结输入、标签或已有网页。历史实验 05–08 的源码及核验器不修改，由统一入口在临时副本中创建旧路径并执行；实验 09 继续在独立临时副本中覆盖经哈希核对的历史工具原件。临时目录用完即移除，不在实际工作树中恢复旧入口。

在仓库根目录执行：

```sh
uv run --offline python experiments/_shared/verify.py
uv run --offline pytest -q
uv run --offline python misc/planning/reorganization-2026-10-27/verify_layout.py
uv run --offline python misc/planning/reorganization-2026-10-27/raw-curated/verify.py
```

统一核验可加 `--experiment 05` 等参数单独选择。以上操作不调用模型或发布网站。最终核验结果见 [validation.json](validation.json)。
