"""Map the original manual facts to source lines and their current graph evidence."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from pathlib import Path

from .execution_context import prepare
from .graph import AuthorizationGraph, _fresh_id
from .schema import MoneyAction, RejectionCode
from .solver import AnalysisReport
from .sol_context import build_views, safe_file

REPO_ROOT = Path(__file__).resolve().parents[3]
_MONEY = {action.value.lower() for action in MoneyAction}
_DEFAULT_ASSETS = {"burn": "TOKEN", "mint": "TOKEN", "balance_credit": "LEDGER", "balance_deduct": "LEDGER",
                   "custody_deduct": "CUSTODY", "eth_payable_in": "ETH", "contract_eth_send": "ETH"}
_TERMS = {"signature": "signature", "onchain_commitment": "commitment"}
_REF = re.compile(r"(.+\.sol):(\d{1,10})(?:-(\d{1,10}))?")
_SYNTHETIC = "SynthesizedPath.sol"


def _bindings(fact):
    prefix = "signed" if fact["kind"] == "signature" else "committed"
    bindings = list(fact.get(f"{prefix}_assets", ()))
    for field in ("caller", "recipient", "price_asset", "price_amount", "payee"):
        value = fact.get(f"{prefix}_{field}")
        if value is not None:
            bindings.append(f"{field}={value}")
    return ", ".join(bindings)


def _money_label(fact, edge_id, caller):
    kind = fact["kind"]
    src = fact.get("src", fact.get("account", caller if kind == "eth_payable_in" else "S"))
    dst = fact.get("dst", "S")
    asset = fact.get("asset", _DEFAULT_ASSETS.get(kind, "ERC20"))
    amount = fact.get("amount", "msg.value" if kind == "eth_payable_in" else "pos")
    if kind == "nft_transfer_from":
        asset, amount = f"NFT({fact.get('collection', 'NFT')}, {fact.get('token_id', 'id')})", "1"
    return f"{edge_id or kind}: {src} → {dst} · {asset} ({amount})"


def _highlights(case, graph, report, disabled):
    statuses = {edge.edge_id: edge.status for edge in report.checked_edges}
    target_shields = defaultdict(list)
    evidence_shields = defaultdict(list)
    for shield in graph.edge_shields.values():
        target_shields[shield.target_edge_id].append(shield.shield_id)
        evidence_shields[shield.evidence_id].append(shield.shield_id)

    evidence_rejections = defaultdict(list)
    auth_rejections = defaultdict(deque)
    use_rejections = defaultdict(deque)
    zero_amounts = {}
    for item in graph.rejected_evidence:
        if "evidence_id" in item.meta:
            evidence_rejections[item.meta["evidence_id"]].append(item.code.value)
        elif "use_proof" in item.meta:
            use_rejections[item.subject, item.meta["use_proof"]].append(item)
        elif "grantee" in item.meta:
            auth_rejections[item.subject, item.meta["grantee"]].append(item)
        elif item.code == RejectionCode.ZERO_AMOUNT_IGNORED:
            zero_amounts[item.target_edge_id] = item.code.value

    # The builder allocates IDs within three independent namespaces, before lowering.
    # Reuse its allocator to distinguish facts even when their lines and parties coincide.
    assigned = defaultdict(dict)

    def allocated(prefix, requested):
        key = _fresh_id(prefix, assigned[prefix], requested)
        assigned[prefix][key] = True
        return key

    results = []
    for index, fact in enumerate(case["facts"]):
        kind = fact["kind"]
        enabled = index not in disabled
        edge_id = fact.get("edge_id")
        shields, codes = [], []

        if kind in _MONEY:
            category, status = "money", "CONTEXT"
            edge_id = allocated("m", edge_id) if enabled else edge_id
            edge = graph.money_edges.get(edge_id) if enabled else None
            if edge:
                label = f"{edge_id}: {edge.src} → {edge.dst} · {edge.asset} ({edge.amount})"
                status = statuses.get(edge_id, "CONTEXT")
                shields = target_shields[edge_id]
            else:
                label = _money_label(fact, edge_id, case.get("caller", "U"))
                if enabled and edge_id in zero_amounts:
                    codes = [zero_amounts[edge_id]]
        elif kind in _TERMS:
            category, status = _TERMS[kind], "CONTEXT"
            party = fact.get("signer", fact.get("creator"))
            label = f"{kind}: {party} · {_bindings(fact)}".rstrip(" ·")
            if enabled:
                key = allocated("e", fact.get("evidence_id"))
                shields = evidence_shields[key]
                if shields:
                    status = "COVERED_SHIELD"
                else:
                    codes = evidence_rejections[key]
        elif kind == "external_permit":
            category, status = "rejected", "REJECTED"
            label = f"permit: {fact['owner']} → {fact.get('spender', 'S')}"
            if enabled:
                codes = [RejectionCode.HARD_RED_LINE_EXTERNAL_PERMIT.value]
        elif kind in ("allowance_spend", "nft_approval", "delegation"):
            category, status = "auth", "COVERED_REACH"
            owner = fact["owner"]
            grantee = fact["grantee"] if kind == "delegation" else fact.get("spender", fact.get("operator"))
            label = f"{kind}: {owner} → {grantee}"
            if enabled:
                key = allocated("a", edge_id)
                if key in graph.auth_edges:
                    edge_id = key
                else:
                    # Rejections have no auth edge ID. Within each pair the builder
                    # records rejected approvals in original declaration order.
                    if kind == "delegation":
                        rejected = use_rejections[owner, fact.get("use_proof")]
                    else:
                        rejected = auth_rejections[owner, grantee]
                    if rejected:
                        codes = [rejected.popleft().code.value]
        else:
            raise ValueError(f"unknown fact kind {kind!r}")
        if codes and category != "money":
            category, status = "rejected", "REJECTED"
        results.append(dict(fact_index=index, enabled=enabled, kind=kind, category=category,
                            label=label, edge_id=edge_id, shield_ids=shields,
                            rejection_codes=list(dict.fromkeys(codes)),
                            status=status if enabled else "DISABLED"))
    return results


def _resolve(ref, root, files):
    match = _REF.fullmatch(ref) if isinstance(ref, str) else None
    if not match:
        return None
    name, first, last = match.groups()
    start, end = int(first), int(last or first)
    if not 1 <= start <= end:
        return None
    try:
        path = safe_file(root, name, ".sol", relative_only=False)
        if path is None:
            return None
        relative = path.relative_to(root).as_posix()
        if relative not in files:
            files[relative] = path.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, RuntimeError):
        return None
    if end <= len(files[relative]):
        return relative, start, end
    return None


def _merge(spans):
    merged = []
    for start, end in sorted(spans):
        if merged and start - merged[-1][1] - 1 <= 4:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        else:
            merged.append((start, end))
    return merged


def _outside(start, end, primary):
    for lo, hi in primary:
        if lo > end:
            break
        if start < lo:
            yield start, lo - 1
        start = max(start, hi + 1)
    if start <= end:
        yield start, end


def _condition(condition, addr):
    match condition:
        case {"op": ("eq" | "neq") as op, "lhs": lhs, "rhs": rhs}:
            operator = "==" if op == "eq" else "!="
            return f"{addr(lhs)} {operator} {addr(rhs)}"
        case {"op": "flag", "name": name}:
            return ("" if condition.get("expected", True) else "!") + name
        case {"op": "not", "clause": child}:
            return f"!({_condition(child, addr)})"
        case {"op": ("and" | "or") as op, "clauses": children}:
            if not children:
                return "true" if op == "and" else "false"
            operator = " && " if op == "and" else " || "
            return "(" + operator.join(_condition(c, addr) for c in children) + ")"
    raise ValueError("invalid fact condition")


def _statement(fact, addr):
    kind = fact["kind"]
    amount = fact.get("amount", "amount")
    asset = fact.get("asset", _DEFAULT_ASSETS.get(kind, "ERC20"))
    token = asset if "(" in asset else f"IERC20({asset if asset != 'ERC20' else 'token'})"
    src = addr(fact.get("src", fact.get("owner", fact.get("account", "S"))))
    dst = addr(fact.get("dst", fact.get("spender", fact.get("operator", "S"))))
    match kind:
        case "transfer_from":
            return f"{token}.transferFrom({src}, {dst}, {amount});"
        case "nft_transfer_from":
            return f"IERC721({fact.get('collection', 'NFT')}).transferFrom({src}, {dst}, {fact.get('token_id', 'id')});"
        case "balance_deduct" | "custody_deduct" | "balance_credit":
            ledger = "custody" if kind == "custody_deduct" else "balances"
            party, operation = (dst, "+=") if kind == "balance_credit" else (src, "-=")
            return f"{ledger}[{asset}][{party}] {operation} {amount};"
        case "burn":
            return f"_burn({src}, {amount}); // {asset}"
        case "mint":
            return f"_mint({dst}, {amount}); // {asset}"
        case "contract_transfer":
            return f"{token}.transfer({dst}, {amount}); // from {src}"
        case "contract_eth_send":
            return f"payable({dst}).transfer({amount}); // from {src}"
        case "eth_payable_in":
            return f"uint256 received = msg.value; // {fact.get('amount', 'msg.value')} → {dst}"
        case "allowance_spend":
            allowance = f"allowance[{src}][{dst}]"
            if fact.get("enforced", True) and fact.get("consumed", True):
                return f"{allowance} -= {amount}; // {asset}"
            check = f"{allowance} >= {amount}"
            return (f"require({check});" if fact.get("enforced", True)
                    else f"bool sufficient = {check}; // unchecked")
        case "nft_approval":
            nft = f"IERC721({fact.get('collection', 'NFT')})"
            check = (f"{nft}.isApprovedForAll({src}, {dst})" if fact.get("is_for_all")
                     else f"{nft}.getApproved({fact['token_id']}) == {dst}")
            return f"require({check});" if fact.get("enforced", True) else f"bool approved = {check}; // unchecked"
        case "external_permit":
            return f"{token}.permit({src}, {dst}, {amount}, deadline, v, r, s);"
        case "signature":
            signer = addr(fact["signer"])
            check = f"ecrecover(digest, v, r, s) == {signer}"
            if fact.get("non_zero_signer", True):
                check += f" && {signer} != address(0)"
            threshold = fact.get("min_valid_signers", 1)
            if threshold != 1:
                check = f"countValidSigners(digest, signatures, {signer}) >= {threshold}"
            statement = f"require({check});" if fact.get("enforced", True) else f"bool valid = {check};"
            return f"{statement} // digest: {_bindings(fact) or 'no bound terms'}"
        case "onchain_commitment":
            creator = addr(fact["creator"])
            checks = []
            if fact.get("creator_authentic", True):
                checks.append(f"order.creator == {creator}")
            if fact.get("active_checked", True):
                checks.append("order.active")
            statement = f"require({' && '.join(checks)});" if checks else "Order memory order = orders[id];"
            return f"{statement} // order: {_bindings(fact) or 'no bound terms'}"
    raise ValueError(f"unknown fact kind {kind!r}")


def _synthesize(case, indices):
    caller = case.get("caller", "U")

    def addr(value):
        return {caller: "msg.sender", "S": "address(this)"}.get(value, value)

    params = ", ".join(f"address {user}" for user in case.get("users", []))
    payable = " payable" if any(case["facts"][i]["kind"] == "eth_payable_in" for i in indices) else ""
    lines = ["// Pseudo-Solidity generated from the declared path.", "contract PathExample {",
             f"    function checkPath({params}) external{payable} {{"]
    for condition in case.get("path_constraints", []):
        lines.append(f"        require({_condition(condition, addr)});")
    lines.extend(["", "        // Declared facts in input order."])
    positions = {}
    for i in indices:
        fact = case["facts"][i]
        statement = _statement(fact, addr)
        if fact.get("guard"):
            guard = " && ".join(f"({_condition(c, addr)})" for c in fact["guard"])
            statement = f"if ({guard}) " + statement
        # Keep user-provided symbols on their assigned display line.
        lines.append("        " + " ".join(statement.splitlines()))
        positions[i] = len(lines)
    if not indices:
        lines.append("        // No facts declared.")
    lines.extend(["    }", "}"])
    return lines, positions


def build_source_view(case: dict, graph: AuthorizationGraph, report: AnalysisReport, *,
                      disabled_fact_indices=(), disabled_constraint_indices=(), repo_root=REPO_ROOT) -> dict:
    if "execution_context" in case and "compiled_origins" not in case["execution_context"]:
        case, _ = prepare(case)
    root = Path(repo_root).resolve()
    files, locations = {}, {}
    primary, extra = defaultdict(list), defaultdict(list)
    highlights = _highlights(case, graph, report, set(disabled_fact_indices))
    summaries = []
    for i, fact in enumerate(case["facts"]):
        ref = fact.get("source_ref")
        summary = {**highlights[i], "source_ref": ref}
        if "execution_context" in case:
            summary["frame"] = case["execution_context"]["origins"]["facts"][i]["frame"]
            summary["label"] = f"[{summary['frame']}] {summary['label']}"
        summaries.append(summary)
        span = _resolve(ref, root, files)
        if span:
            path, first, last = locations[i] = span
            primary[path].append((max(1, first - 2), min(len(files[path]), last + 2)))
    primary = {path: _merge(spans) for path, spans in primary.items()}
    real = bool(primary)
    context = case.get("source_refs", [])
    if (real or not case["facts"]) and isinstance(context, list):
        for ref in context:
            span = _resolve(ref, root, files)
            if span:
                path, first, last = span
                # A fully covered reference contributes no extra context.
                if any(_outside(first, last, primary.get(path, ()))):
                    extra[path].append((max(1, first - 1), min(len(files[path]), last + 1)))

    blocks = []

    def block(path, start, end, lines, is_primary, indices):
        block_id = f"b{len(blocks) + 1}"
        by_line = defaultdict(list)
        for i in indices:
            _, first, last = locations[i]
            summaries[i].update(block_id=block_id, start_line=first, end_line=last)
            for n in range(first, last + 1):
                by_line[n].append(highlights[i])
        blocks.append(dict(block_id=block_id, file=path, display_file=Path(path).name,
                           range_label=f"L{start}–L{end}", is_primary=is_primary,
                           lines=[dict(line_no=n, code=lines[n-1], highlights=by_line[n])
                                  for n in range(start, end + 1)]))

    for path, spans in sorted(primary.items()):
        for start, end in spans:
            indices = [i for i, (p, first, last) in locations.items()
                       if p == path and start <= first <= last <= end]
            block(path, start, end, files[path], True, indices)

    missing = [i for i in range(len(highlights)) if i not in locations]
    if missing or not real:
        lines, positions = _synthesize(case, missing)
        for i, line in positions.items():
            locations[i] = _SYNTHETIC, line, line
        block(_SYNTHETIC, 1, len(lines), lines, True, missing)
    for path, spans in sorted(extra.items()):
        for first, last in _merge(spans):
            for start, end in _outside(first, last, primary.get(path, ())):
                block(path, start, end, files[path], False, ())
    return dict(mode="real_source" if real else "synthesized_solidity",
                has_extra_context=any(not b["is_primary"] for b in blocks),
                blocks=blocks, fact_summaries=summaries,
                views_v2=build_views(case, root, summaries, set(disabled_constraint_indices),
                                     [b for b in blocks if b["file"] == _SYNTHETIC],
                                     lambda condition: _condition(condition, str)))

