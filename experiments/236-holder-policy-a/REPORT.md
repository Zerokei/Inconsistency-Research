# 实验 236 · 先从代办权益变化中选择 A

**在 registry_version 249 的两个开发项目里，扩展分支从全部 30 个可修改状态的公开入口独立选出 3 个 A，正好是 Ethena 的 withdraw、redeem 和 LensHandles 的 approve。** 加上 V1 原有的 3 个候选，总共保留 6 个 A。旧分支的完整候选及证据与实验 235 对应的冻结数据逐项一致。[逐入口清单与证据](results/inventory.json) · [计数和对照](results/scores.json)

| 项目 | 扫描入口 | V1 的 A | 新分支的 A | 取并集 |
|---|---:|---:|---|---:|
| Ethena | 20 | 0 | withdraw、redeem | 2 |
| LensHandles | 10 | 3 | approve | 4 |
| 合计 | 30 | 3 | 3 | 6 |

Lens 的旧 3 项为 burn、DANGER__disableTokenGuardian 和 enableTokenGuardian。两个分支在本次开发集上没有重合。对新分支以入口计，3/3 个预定目标入选，另外 27 个入口中新增候选为 0。三个入口对应两个已知根因。本轮止于候选 A，B 的适用性及终审覆盖待验证。

## A 如何独立入选

1. 从叶子合约的全部可写入口出发，用编译器声明及运行时继承顺序展开同一合约内的调用、super、modifier 和 hook。用公开 getter 返回的实际 storage 确认余额或 NFT 授权记录。
2. 从写入回溯持有人 H。余额分支要求扣减 H 的同一记录，并在代办路径上识别 allowance(H, caller) 的额度检查。NFT 分支要求给非零对象授予 tokenId 的权限，并识别按同一 tokenId 取得的 owner 和获准 operator。分别保留代办依据、写入及调用链。
3. 从拒绝分支或 require 提取检查。受识别的政策谓词应通过地址参数读取持久状态。按编译器声明和其余策略参数区分不同政策，在代办和新增授权的条件下检查实际受约束的主体。遇到仍可能约束 H 的同一谓词时暂缓。由此得到的候选只表达一个待与参照入口核对的具体政策问题。

| A | 代办和权益证据 | 识别到的政策差异 |
|---|---|---|
| Ethena.withdraw / redeem | 在 caller 与 owner 可分离的路径中，额度校验与 _burn 最终扣减的余额都对应 owner。 | 提款守卫的完全限制角色检查查询 caller 和 receiver。销毁时，转出 hook 检查 from 的条件要求 to 非零，在这条路径上 to 为零。 |
| LensHandles.approve | 父类允许通过 isApprovedForAll(owner, caller) 代办。owner 来自 ownerOf(tokenId)，写入的是同一 tokenId 的授权槽。 | 在 to 非零的新增授权分支，Guardian 守卫查询 caller。候选保存了 tokenId、持有人来源及非零分支条件。 |

## 对照与范围

Ethena 登记为 verified 的真实修复版共有 29 个源码文件，两个目标入口都成功解析。对 owner 补上相同角色检查后，新分支选出 0 个 A。Lens 另做两个内存对照，分别将同一入口限制为仅撤权，以及给新增授权补上 ownerOf(tokenId) 的 Guardian 检查。两者均保留该入口并产出 0 个新分支候选。后两者为合成对照。[修复版输出](results/ethena-fixed.json) · [对照输入哈希](results/scores.json)

这是针对两个已知项目开发的规则。当前额度证据覆盖显式额度比较，NFT 证据覆盖标准 ownerOf 和 isApprovedForAll。分支判断只化简已有身份绑定、零地址和有限布尔结构。外部调用及任意 view 方法的完整行为没有建模。边界或未展开的路径不足以给出一般的安全结论，两个开发案例也不足以估计全库新增送审量。

## 运行

在仓库根目录执行以下命令，可以从冻结源码重跑两个 A 分支和三个对照，并与结果文件逐字节核对。登记清单和源码 SHA-256 随[实验 manifest](manifest.json)保存。V1 的三个原候选保留完整记录，独立保存在各合约的 v1 字段，可供原 B 筛选器读取。

```sh
uv run --offline python experiments/236-holder-policy-a/run.py
```

统一的 A 筛选入口为 run.py --select-a，从标准输入读取中性源码单元数组。每项包含 path（如 u001）、unit（编译单元名）、text 及 target_scope。该入口仅执行两条 A 规则并合并结果。已知入口与固定版只在评估代码中使用。[两分支入口](run.py) · [持有人分支](select.cjs)
