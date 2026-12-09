# 冻结产物归档

2026-12-09 将早期实验的大型运行产物和数据维护历史压缩归档。归档前逐个核对文件 SHA-256、成员路径、权限位及符号链接目标。分卷保存在 Git 提交 `53ba615c0680d2be432350ac99e03313c76b7d4a`，工作区保留索引和校验清单。每个包和分卷的大小及指纹见 [manifest.json](manifest.json)。

| 包名 | 内容 |
|---|---|
| `actaint` | 实验 11 的 Judge 输入、运行和复核快照 |
| `candidate-views` | 实验 17–23 的事实、候选视图和回放产物 |
| `historical-scanner` | 实验 283、284、303 的运行报告和回执 |
| `dataset-history` | 数据集迁移事务、分类和 manifest 快照 |
| `additional-history` | 其余早期实验的大型派生产物与历史数据维护材料 |

## 查找和恢复

在仓库根目录设置归档路径和冻结提交，然后按原相对路径搜索。

```sh
archive=misc/archives/frozen-artifacts-2026-12-09
snapshot=53ba615c0680d2be432350ac99e03313c76b7d4a
zstd -dc "$archive/paths.tsv.zst" | rg -F 'experiments/20-automatic-candidate-generation/results/'
```

左列是包名，右列是原路径。下例将该组分卷导出到临时目录，核验 SHA-256 后恢复指定原目录。移除 `tar` 的路径参数可恢复整组。

```sh
set -o pipefail
group=candidate-views
(
  set -e -o pipefail
  staging=$(mktemp -d)
  trap 'rm -rf "$staging"' EXIT
  awk -v prefix="$group.tar.zst" 'index($2, prefix) == 1' \
    "$archive/SHA256SUMS" > "$staging/SHA256SUMS"
  test -s "$staging/SHA256SUMS"
  while read -r sha name; do
    git cat-file blob "$snapshot:$archive/$name" > "$staging/$name"
  done < "$staging/SHA256SUMS"
  (cd "$staging" && shasum -a 256 -c SHA256SUMS) >&2
  while read -r sha name; do
    cat "$staging/$name"
  done < "$staging/SHA256SUMS"
) | zstd -d -c -M256MB | tar -xkpf - \
  experiments/20-automatic-candidate-generation/results
```

## 实验 09

报告、清单和复算说明留在工作区。运行输入、回执和中间产物可以从同一提交恢复。复跑前在仓库根目录执行：

```sh
git archive "$snapshot" experiments/09-authorization-obligations/runs | tar -xkpf -
```
