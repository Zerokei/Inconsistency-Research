# 实验 39 · 从登记源码梳理角色与状态

2026-11-14。每案单独一次 gpt-6-luna / high 会话，只给维护者架构梳理提示，以及按登记顺序拼接的原始 Solidity（保留注释、依赖和源码标识；文件头仅为 Source 1 等）。无标签、报告、GT、仓库路径和工具调用。两个 turn 均完成，各有一条禁用 code-mode 的环境提示。A 有一次启动前本地权限失败，无模型回合。两案都是已知开发样本，未排除模型既有记忆。报告只复核与本题有关的关系，不为完整架构清单逐句背书。

|样本|登记源码文件|模型输入 token|其中缓存|输出 token|其中推理|静态状态记录|模型原文按变量名命中的记录|
|---|---:|---:|---:|---:|---:|---:|---:|
|Curves|1|21,528|3,456|2,670|1,128|29|19|
|PoolTogether|3|120,646|3,456|3,144|516|196|41|

输入含运行框架。缓存计入输入，推理计入输出。总输入 142,174、输出 5,814，共 147,988。没有计算货币价格。静态基线使用实验 22 冻结函数、状态变量、reader/writer 索引，不调用模型。通用后处理按模型全文中的完整变量名连接同项目索引，保留所有同名项；这些是记录数，不是精确率或关键变量召回率。后处理是可定位性检查，不是冻结 detector 的盲测。

- Curves：静态已给出 curves 的唯一写函数 setCurves 和两个读取函数 balanceOf、totalSupply。模型明确选中 FeeSplitter.curves，解释底层持仓及扣除锁仓的流通量怎样参与持有人手续费记账，并与 Curves._transferFees、FeeSplitter.updateFeeCredit 和 addFees 联系起来。跨函数业务解释得到源码支持。模型未指出 setCurves；通用连接可补回它。输出中的同名修饰器实际行为差异有源码依据，本实验不把它算作目标发现。
- PoolTogether：静态变量 rngAuctionRelayer 的写入者为构造器，显式读取者为空。模型自行指出 rngComplete 本体没有对该配置的 caller 检查，并把 encodeCalldata、relay、rngComplete、closeDraw 关联到正常的结算数据流。被配置 relayer 的意图已经写在 NatSpec 中；增量在于选出它并和接收端实际行为、跨文件正常提交路径联系起来。输出没有引用具体的构造器赋值，连接能补回。drawManager 是另一段调用的授权条件，模型将实际部署绑定正确保留为推断。非关键引用有误：AddressRemapper 的 import 在 Source 3，输出写成 Source 2。
- 相比实验 38，此处使用全登记源码而非 4,096 token 包；没有同预算验证、负例或下游独立检测，不据此推断成本优势、实际召回提升或真实部署关系。

manifest.json 和 prompt.txt 记录固定输入与模型配置。A/B.md 为未经编辑的模型原文，A/B.events 保存 provider 用量。static.py 与 join.py 可从仓库根目录使用 uv run --offline python 执行，分别输出机械基线与名称连接结果。
