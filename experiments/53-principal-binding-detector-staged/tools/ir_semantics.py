from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
import re
from typing import Any, Iterable

from common53 import compact, stable_id


SOURCE_REF_RE = re.compile(r"^(?P<source>S\d+):L(?P<start>\d+)(?:-L?(?P<end>\d+))?$")
IDENTIFIER_RE = re.compile(r"\b[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)?\b")
CALL_EXPR_RE = re.compile(r"\b[A-Za-z_$][A-Za-z0-9_$.]*\s*\([^;{}]*?\)")

ADDRESS_WORDS = {
    "account", "actor", "admin", "authority", "beneficiary", "caller", "controller",
    "curator", "delegate", "destination", "from", "guardian", "holder", "keeper",
    "manager", "minter", "operator", "owner", "payer", "recipient", "receiver",
    "relayer", "sender", "signer", "source", "subject", "target", "to", "treasury",
    "user", "vault", "wallet", "whitelist",
}
RUNTIME_ACTORS = ("msg.sender", "tx.origin", "_msgSender()", "msgSender()")

ASSET_VERBS = {
    "burn", "deposit", "distribute", "liquidate", "mint", "redeem", "refund", "release",
    "send", "stake", "sweep", "transfer", "transferfrom", "transferto", "unstake", "withdraw",
}
AUTHORITY_VERBS = {
    "acceptownership", "addadmin", "approve", "disable", "enable", "grantrole", "initialize",
    "pause", "removeadmin", "renounceownership", "revoke", "revokerole", "setadmin",
    "setguardian", "setmanager", "setoperator", "setowner", "setrole", "transferownership",
    "unpause", "whitelist",
}
CAPABILITY_VERBS = {"call", "delegatecall", "execute", "invoke", "multicall", "relay"}


