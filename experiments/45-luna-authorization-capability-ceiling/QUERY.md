# 隔离查询接口

runner 不向模型开放通用 shell。S/H 两层都通过本地只读 MCP 服务访问源码；H 层额外获得 Authorization IR 查询。工具参数不接受文件系统路径，服务只能读取当前临时工作区中经过哈希校验的输入。

## S 与 H 共有

- `list_sources()`：列出全部 `S<n>`、显示路径、哈希和行数；
- `search_source(query, source?, context?, limit?, case_sensitive?)`：逐行文本检索；
- `read_source(source, start, end)`：读取精确源码窗口。

## 仅 H

- `ir_overview(limit?)`；
- `ir_entries(text?, limit?)`；
- `ir_frames(selector?, limit?)`；
- `ir_frame(selector, limit?)`；
- `ir_search(text, kind?, limit?)`；
- `ir_callers(selector)` / `ir_callees(selector)`；
- `ir_expand(selector, depth?, limit?)`；
- `ir_trace(start, end, max_depth?, limit?)`；
- `ir_state(text, limit?)`；
- `ir_modifiers(text?, limit?)`；
- `ir_compare(left, right)`。

selector 先匹配精确 frame ID 或 canonical name，再按函数/合约名做不区分大小写的子串匹配。默认分页被截断时会返回提示；`limit=0` 请求所有结果。单个 MCP 响应仅受 3.5 MB 消息安全边界约束，超出时要求缩小一次调用范围，不限制累计查询次数。

每次工具调用都会写入独立 audit：工具名、参数、错误状态、结果字节数和 SHA-256。原始 Codex 事件流同时保留，用于识别查询选择、参数修正与提前停止。

`tools/query_ir.py` 仍保留为确定性后端和人工复核 CLI，但模型只看到上述类型化工具，不直接执行该脚本。

