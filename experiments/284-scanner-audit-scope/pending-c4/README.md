# 待复核 Code4rena 原审输入

本目录覆盖 registry_version 405 待复核区的 124 个 Code4rena 案例和 45 个固定源码版本。案例身份来自[实验 281 的待复核快照](../../281-scanner-source-readiness/pending-r405.json.gz)，版本映射来自[实验 282 的历史源码回执](../../282-scanner-source-intake/c4-result.json)。生产路径取自相应提交的 `scope.txt`。Rubicon 使用当期 README 的 Scope 表，Olas 从同一比赛 README 和三个 Git 子模块的提交展开 40 个文件。Union 依据官方审计报告指向的整个比赛仓库，收录固定版本 `contracts/` 中的生产 Solidity 文件。Olas 四案与该次审计的三个源码仓库均关联。[Union 原审范围](https://code4rena.com/reports/2021-10-union#scope)

[index.json](index.json) 列出可交给 Scanner 的任务和剩余缺口。每个任务的生产路径、构建参数、依赖闭包及源码字节指纹独立保存。配置分组覆盖原审全部 Solidity 路径，多个构建之间的重复文件仅作导入依赖。Flare 另外编译原审清单中的单独 Solidity 0.6 导入文件。Cairo、Rust 等非 Solidity 路径留在原始范围记录中。输入验收直接调用固定编译器生成类型 AST，Scanner 检测由主实验运行。

42 个固定版本的 46 个构建通过类型 AST 验收，关联 115 案。其余 3 个固定版本的构建保留全部原审路径与可核实的源码，标为 `imports_complete: false`，供单列的降级扫描。Blackhole 6 案缺少原审 npm 包锁，Karak 2 案附带的编译产物对应较早版本，IQ AI 1 案仅有未固定的依赖和源码版本不同的部署记录。索引保留这 9 案的缺口。[历史依赖调查](../../282-scanner-source-intake/c4/version-evidence.json)

[辅助声明边界](scope-roles.json)记录 BakerFi、Chakra、NOYA 和 Virtuals 的测试声明，引用同一历史提交中用于证明其用途的源码或脚本。Scanner 配置按整文件哈希和行号将这些声明标为仅依赖。原始审计路径和 Solidity 字节全部保留。

`projects/<项目版本>/evidence.json` 记录范围文件的原始 Git blob 和 SHA-256，及逐构建的路径、配置、锁文件来源、编译结果与源码指纹。`original-scope` 保留原范围材料。每个构建的 `sources.tar.gz` 保存对应可取得的源码原字节，`project/` 用于本地扫描。具名导入来自固定 Git 对象或核过锁文件完整性的 npm 包。未在审计配置中固定编译器时，使用与源码 pragma 相容的本地版本并登记实际版本。Brix 沿用实验 282 记录的 solc 0.8.20 与 Shanghai 类型 AST 配置。

从仓库根目录离线执行。 `verify` 核对已发布构建的哈希、原审 Solidity 路径并集及 Scanner 实际读取的文件范围。 `restore` 先补出归档中缺失的本地项目文件，再做同样的核验。两项核验均使用保存的编译回执。

```sh
uv run --offline python experiments/284-scanner-audit-scope/pending-c4/prepare.py verify
uv run --offline python experiments/284-scanner-audit-scope/pending-c4/prepare.py restore
```

`build` 是重建入口，读取实验 282 的 Git 和 npm 缓存，可以用 `--git` 和 `--npm` 指定路径。历史 solc-js 按[实验 282 的恢复说明](../../282-scanner-source-intake/REPORT.md#复核与恢复)获取。重建时可用 `--match` 更新指定版本，既有其他版本的索引项仍保留。

在独立临时副本中，仅复制归档、范围和配置。从空的项目目录状态恢复了 49 个构建，再次核对全部文件与配置哈希，两个步骤均通过。
