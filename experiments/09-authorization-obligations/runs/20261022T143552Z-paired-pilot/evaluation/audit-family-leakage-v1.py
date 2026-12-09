"""Offline cross-split duplication screen; scores are evidence for manual review.

It never opens detector/judge results and never changes the family split.
"""
from __future__ import annotations

import hashlib
import json
import re
import zlib
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
RUN = Path(__file__).resolve().parents[1]
OUT = RUN / "evaluation/family-leakage-audit"
LEX = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|0x[0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?|[A-Za-z_$][\w$]*|==|!=|<=|>=|&&|\|\||=>|\+\+|--|<<|>>|\*\*|[^\s]')
KEYWORDS = set("abstract address after alias anonymous apply as assembly auto bool break byte bytes calldata case catch constant constructor continue contract default define delete do else emit enum event external fallback false final fixed for from function immutable implements import in indexed inline int interface internal is let library mapping match memory modifier new null of override payable pragma private promise public pure receive reference relocatable return returns sealed sizeof static storage string struct supports switch this throw true try type typedef typeof ufixed uint unchecked var view virtual while using revert require assert msg block tx abi super now wei gwei ether seconds minutes hours days weeks years".split())
COMMON_CONTRACT = re.compile(r'^(?:IERC\d+.*|ERC\d+(?:Upgradeable|Burnable|Detailed|Enumerable|Permit|Pausable|Snapshot|Capped|Votes|Wrapper|Metadata|Receiver|Holder|Royalty)*|Context(?:Upgradeable)?|Ownable(?:Upgradeable|2Step)?|AccessControl(?:Enumerable|Upgradeable)?|ReentrancyGuard(?:Upgradeable)?|Pausable(?:Upgradeable)?|Initializable|SafeMath(?:Upgradeable)?|Math|SafeCast|Address(?:Upgradeable)?|Strings|SafeERC20(?:Upgradeable)?|SafeTransferLib|SafeTransfer|SafeMathInt|SafeMathUint|Roles|Counters|EnumerableSet|EnumerableMap|MerkleProof|ECDSA|SignatureChecker|EIP712|Multicall(?:Upgradeable)?|Proxy|UpgradeableProxy|TransparentUpgradeableProxy|ERC1967Proxy|BeaconProxy|Clones|UUPSUpgradeable|IERC20Metadata|IERC20Permit|IERC165)$')
STANDARD_FUNCTIONS = set("name symbol decimals totalSupply balanceOf transfer allowance approve transferFrom increaseAllowance decreaseAllowance _transfer _mint _burn _approve _spendAllowance _beforeTokenTransfer _afterTokenTransfer owner getOwner transferOwnership renounceOwnership _transferOwnership _checkOwner _msgSender _msgData supportsInterface safeTransferFrom setApprovalForAll isApprovedForAll getApproved approve tokenURI balanceOf ownerOf tokenOfOwnerByIndex totalSupply tokenByIndex _exists _isApprovedOrOwner _safeMint _safeTransfer _setApprovalForAll _checkOnERC721Received _baseURI _setTokenURI _burnFrom _setupDecimals add sub mul div mod min max sqrt addmod mulmod functionCall functionCallWithValue functionStaticCall functionDelegateCall verifyCallResult isContract sendValue safeTransfer safeApprove safeTransferFrom safeIncreaseAllowance safeDecreaseAllowance _callOptionalReturn _callOptionalReturnBool forceApprove toString toHexString onlyOwner nonReentrant whenNotPaused whenPaused initializer reinitializer _disableInitializers _initialize _onlyInitializing _checkInitializing".split())
MASK = (1 << 64) - 1


def tokens(text):
    newlines = [m.start() for m in re.finditer("\n", text)]
    return [(m.group(), bisect_right(newlines, m.start()) + 1) for m in LEX.finditer(text) if not m.group().startswith(("//", "/*"))]


def canonical(ts):
    result = []
    for token in ts:
        if token.startswith(('"', "'")):
            result.append("STR")
        elif token[:1].isdigit():
            result.append("NUM")
        elif re.match(r'^[A-Za-z_$]', token) and token not in KEYWORDS and not re.match(r'^(?:u?int|bytes)\d+$', token):
            result.append("ID")
        else:
            result.append(token)
    return result


def shingles(ts, size=9):
    if len(ts) < size:
        return set()
    values = [zlib.crc32(x.encode()) + 1 for x in ts]
    factor = pow(1000003, size - 1, 1 << 64)
    h = 0
    for x in values[:size]:
        h = (h * 1000003 + x) & MASK
    result = {h}
    for old, new in zip(values, values[size:]):
        h = (((h - old * factor) & MASK) * 1000003 + new) & MASK
        result.add(h)
    return result


def declarations(ts):
    i = 0
    while i < len(ts):
        token = ts[i][0]
        if token not in {"contract", "library", "interface"} or i + 1 >= len(ts):
            i += 1
            continue
        name = ts[i + 1][0]
        start = i
        while i < len(ts) and ts[i][0] not in {"{", ";"}:
            i += 1
        if i >= len(ts) or ts[i][0] == ";":
            i += 1
            continue
        depth, opening = 1, i
        i += 1
        while i < len(ts) and depth:
            depth += (ts[i][0] == "{") - (ts[i][0] == "}")
            i += 1
        yield token, name, ts[start:i], ts[opening + 1:i - 1]


def function_names(ts):
    result = []
    for i, (token, _) in enumerate(ts):
        if token in {"constructor", "fallback", "receive", "modifier"}:
            result.append(ts[i + 1][0] if token == "modifier" else token)
        elif token == "function" and i + 1 < len(ts) and ts[i + 1][0] != "(":
            result.append(ts[i + 1][0])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screen-name", default="screen.v1.json")
    args = parser.parse_args()
    if Path(args.screen_name).name != args.screen_name:
        raise ValueError("screen-name must be a plain filename")
    OUT.mkdir(exist_ok=True)
    registry_path = RUN / "evaluation/study-registry.draft.v1.json"
    registry = json.loads(registry_path.read_text())
    selected = [x for x in registry["cases"] if x["detection_selected"]]
    seen_origins = {}
    source_records = []
    file_refs = defaultdict(list)
    input_groups = defaultdict(list)
    for case in selected:
        for version, source in case["sources"].items():
            if not source:
                continue
            origin_path = source["origin_manifest"]
            if origin_path not in seen_origins:
                seen_origins[origin_path] = json.loads((REPO / origin_path).read_text())
            origin = seen_origins[origin_path]
            stamp = {"case_id": case["case_id"], "family": case["family"], "split": case["split"], "version": version, "cohort": case["cohort"], "source_root": source["source_root"], "origin_manifest": origin_path}
            source_records.append(stamp)
            input_groups[source["prompt_sha256"]].append(stamp)
            for file in origin["source_files"]:
                file_refs[(file["source_path"], file["sha256"])].append({**stamp, "role": file.get("role")})

    units = []
    exact_files = defaultdict(list)
    parsed = 0
    for (path, sha), refs in sorted(file_refs.items()):
        text = (REPO / path).read_text(errors="replace")
        assert hashlib.sha256((REPO / path).read_bytes()).hexdigest() == sha, path
        ts = tokens(text)
        named = [x[0] for x in ts]
        file_hash = hashlib.sha256(" ".join(named).encode()).hexdigest()
        exact_files[file_hash].append({"path": path, "sha256": sha, "references": refs})
        if not any(x["role"] == "production" for x in refs):
            continue
        parsed += 1
        for kind, name, decl, body in declarations(ts):
            names = function_names(body)
            custom = [n for n in names if n not in STANDARD_FUNCTIONS and n != "constructor"]
            raw = [x[0] for x in body]
            if len(raw) < 180 or kind == "interface":
                continue
            std = bool(COMMON_CONTRACT.fullmatch(name))
            if not names:
                continue
            structural = canonical(raw)
            for family in sorted({r["family"] for r in refs if r["role"] == "production"}):
                family_refs = [r for r in refs if r["family"] == family and r["role"] == "production"]
                unit = {"unit_id": len(units), "family": family, "split": family_refs[0]["split"], "contract": name, "kind": kind, "path": path,
                        "line_start": decl[0][1], "line_end": decl[-1][1], "token_count": len(raw),
                        "function_names": names, "nonstandard_function_names": custom,
                        "common_base_name": std, "references": family_refs,
                        "body_sha256": hashlib.sha256(" ".join(raw).encode()).hexdigest(),
                        "structural_body_sha256": hashlib.sha256(" ".join(structural).encode()).hexdigest(),
                        "named_shingles": shingles(raw), "structural_shingles": shingles(structural)}
                units.append(unit)

    # Collapse a project's repeated flattened/reconstructed files and revisions.
    unique = {}
    for u in units:
        key = (u["family"], u["contract"], u["body_sha256"])
        if key not in unique:
            unique[key] = u
        else:
            unique[key]["references"].extend(u["references"])
    units = list(unique.values())
    for i, unit in enumerate(units):
        unit["unit_id"] = i
    frequency = Counter()
    for u in units:
        frequency.update(u["named_shingles"])
    candidates = []
    dev = [u for u in units if u["split"] == "development"]
    val = [u for u in units if u["split"] == "validation"]
    for left in dev:
        if left["common_base_name"]:
            continue
        for right in val:
            if right["common_base_name"]:
                continue
            ratio = min(left["token_count"], right["token_count"]) / max(left["token_count"], right["token_count"])
            if ratio < .3:
                continue
            a, b = left["named_shingles"], right["named_shingles"]
            intersection = len(a & b)
            containment = intersection / min(len(a), len(b))
            jaccard = intersection / len(a | b)
            sa, sb = left["structural_shingles"], right["structural_shingles"]
            structural_containment = len(sa & sb) / min(len(sa), len(sb))
            structural_jaccard = len(sa & sb) / len(sa | sb)
            if containment >= .38 and intersection >= 55 or structural_jaccard >= .72 and ratio >= .55:
                candidates.append({"left": left["unit_id"], "right": right["unit_id"], "named_containment": round(containment, 5), "named_jaccard": round(jaccard, 5),
                                   "structural_containment": round(structural_containment, 5), "structural_jaccard": round(structural_jaccard, 5), "length_ratio": round(ratio, 5),
                                   "shared_named_shingles": intersection})
    candidates.sort(key=lambda x: (max(x["named_jaccard"], x["structural_jaccard"]), x["named_containment"]), reverse=True)
    exact_cross = []
    for sha, entries in exact_files.items():
        refs = [r for e in entries for r in e["references"]]
        if len({x["split"] for x in refs}) > 1:
            exact_cross.append({"comment_stripped_body_sha256": sha, "files": entries})
    exact_inputs = [{"prompt_sha256": sha, "references": refs} for sha, refs in input_groups.items() if len({x["split"] for x in refs}) > 1]
    inventory = [{k: v for k, v in u.items() if not k.endswith("_shingles")} for u in units]
    data = {"schema_version": "family-leakage-screen.v1", "registry": str(registry_path.relative_to(REPO)),
            "registry_sha256": hashlib.sha256(registry_path.read_bytes()).hexdigest(),
            "detector_outputs_accessed": False, "source_records": len(source_records), "unique_origins": len(seen_origins),
            "unique_supplied_files": len(file_refs), "unique_production_file_versions": parsed,
            "production_contract_units_after_intrafamily_dedup": len(units),
            "exact_cross_split_inputs": exact_inputs, "exact_cross_split_source_files_including_dependencies": exact_cross,
            "candidate_thresholds": {"named_containment_min": .38, "named_shared_9grams_min": 55, "or_structural_jaccard_min": .72, "structural_length_ratio_min": .55,
                                     "minimum_contract_body_tokens": 180, "minimum_length_ratio": .3},
            "method": "Strip comments with a Solidity-aware token lexer; compare 9-token shingles on declaration bodies. Additional structural view maps user identifiers and literals to placeholders. Common base names and interfaces are screened out of custom-contract candidate ranking, not source inventory. Manual review is required: similarity alone is not family identity.",
            "units": inventory, "candidates": candidates}
    path = OUT / args.screen_name
    with path.open("x") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: data[k] for k in ["source_records", "unique_origins", "unique_supplied_files", "unique_production_file_versions", "production_contract_units_after_intrafamily_dedup"]}, indent=2))
    print("EXACT_CROSS_SPLIT_INPUTS", len(exact_inputs), "EXACT_FILES", len(exact_cross), "CANDIDATES", len(candidates))
    for match in candidates[:100]:
        a, b = units[match["left"]], units[match["right"]]
        print(json.dumps({"a": [a["family"], a["contract"], a["token_count"], a["path"], a["line_start"]], "b": [b["family"], b["contract"], b["token_count"], b["path"], b["line_start"]], **match}, ensure_ascii=False))


if __name__ == "__main__":
    main()
