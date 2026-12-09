# ⑥-B 整体赋值后的外部调用目标

以实验 184 的 133 个静态候选为基线。registry_version 237 的 99 个项目共生成 142 个本地候选，新增 9 个，保留原有 133 个入口及其读写证据。两个指定 GT 的公开初始化入口均恢复。模型请求为 0。[固定清单](manifest.json) · [逐入口差集](delta.json) · [本地输入](inputs.json.gz)

| 项目组 | 184 | 185 | 新增 | 退出 |
|---|---:|---:|---:|---:|
| 四个开发项目 | 4 | 12 | 8 | 0 |
| 其余 95 个项目 | 129 | 130 | 1 | 0 |
| 合计 | 133 | 142 | 9 | 0 |

## 两项 GT 的静态证据

| GT | 公开入口 | 写入及使用 |
|---|---|---|
| #19 StableCoinVault | initialize，4474 行 | 首次调用的第三个参数经合约类型转换进入数组字面量，4486 行整体赋给 vaults。同一实例的 4026 行调用 vaults[i].totalAssets()，4232 行调用 vaults[idx].deposit(...)。按整个数组关联，具体下标相等性留待审阅。[写入](../../datasets/test_cases/dc-bsc-0x1eabb7b90fac3b4143c551a02b41e741f7457efa-01-report/buggy/MainContractFlattened.sol#L4486) |
| #40 HPAY | MintableAutoCompundRelockBonus.initialize，3372 行 | 第一个配置参数经初始化 helper 在 2784 行复制到 configuration，3207 行以 configuration.rewardsToken 为 mint 调用目标。第二个配置参数还经 2969 行复制到 taxConfiguration，关联 hpayToken 的调用。两个字段属于同一问题入口。[业务调用](../../datasets/test_cases/dc-bsc-0xe9bc03ef08e991a99f1bd095a8590499931dcc30-01-report/buggy/MainContractFlattened.sol#L3207) |

额外七项均为 HPAY 继承的 public onlyInitializing 初始化子步骤，只有初始化进行期间才能执行。按公开入口身份分别入队；本次没有据此新增独立 GT。此前八个可评首次配置漏报中，184 已恢复 #50、#67、#113、#136，合计恢复 6/8；#88 的汇编槽与 #122 的函数变量分派仍未恢复。指标仅描述静态候选，未作 E2E 裁决。

## 规则与边界

沿用 184 的编译器外部调用类型、写入来源、存储实例及入口去重方式。整体结构体复制按声明路径投影到地址成员，以外调实际使用的成员为证据。整体地址数组复制或含调用者地址的数组字面量写入，可与同一数组的任一元素调用配对；数组的外层业务键仍需相容。地址不可追溯到调用者的写入跳过。单元素赋值保留原有下标匹配。粗粒度配对可能把混有固定和可控地址的数组送审，静态结果不保证实际被调用的元素就是那个可控地址。写结构体构造表达式内的逐成员来源、汇编、动态分派未作普遍扩展。[检测器](detector.cjs) · [证据与入口](inventory.json)

## 核验

全量输入与实验 183 相同，161 份源码逐文件校验 SHA 并比较前端状态，含 115 份类型化源码、39 份编译缺项和 7 份仅依赖文件。以下命令在仓库根目录执行，全程离线。

```sh
node --test experiments/185-aggregate-address-writes/test.cjs
node experiments/185-aggregate-address-writes/check.cjs
uv run --offline python experiments/185-aggregate-address-writes/run.py verify
```

回归检查覆盖可控与固定数组元素、数组参数、不同数组、不同固定索引、受控结构体经 helper 传递和来自已有存储的结构体。GT 及历史结果仅用于筛选后的核验。
