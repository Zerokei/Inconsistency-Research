# Neutral source builder review and v4 delivery

Reviewer: `assistant/stress_test`. Review basis: builder source, supplied source/configuration files, offline fixtures, and frozen development input bodies. No detector output or validation result was read; no detector/model or EVM/compiler was run. Earlier candidate judgments were already written before opening development freeze records for body-parity checks. Version 1–3 builders and historical inputs remain unchanged.

## Material findings in v3

1. **Comment/string imports could inject test or PoC bodies.** The regex at v3:15, used without lexical filtering at v3:122, recognizes `// import "../test/Exploit.t.sol";` and imports inside ordinary strings. Since import closure intentionally permits testing directories, these fake directives bypass primary exclusions. The fixture injects three excluded test files into v3; v4 includes none of them, while preserving the original comments and including a genuinely imported testing interface.
2. **Valid import syntax was missed.** `import "./Casting.sol" as Casting;` and comments inside a directive are not handled by the v3 regex. This is not only a fixture: the frozen PoolTogether fixed input omitted PRB `ud2x18/Casting.sol` and its `Errors.sol` dependency. The new lexical scanner includes both complete files. The buggy Pool input already had the same files via other edges, but lacked eight import edges.
3. **Explicit remapping could lose to a wrong package version.** v3:94–106 returns a nearest physical file before considering configuration. A fixture with a root `pkg/` remapping to `lib/new/` and an older `node_modules/pkg/` incorrectly picks the older version in v3. v4 gives the explicit mapping priority. Longest prefix, explicit origin context, literal target concatenation without an invented separator, and last equal-context/equal-prefix declaration are tested.
4. **Nested and separate dependency contexts were incomplete.** v3:72–91 reads only the top source root's config; v3:101 stops namespace lookup for files in a separate dependency root. v4 reads ancestor package/config files within all supplied roots, records config hashes, applies nested declarations locally, and resolves independent dependency roots within their own boundary. No ambiguous global alias is selected arbitrarily. Root project explicit declarations remain authoritative over inferred nested mappings; an explicit contextual declaration remains subject to context/prefix specificity. This avoids incorrectly replacing the valid top-level Pool ring-buffer mapping with a nonexistent nested path.
5. **Directory names could silently omit independent production modules.** v3:28 treats every `modules`, `libs`, or `lib` component as a dependency. An unimported `contracts/modules/IndependentModule.sol` and `contracts/libs/IndependentLibrary.sol` disappear from the advertised primary scope. v4 keeps those production subtrees and supplies all lines. Top-level `lib`/`libs` packages remain import-based, with a fallback for a library-only project. A manifest records omitted supplied Solidity and hashes, so this heuristic can be audited instead of silently assuming complete coverage.
6. **Origin names could collide.** v3:167 keys an origin only by the source-root path, while the same neutral body can arise from different dependency sets. v4 binds origin identity to source/dependency roots, the builder hash, config-file hashes, supplied-source-universe hash, and available snapshot-provenance hashes. The fixture confirms that equal bodies with distinct dependency roots or configurations get distinct origin manifests.

No direct reading of reports, labels, target locations, or diff ranges exists in either builder. The material leakage risk found was indirect inclusion of fake imported test/PoC code. Whole included files are rendered; no function or vulnerability-line slicing occurs.

## v4 behavior and limits

The implementation is `tools/build_input_v4.py`; only that new builder was changed. `build(source_root, dependency_roots=None, output_root=None)` keeps the previous two positional parameters and adds an optional keyword output destination. Its default remains the run's `inputs/` directory. Review fixtures and rebuilt bodies are isolated in this `builder-review/` directory.

The scanner reads import directives from lexical tokens; comments and ordinary strings remain unchanged in the displayed source. Real imports may recursively include an interface or implementation under excluded/testing directories. Such inclusion is based on the actual directive and includes the whole file, never a target-specific excerpt.

