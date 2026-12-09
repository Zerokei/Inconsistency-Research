# 冻结产物归档

2026-12-09 将早期实验的大型运行产物和数据维护历史压缩存入本目录。归档前逐个核对文件 SHA-256、成员路径、权限位及符号链接目标。每个包和分卷的大小及指纹见 [manifest.json](manifest.json)。原研究清单和历史裁决保持原字节。

| 包名 | 内容 |
|---|---|
| `actaint` | 实验 11 的 Judge 输入、运行和复核快照 |
| `candidate-views` | 实验 17–23 的事实、候选视图和回放产物 |
| `historical-scanner` | 实验 283、284、303 的运行报告和回执 |
| `dataset-history` | 数据集迁移事务、分类和 manifest 快照 |
| `additional-history` | 其余早期实验的大型派生产物与历史数据维护材料 |

## 查找和恢复

在仓库根目录设置归档路径并校验分卷，然后按原相对路径搜索。

```sh
archive=misc/archives/frozen-artifacts-2026-12-09
(cd "$archive" && shasum -a 256 -c SHA256SUMS)
zstd -dc "$archive/paths.tsv.zst" | rg -F 'experiments/20-automatic-candidate-generation/results/'
```

左列是包名，右列是原路径。按下例恢复其中一个原目录。移除最后的路径参数可解出该包的全部成员。`tar -k` 保留同路径的现有文件。

```sh
set -o pipefail
group=candidate-views
if [ -f "$archive/$group.tar.zst" ]; then
  cat "$archive/$group.tar.zst"
else
  cat "$archive/$group.tar.zst.part-"*
fi | zstd -d -c -M256MB | tar -xkpf - \
  experiments/20-automatic-candidate-generation/results
```

历史实验复跑时，按其冻结清单恢复所需目录。Scanner、正式数据集、实验 01–09、最新研发实验及成绩页所需的已知路径直接留在工作区。
