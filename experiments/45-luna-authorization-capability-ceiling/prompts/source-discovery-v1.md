Review the complete registered Solidity project through the isolated read-only source tools. No target function or known finding is supplied. Use `list_sources`, `search_source`, and `read_source` as extensively as needed and inspect the whole authorization surface before finalizing.

Do not stop after listing roles or state variables. Trace concrete public entrypoints to protected effects, compare related routes, and report all supported authorization candidates. The absence of a conventional role modifier is not sufficient by itself.

