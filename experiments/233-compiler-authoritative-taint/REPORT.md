# 实验 233 · 编译器声明优先的共用 Taint 提示

**#65 从错误排除（refuted，FN）变为确认（confirmed，TP）。** 新回执正确识别普通 public 入口，指出外层调用者可以指定 initialSupply，重设 totalSupply 并覆盖自己的余额。引用的第 33、37、38、39 行均可见，入口与登记的可重复初始分配根因吻合。[逐项裁决](result.json) · [原始回执](receipts/8402337af87a79dca913.json)

两组均使用 registry_version 247。实验 232 的完整输入、编号源码、编译器声明、问题、授权命题与本轮输入逐字节相同。沿用 gpt-6-luna、high、4000 输出 token、同一输出格式、无工具、单次请求。系统提示仅在末尾增加以下通用段落。[完整提示词](prompt.txt) · [配对清单](manifest.json)

> 判断当前入口的函数类型和可见性时，用 observations.compiler_declarations.entry 的 file 和 start_byte 定位对应的编译器声明，以该声明的 kind、isConstructor 和 visibility 为准。函数名和注释可作为意图线索；二者与声明冲突时，按编译器声明解释入口的调用语义。业务权限仍沿实际执行路径核对。

| 核对项 | 232 原提示 | 233 修改后 |
|---|---|---|
| 当前入口的解释 | 构造函数，把调用者认作部署者 | 普通 public 函数，由外层调用者发起 |
| 对权益归属的判断 | 创建者获配初始供应合法 | 调用者可自定供应与本次自授余额，入口未绑定相应授权 |
| 登记根因 | FN | TP |

新版段落只规定声明属性的来源和定位方式，不包含项目、入口、效果名称或预期标签。两轮各有一次观测，可确认本次恢复命中。其他目标与合法对照的效果、全家族召回和稳定性仍待验证。保留为共用模板的候选版本。

## 只读核验

在仓库根目录使用下列命令核验基线、新请求哈希、证据包一致性、来源行号和保存的裁决。

```sh
uv run --offline python experiments/233-compiler-authoritative-taint/retest.py verify
```
