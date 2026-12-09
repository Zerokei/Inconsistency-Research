# 实验 106 · 初始化 Task Builder 的依赖与权限使用证据

在实验 99/103 的 registry 213 冻结队列上，116 个候选入口仍对应相同的 119 份任务。新版组装器从每份任务的入口声明出发，共为 40 份任务增加了实质源码证据，其中 2 份取得跨文件依赖实现，39 份取得状态写入及调用者条件，两组有 1 份重合。逐一核对后，指定的 5 个机制均取得此前缺失的证据，投影到 7 条 finding。三个 Vader 登记共用一份任务。该结果度量证据交付，模型调用次数为零。[输入与版本](manifest.json) · [完整可交付任务包](inputs.json)

## 案例源码补充

registry 217 在 GYM 与 Unlock 案例下各登记了一份仅含 Solidity 编译源码和来源元数据的依赖附件。GYM 使用 Sourcify 的标准输入（14 个单元，solc 0.8.12）。Unlock 使用实验 11 已归档的编译输入（17 个单元，solc 0.8.2）及其 import remapping。两份归档的入口字节都与冻结候选的登记源码逐字节相同。Unlock 的第三方依赖以归档编译输入为版本依据。构建时校验各源文件哈希并以单次多文件编译解析声明引用，依赖只提供上下文。Taint 收到的新增字段仅含源码、位置及静态关联。[GYM 编译附件](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/description/assets/compiler-context/initialization-r1.json.gz) · [Unlock 编译附件](../../datasets/test_cases/unlock-m8/description/assets/compiler-context/initialization-r1.json.gz)

## 取证规则与边界

- 从原候选入口解析内部调用、显式基类调用、库调用和修饰器，附上这些路径涉及的外部文件中的函数体。已有证据包作为基础保留。
- 对入口及可解析辅助函数中的直接状态变量赋值，按声明查找读取同一变量、且引用调用者的条件。保存声明与写入位置、条件及所在函数体。若条件位于修饰器，附上直接使用该修饰器的函数体。变量、函数和项目名称均不参与优先级判定。
- 有编译器声明引用时按其绑定。仅有语法树时，限制在同一合约声明内，排除被局部变量或参数遮蔽的名称，只关联可唯一识别的本地声明。标注解析方式；同一条件中出现变量和 caller 只构成复核线索。复杂别名、动态派发、经多层辅助函数封装的状态读取等仍可能缺证。

## 五项定向复核

| 机制 | 新包提供的具体证据 |
|---|---|
| 015 GYM | 首次设置修饰器及其内部状态检查，沿 Ownable 初始化到以当前调用者写入 owner，含继承的 sender 实现。 |
| 132 Unlock | 首次初始化修饰器的完整实现，以及传入的 owner 参数写至存储的基类函数。 |
| 030 NGFSToken | 同一槽的首次写入、后续调用者比较，以及包含该比较和配置写入的函数体。 |
| 117 PoolTogether | 在 GT 对应的 PrizePool 源版本中，将首次 manager 赋值连到修饰器中的条件及两个使用入口 withdrawReserve、closeDraw。该源单元采用同声明语法解析。 |
| 134 Vader | 首次 POOLS 写入连到 onlyPOOLS，再连到 deploySynth 和 mintSynth。三个同源登记映射到同一输入。 |

核验还包括改名后的独立小合约，以及其他合约同名状态、局部参数遮蔽的负对照，两种解析模式均通过。使用实验 103 原首判和终审的请求构造函数离线核对，119 份任务中的扩展证据都完整进入序列化输入。缺证消除后模型是否确认根因、额外证据是否改变其他报警，有待实际裁决。

## 复算

在本目录执行以下只读核验。使用实验 75 依赖的本地 solc，设置 AUTHORITY_AST_CACHE 可复用哈希匹配的既有 AST 缓存。省略 --verify 的 build.cjs 会重建 inputs.json。

```sh
node --max-old-space-size=8192 build.cjs --verify
node verify.cjs
```
