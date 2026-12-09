# 实验接续

实验已完成。一次 GPT-6-Astra / Medium 独立上下文报告 R1–R7 与 I1/I2/I3；I1 对应 H-07，I2/I3 对应 H-02 及其赎回变体，合并为 2 个独立问题。未发现明确 FP，没有执行攻击 PoC。完整原始输出、请求、事件流和全部事实/图均已保存。

前两步为 Solidity 0.8.25 AST 程序提取和 facts.json 确定性建图。最终 89 SET、369 CHECK、540 EFFECT、436 BINDING；8,906 节点、11,418 边。两层压缩无语义筛选且逐字段可逆。实际输入 774,597 tokens；离线精简图 771,104 tokens，仍为直接源码的 14.5 倍，当前原型尚未实现成本优势。

先读 `results/assessment.md`，再读 `results/raw/detect-001.txt`。只读复验（不调用模型）：

```sh
uv run --offline python experiments/08-benddao-graph/tools/verify.py
uv run --offline python experiments/08-benddao-graph/tools/review_traces.py
uv run --offline pytest tests/test_solidity_ast_facts.py tests/test_compact_graph.py -q
```

第二条会校验并保持相同的已保存 trace-review；第一条只读。27 项路径关系检查、246 个引用解析与 7 项定向测试通过。要复验 manifest 文件哈希可加 `--manifest`（见 verify.py）。不要再次调用模型重选结果。新源码范围、模型设置、图变更或检测重跑另开实验 09。

编译器为隔离 npm solc 0.8.25+commit.b61c2a91.Emscripten.clang，安装在仓库外；原生 solc 的旧版 z3 依赖不可用。模型 CLI 精确版本见 raw metadata。运行需已有 ChatGPT 登录；离线校验无需登录。完整源码保留，未做纯源码/图关系消融或稳定性实验。

本地 GT 把拍卖 NFT 接收者问题误标 H-02，官方对应 H-07；官方 H-02 为另外命中的还款对象错配。只记录异常，没有改动冻结数据集。没有更新网站、推送或部署。
