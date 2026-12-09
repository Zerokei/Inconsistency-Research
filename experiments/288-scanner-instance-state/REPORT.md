# Scanner 0.3.4 的实例状态验收

在 registry 405 的 9 个案例目录验证 10 个场景。17 次地址查询中，**12 次恢复了冻结材料已经支持的关系，4 次保留未知，另 1 次只在明确构造的 GYM 场景中成立**。用同一条 GYM 查询区分出了“有历史依据的状态”和“局部部署假设”。本轮验证地址解析、证据传递和旧请求兼容性，没有重新评判 GT。[逐项输入及输出](results.json) · [验收清单](manifest.json)

| 案例 | 已有依据的读取 | 保留未知或场景限定 |
| --- | --- | --- |
| Vader H-14 | 原测试配置的 Router.POOLS 指向登记的 Pools | 只对该借贷测试配置有效 |
| TraitForge H-06、M-08、M-17 | 三案分别恢复 4、1、1 条登记关系，包括两个不同实例上继承的 _owner | 绑定只代表登记的部署阶段，同名字段按实例读取 |
| Wildcat H-03 | 标准 Market 的 immutable controller 指向创建它的 Controller | 未提供真实部署地址 |
| Phoenix Finance | 归档的区块末快照把代理第 14 槽解码为登记的路由库。模拟代理、池实现和库分别有独立的本地身份 | 同名字段读池实现自己的 storage 返回 unknown |
| Carrot | token.pool 指向身份已知、原始实现不完整的 Pool | Pool.owner 保留 unknown。没有引入局部重建实现或执行结果 |
| Yield M-07 | 导入已有 fixture，得到 Router 的 immutable factory 和指定资产对的查询结果。按登记的 salt、工厂地址、init-code 哈希复核了 CREATE2 结果 | 交换资产参数后返回 unknown |
| GYM Network | 在历史配置下识别 Bank 代理使用的代码，源码声明 singlePoolAddress 有效 | 指定事发阶段的字段无读数，返回 unknown。另用显式本地假设关联 GymSinglePool，查询返回其源码身份；该结果只计模拟对照 |

## 范围与输入

本地状态由场景、阶段、实例、带指纹的源码和证据组成。每份归档实例图直接提供带声明位置的边。历史槽快照按已登记的链、时点、槽字及字段偏移读取。普通部署脚本和人工声明的配置由录入者解释，Scanner 校验文件身份与声明。不可用代码可保留为 opaque 身份。整个验收不读取 GT 来生成查询答案，不执行部署或交易，不发模型请求。

`validate.py` 在临时目录从固定 JSON 或内容寻址对象恢复资料，通过独立版的公开 `scanner state` 命令逐项读取。GYM 的 Bank 源码与 Pool 源码可分别给出；模拟对照仅给 Bank 生产资格，Pool 保留依赖身份。两个场景均沿用编译器 0.8.12。历史对照从仓库根目录复核：

```sh
uv run --offline python experiments/288-scanner-instance-state/validate.py
```

以下命令在新目录生成可复查的 GYM 条件配置。项目、场景、查询文件、编译设置都在指定目录中。可打开 state.json 查看是哪条 local_fixture 使字段得到了值。

```sh
uv run --offline python experiments/288-scanner-instance-state/validate.py --export-gym /tmp/gym-state-demo
cd Scanner
uv run --offline python -m scanner state /tmp/gym-state-demo/project \
  --instance-state /tmp/gym-state-demo/state.json --queries /tmp/gym-state-demo/queries.json \
  --config /tmp/gym-state-demo/build.json --solc-js /tmp/gym-state-demo/solc.cjs
```

## 扫描入口与兼容性

独立测试从公开扫描入口运行本地示例，并检查匹配的 A1 静态候选。实例事实在 Decider 的 state 和 Taint 的实际请求正文中一致。传输被本地测试记录器替换。没有配置时沿用原任务；提供配置时，缓存身份随实际交付的证据改变。在同一示例打开 12 个 Detector，两组的逐家族候选数相同。其他回归包含阶段隔离、继承字段、普通 storage 与 immutable 的代理语义、零地址、动态查询参数、冲突配置、错误哈希、伪造槽值和错时点快照。[可运行的入口测试](../../Scanner/tests/test_instance_state.py)

历史 C1 的 Yield fixture 另经原公开 CLI 冻结回放核对，终审请求 SHA-256 为 `327d9e013004680d58ffc5ed6c8413ef82e3664f62bbec0d469befd3bd8337ca`，15 个引用均可定位。这是旧请求的兼容性验证。新接口尚无漏报恢复数、Precision 或 Recall 的实测结果。[旧 fixture 验收](../../Scanner/validation/fixture.py)

第一版按已生成入口中可解析的声明提供状态。已知静态实参才匹配 getter；动态实参保留未知。当前没有自动解析任意部署脚本、远程 RPC 取数或为零候选的 Detector 增建候选。本地场景可与历史物理快照共用读取接口，结论保留各自的适用条件。