def normalize_expression(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


def expression_tokens(value: Any) -> set[str]:
    text = str(value or "")
    result = set(IDENTIFIER_RE.findall(text))
    result.update(actor for actor in RUNTIME_ACTORS if actor in text)
    return result


def is_address_type(type_name: Any) -> bool:
    text = normalize_expression(type_name)
    return text == "address" or text.startswith("addresspayable") or text.endswith(".address")


def looks_like_address_expression(value: Any, known: Iterable[str] = ()) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    normalized = normalize_expression(text)
    if any(normalize_expression(item) == normalized for item in known):
        return True
    if any(actor.lower().replace(" ", "") in normalized for actor in RUNTIME_ACTORS):
        return True
    words = re.split(r"[^A-Za-z0-9]+", text.lower())
    return any(word in ADDRESS_WORDS for word in words)


def infer_role(expression: str) -> str:
    text = normalize_expression(expression)
    if "msg.sender" in text or "_msgsender()" in text or text.endswith("caller"):
        return "external_caller"
    if any(word in text for word in ("beneficiary", "recipient", "receiver", "treasury", "to")):
        return "beneficiary"
    if any(word in text for word in ("owner", "holder", "from", "payer", "account", "subject")):
        return "affected_subject"
    if any(word in text for word in ("admin", "authority", "guardian", "manager", "operator", "minter", "keeper")):
        return "authority_holder"
    if any(word in text for word in ("target", "callee", "destination")):
        return "callee"
    return "other"


def effect_kind(record: dict[str, Any]) -> str:
    target = normalize_expression(record.get("target"))
    statement = normalize_expression(record.get("statement"))
    call_name = target.rsplit(".", 1)[-1].split("(", 1)[0].lstrip("_")
    raw_kind = normalize_expression(record.get("effect_kind"))
    if any(verb in call_name for verb in ASSET_VERBS) or raw_kind in {"native_value_transfer", "token_transfer"}:
        return "asset_movement"
    if any(verb in call_name for verb in AUTHORITY_VERBS):
        return "authority_state_change"
    if any(verb in call_name for verb in CAPABILITY_VERBS) or raw_kind in {"low_level_call", "delegatecall"}:
        return "capability_use"
    if record.get("kind") == "WRITE":
        if any(word in target for word in ("admin", "owner", "role", "guardian", "manager", "operator", "paused", "whitelist")):
            return "authority_state_change"
        return "state_transition"
    if record.get("kind") in {"CALL", "EFFECT"} or ".call" in statement:
        return "external_call"
    return "other"


def is_sensitive_call(record: dict[str, Any]) -> bool:
    if record.get("kind") not in {"CALL", "EFFECT"}:
        return False
    target = normalize_expression(record.get("target"))
    statement = normalize_expression(record.get("statement"))
    name = target.rsplit(".", 1)[-1].split("(", 1)[0].lstrip("_")
    if any(verb == name or name.endswith(verb) or name.startswith(verb) for verb in ASSET_VERBS | AUTHORITY_VERBS | CAPABILITY_VERBS):
        return True
    return any(token in statement for token in (".call{", ".call(", ".delegatecall(", "selfdestruct("))


def record_principals(record: dict[str, Any], known: Iterable[str] = ()) -> list[str]:
    result: set[str] = {str(item) for item in record.get("principal_refs", []) if str(item).strip()}
    known_set = {str(item) for item in known if str(item).strip()}
    known_normalized = {normalize_expression(item) for item in known_set}
    for binding in record.get("bindings", []):
        if is_address_type(binding.get("formal_type")) or binding.get("principal_expression"):
            for key in ("principal_expression", "actual", "source_expression"):
                value = binding.get(key)
                if value:
                    result.add(str(value))
    for value in record.get("arguments", []):
        if looks_like_address_expression(value, known_set):
            result.add(str(value))
    for actor in RUNTIME_ACTORS:
        if actor in str(record.get("statement") or "") or actor in str(record.get("condition") or ""):
            result.add(actor)
    for token in expression_tokens(record.get("condition") or record.get("source_context") or ""):
        # Free-form require messages contain words such as "owner", "caller" and
        # "to".  They are prose, not program values.  Only promote identifiers
        # already known to be address-bearing in this frame; call bindings above
        # recover address values whose type is defined at a callee boundary.
        if normalize_expression(token) in known_normalized:
            result.add(token)
    return sorted(result, key=lambda item: (normalize_expression(item), item))


def source_ref_object(
    source_ref: str,
    sources: dict[str, dict[str, Any]],
    virtual_paths: dict[str, str],
) -> dict[str, Any]:
    match = SOURCE_REF_RE.match(source_ref)
    if not match:
        raise ValueError(f"invalid source ref: {source_ref}")
    source_id = match.group("source")
    if source_id not in sources:
        raise ValueError(f"unknown source id: {source_id}")
    start = int(match.group("start"))
    end = int(match.group("end") or start)
    return {
        "source_id": source_id,
        "virtual_path": virtual_paths[source_id],
        "sha256": sources[source_id]["sha256"],
        "start_line": start,
        "end_line": end,
    }


def assertion(statement: str, status: str, refs: Iterable[str], derivation: str | None = None) -> dict[str, Any]:
    value: dict[str, Any] = {
        "statement": compact(statement, 1200) or "unknown",
        "epistemic_status": status,
        "evidence_refs": sorted({str(item) for item in refs if str(item)}),
    }
    if derivation is not None:
        value["derivation"] = derivation
    return value


@dataclass(frozen=True)
class GraphEdge:
    caller_id: str
    callee_id: str
    source_ref: str
    record: dict[str, Any]


class IRGraph:
    def __init__(self, ir: dict[str, Any], index_row: dict[str, Any]):
        self.ir = ir
        self.project_id = ir["project_id"]
        self.frames = {frame["id"]: frame for frame in ir["frames"]}
        self.names: dict[str, list[str]] = defaultdict(list)
        for frame in ir["frames"]:
            self.names[frame["name"]].append(frame["id"])
        self.sources = {source["id"]: source for source in ir["sources"]}
        registered_by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for source in index_row["registered_sources"]:
            registered_by_hash[source["sha256"]].append(source)
        self.virtual_paths: dict[str, str] = {}
        for source_id, source in self.sources.items():
            matches = sorted(registered_by_hash.get(source["sha256"], []), key=lambda row: row["path"])
            basename = matches[0]["path"].rsplit("/", 1)[-1] if matches else f"{source_id}.sol"
            self.virtual_paths[source_id] = f"source/{self.project_id}/{source_id}-{basename}"

        self.forward: dict[str, list[GraphEdge]] = defaultdict(list)
        self.reverse: dict[str, list[GraphEdge]] = defaultdict(list)
        for frame in ir["frames"]:
            for record in frame["records"]:
                if record.get("kind") != "CALL":
                    continue
                candidates = list(record.get("static_target_candidates") or [])
                if record.get("target") and record["target"] not in candidates:
                    candidates.append(record["target"])
                target_ids: set[str] = set()
                for target in candidates:
                    target_ids.update(self.names.get(target, []))
                for target_id in sorted(target_ids):
                    edge = GraphEdge(frame["id"], target_id, record["source_ref"], record)
                    self.forward[frame["id"]].append(edge)
                    self.reverse[target_id].append(edge)

        self.external_ids = {frame["id"] for frame in ir["frames"] if frame.get("external_entry")}

    def source_ref(self, source_ref: str) -> dict[str, Any]:
        return source_ref_object(source_ref, self.sources, self.virtual_paths)

    def reachable_entries(self, frame_id: str, max_depth: int = 12) -> list[str]:
        seen = {frame_id}
        queue = deque([(frame_id, 0)])
        result: set[str] = set()
        while queue:
            current, depth = queue.popleft()
            if current in self.external_ids:
                result.add(current)
            if depth >= max_depth:
                continue
            for edge in self.reverse.get(current, []):
                if edge.caller_id not in seen:
                    seen.add(edge.caller_id)
                    queue.append((edge.caller_id, depth + 1))
        return sorted(result)

    def forward_closure(self, frame_id: str, max_depth: int = 8) -> list[str]:
        seen = {frame_id}
        queue = deque([(frame_id, 0)])
        while queue:
            current, depth = queue.popleft()
            if depth >= max_depth:
                continue
            for edge in self.forward.get(current, []):
                if edge.callee_id not in seen:
                    seen.add(edge.callee_id)
                    queue.append((edge.callee_id, depth + 1))
        return sorted(seen)

    def shortest_trace(self, start_id: str, end_id: str, max_depth: int = 12) -> list[GraphEdge]:
        if start_id == end_id:
            return []
        queue = deque([start_id])
        previous: dict[str, tuple[str, GraphEdge]] = {}
        seen = {start_id}
        while queue:
            current = queue.popleft()
            depth = 0
            cursor = current
            while cursor in previous:
                depth += 1
                cursor = previous[cursor][0]
            if depth >= max_depth:
                continue
            for edge in self.forward.get(current, []):
                if edge.callee_id in seen:
                    continue
                previous[edge.callee_id] = (current, edge)
                if edge.callee_id == end_id:
                    path: list[GraphEdge] = []
                    cursor = end_id
                    while cursor != start_id:
                        parent, item = previous[cursor]
                        path.append(item)
                        cursor = parent
                    return list(reversed(path))
                seen.add(edge.callee_id)
                queue.append(edge.callee_id)
        return []

    def frame_ref(self, frame_id: str) -> str:
        return f"frame:{frame_id}"

    def record_ref(self, frame_id: str, record: dict[str, Any]) -> str:
        return stable_id("record", self.project_id, frame_id, record.get("kind"), record.get("source_ref"), record.get("statement"))


def known_address_names(frame: dict[str, Any]) -> set[str]:
    result = {
        str(item["name"])
        for item in frame.get("parameters", [])
        if is_address_type(item.get("type"))
    }
    result.update(str(item["name"]) for item in frame.get("principal_parameters", []))
    result.update(RUNTIME_ACTORS)
    return result


def effect_subjects(record: dict[str, Any], known: Iterable[str]) -> tuple[str | None, str | None, str | None]:
    principals = record_principals(record, known)
    by_formal: dict[str, str] = {}
    for binding in record.get("bindings", []):
        if is_address_type(binding.get("formal_type")) or binding.get("principal_expression"):
            value = str(binding.get("principal_expression") or binding.get("actual") or binding.get("source_expression") or "")
            if value:
                by_formal[normalize_expression(binding.get("formal"))] = value

    affected = None
    beneficiary = None
    for key, value in by_formal.items():
        if any(word in key for word in ("owner", "from", "account", "payer", "subject", "holder", "sender")):
            affected = affected or value
        if any(word in key for word in ("to", "recipient", "receiver", "beneficiary", "destination")):
            beneficiary = beneficiary or value
    if affected is None:
        affected = next((item for item in principals if infer_role(item) == "affected_subject"), None)
    if beneficiary is None:
        beneficiary = next((item for item in principals if infer_role(item) == "beneficiary"), None)

    value = None
    for binding in record.get("bindings", []):
        formal = normalize_expression(binding.get("formal"))
        if any(word in formal for word in ("amount", "assets", "shares", "value", "tokenid", "quantity")):
            value = str(binding.get("actual") or binding.get("source_expression") or "") or None
            if value:
                break
    if value is None and record.get("value_sources"):
        value = str(record["value_sources"][0])
    return affected, beneficiary, value

