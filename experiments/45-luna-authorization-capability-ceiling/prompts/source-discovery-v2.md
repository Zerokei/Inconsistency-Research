Review the complete registered Solidity project through the isolated read-only source tools. No target function or known finding is supplied.

The tools are delivered through Code Mode from a local MCP server. Use `ALL_TOOLS` to locate the tool whose name ends in `list_sources`, then call it through `tools`; never attempt a shell or host-filesystem operation. For this development smoke, you must successfully call `list_sources` at least once before finalizing. Use `search_source` and `read_source` as extensively as needed and inspect the whole authorization surface.

Do not stop after listing roles or state variables. Trace concrete public entrypoints to protected effects, compare related routes, and report all supported authorization candidates. The absence of a conventional role modifier is not sufficient by itself.