Casefold matches are saved with exact physical paths and hashes. They remain unresolved, and the prompt distinguishes them from unavailable source. No source file is renamed, no target is silently substituted, and no compiler success is claimed. This supports the known MIMO FlashLoan/Flashloan spelling issue without pretending the snapshot has an exact compilable import path.

The additional read-only `audit_mimo_casefold.py` verifies 16 such relative-import edges across the two supplied fixed MIMO revisions, eight per revision. Every exact-spelling candidate is already a primary full-source file. `mimo-casefold-provenance.json` stores the real paths, SHA-256 values, and sizes; this is source-presence evidence rather than a compilation result.

Configuration reconstruction is a documented static policy, not a recreation of missing historical CLI flags, environment variables, profiles, or the exact Foundry release. The implementation reads `profile.default` and `remappings.txt`; text remappings override TOML within one directory. Root explicit remappings and literal explicit contexts precede inferred dependency remappings, followed by namespace/unique-alias fallbacks. Every selected edge records its method, config source when used, target path, and raw-source hash. If a genuinely explicit target is missing, it stays unresolved rather than falling back to a potentially different version. For implicit dependency contexts, an unavailable child target is recorded before trying an available configured ancestor; this supports hoisted packages while retaining the absent local-target evidence.

The underlying rules are supported by [Solidity's path-resolution documentation](https://docs.solidity.org/en/latest/path-resolution.html#import-remapping) and the [official Foundry remapping provider](https://github.com/foundry-rs/foundry/blob/master/crates/config/src/providers/remappings.rs). These are references for the policy, not a claim that this offline resolver equals compilation.

Directory names alone still cannot prove a project's complete production scope: top-level library packages or unusual PoC directories require source qualification. Omitted-source manifests make that review possible. The size limit is a recorded flag, not truncation; the runner must reject or explicitly register a new input condition when a bundle exceeds its permitted budget.

When an existing input ID already has `mapping.json`, that canonical file may be an earlier origin with identical neutral text. Consumers must freeze the returned **origin_manifest** for the current case, builder, and dependency set; the first canonical mapping alone is insufficient provenance.

## Verification and development parity

`verify_v4.py` runs offline with `uv run --offline --no-sync python -B`; it writes only here. Twenty checks pass. Every included file in every fixture and in the six development rebuilds is checked against its raw SHA-256 and its complete line rendering. Full results and hashes are in `verification-v4.json`.

`verify_pt_draw.py` additionally builds both real PT Draw snapshots using their supplied nested configuration. Each supplies 60 complete files with zero unresolved edges under the recorded policy. Two edges per snapshot use the configured-ancestor behavior: the Twab-local ring-buffer path is absent, while the parent PrizePool configuration supplies the ring-buffer source. These choices, target hashes, and missing child-config evidence are recorded in `pt-draw-preflight-v4.json`; they do not assert historical compiler success.

| Frozen development input | v4 input | Result |
|---|---|---|
| `input-088cf47d49c1a5036188` | unchanged | Aurum body identical |
| `input-c61986d546d2b62998c0` | unchanged | FLIX body identical |
| `input-731ddf3013a781a19ece` | unchanged | Aurora IDXM body identical |
| `input-cca0f165363cf13c8de3` | unchanged | NETM body identical |
| `input-201ebf4f48344cda4335` | `input-f3a32a65a30754e3262d` | Same 42 whole source files and raw hashes; eight real import edges added |
| `input-8f5c8105504a1da12f34` | `input-f25bb7954a22efb4223f` | Two complete PRB dependency files added; old source bytes unchanged; neutral IDs renumbered |

Both rebuilt Pool inputs have zero unresolved imports under the recorded supplied-source policy. This remains a static-source statement. The old Pool results cannot be described as detections over the exact final v4 body; retain them as development observations and either rerun both arms on v4 or clearly disclose the input-version difference. The four DC bodies have exact byte parity, so only provenance metadata changes there.
