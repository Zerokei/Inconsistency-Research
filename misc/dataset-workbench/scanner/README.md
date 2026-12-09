# Scanner 检测结果

[本地成绩总览](../../../experiments/RESULTS.md)和本地生成的成绩页展示当前工具对比及 11 个 Scanner Detector 的成绩。点击网页行名可展开逐根因明细。线上版本以发布回执为准。[Scanner 私有站点](https://scanner-detector-progress.chritch.chatgpt.site/) · [研究汇报](https://scanner-detector-progress.chritch.chatgpt.site/presentation.html) · [发布回执](publication.json)

新扫描从数据集入口读取当前清单及其 SHA-256。成绩页按实验分别固定清单、结果文件及两者的 SHA-256，并核对版本和逐根因身份。实验 306、316 的成绩均使用 registry_version 412 修订 2。[数据集入口](../../../datasets/cohorts/current.json) · [成绩配置](../coverage-versions.json) · [全系统成绩的离线复算](../../../experiments/316-scanner-0310-system-rescore/REPORT.md)

从仓库根目录运行：

```sh
uv run --offline python experiments/316-scanner-0310-system-rescore/rescore.py
uv run --offline python misc/dataset-workbench/scanner/build.py --summary
uv run --offline python misc/dataset-workbench/scanner/build.py misc/dataset-workbench/scanner/dist
uv run --offline pytest -q misc/dataset-workbench/tests/test_scanner_site.py
```

第一条只读复算冻结成绩。第二条生成 `experiments/RESULTS.md`。第三条生成可直接打开的 `dist/index.html`，也可将输出目录指定为 Sites checkout 的 `dist`。原结果页书签会定位到相应表格或明细。

开发里程碑使用 `checkpoint.py` 更新本地 `progress.json`。发布时沿用私有 Site `appgprj_6b0572836bcc819196af79088fc3addd`，按 Sites source workflow 同步并核对[部署回执](publication.json)。
