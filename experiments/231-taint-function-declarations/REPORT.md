# 实验 231 · 共用 Taint 的编译器函数声明

三个经济效果 Pattern 现在共用一个 Task Builder 步骤。在原有 observations 中加入 compiler_declarations，记录送审源码内每个可见函数的 kind、isConstructor 和 visibility。每条记录还带声明合约、签名、起止行和 UTF-8 字节区间；每个文件绑定源码 SHA-256 与实际编译器构建版本。入口由文件和起始字节唯一定位，内部 helper、继承声明和下游文件保留各自的身份。[共享实现](../_shared/src/detection/function_declarations.cjs) · [可直接交给终审的输入](inputs.json)

## 离线验证

registry_version 247。本轮重建实验 225 的 35 份请求、227 的 10 份请求，以及 230 的 #65 完整合约请求。总计 45 个家族入口、46 份证据包、25 份不同源码。用对应 solc 编译后，46 份均唯一匹配了目标入口，共记录 376 个不同的可见函数声明。20 个为真正的构造函数。所有包逐项移除新增字段后都恢复了对应的原请求输入。系统提示和授权命题继续沿用 225/227。模型请求数为零。

| Pattern | 证据包 | 可见的不同函数声明 |
|---|---:|---:|
| ③ 直接扣款 | 15 | 140 |
| ④ 代扣指令 | 20 | 147 |
| 权益增记 | 11（10 个入口，#65 有两种源码范围） | 91 |

函数声明按源码哈希、编译器和起始字节去重，家族之间有重叠。#65 的片段和完整合约均得到以下属性。

```json
{"declaring_contract":"EAI_TokenERC","signature":"EAI_TokenERC20(uint256,string,string)","start_line":33,"end_line":42,"kind":"function","isConstructor":false,"visibility":"public"}
```

在旧版 solc 上，构造函数身份来自编译器的 isConstructor；较新 AST 使用 kind。fallback、receive、自由函数及普通函数保留各自的种类。接口声明的可见性描述其声明；可见性本身不能证明函数体没有额外权限条件。测试用同一份 0.4.24 源码同时编译了真正的旧式构造函数和一个近似名称的普通函数，并核对 ABI。另检查了现代构造函数、四种可见性、重载、同一行的多个声明、UTF-8 字节偏移和 CRLF 行结束。缺少可验证 AST 或入口指向多个声明时，组包报告错误。[定向测试](declarations.test.cjs)

## 使用和复算

新的三类终审包使用 withFunctionDeclarations(packet, sources)。sources 以证据包文件标识索引源码视图和带完整编译器版本的声明表，声明表可直接从已有的类型化 SourceUnit 生成。声明内容在生成新任务 ID 之前加入。以前的回执仍对应原来的请求哈希，本轮尚未测量元数据对 #65 裁决和召回的影响。[组包入口](build.cjs) · [冻结清单](manifest.json)

在仓库根目录运行以下只读检查。第一条离线重新编译并逐字节核对全部 46 份输出；第二条核对 AST、ABI、片段绑定及历史输入的字段级差异。第三条展示 #65 完整合约实际交付给 Taint 的新版 JSON。

```sh
node experiments/231-taint-function-declarations/build.cjs verify
node --test experiments/231-taint-function-declarations/declarations.test.cjs
node experiments/231-taint-function-declarations/build.cjs packet e7d97930e4191656f265
```
