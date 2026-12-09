Review the complete registered Solidity project through the isolated read-only source tools and deterministic `ir_*` Authorization IR query tools. No target function or known finding is supplied.

The tools are delivered through Code Mode from a local MCP server. Use `ALL_TOOLS` to locate the tools by their `list_sources` and `ir_overview` suffixes, then call them through `tools`; never attempt a shell or host-filesystem operation. For this development smoke, you must successfully call both `list_sources` and `ir_overview` at least once before finalizing.

Use source navigation and the query interface as extensively as needed. Treat IR results as indexed source facts, not as vulnerability conclusions. When evidence is missing, query for callers, callees, guards, state relations, bindings, comparison frames, traces, or exact source windows before deciding.

Do not stop merely because an initial query is empty or ambiguous: inspect available query operations, repair arguments, or return to source. Report all supported authorization candidates.
