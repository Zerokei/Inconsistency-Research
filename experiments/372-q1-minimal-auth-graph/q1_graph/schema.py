"""Typed facts shared by the manual fact builder and the Q1 decision procedure."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields, is_dataclass
from enum import Enum
from typing import Any


class NodeKind(str, Enum):
    CALLER = "CALLER"
    USER = "USER"
    CONTRACT = "CONTRACT"


class MoneyAction(str, Enum):
    BALANCE_DEDUCT = "BALANCE_DEDUCT"
    BURN = "BURN"
    CUSTODY_DEDUCT = "CUSTODY_DEDUCT"
    TRANSFER_FROM = "TRANSFER_FROM"
    NFT_TRANSFER_FROM = "NFT_TRANSFER_FROM"
    ETH_PAYABLE_IN = "ETH_PAYABLE_IN"
    CONTRACT_TRANSFER = "CONTRACT_TRANSFER"
    CONTRACT_ETH_SEND = "CONTRACT_ETH_SEND"
    BALANCE_CREDIT = "BALANCE_CREDIT"
    MINT = "MINT"


class PersonAuthKind(str, Enum):
    DELEGATION = "DELEGATION"
    ERC20_ALLOWANCE = "ERC20_ALLOWANCE"
    NFT_SINGLE_APPROVAL = "NFT_SINGLE_APPROVAL"
    NFT_OPERATOR_APPROVAL = "NFT_OPERATOR_APPROVAL"


class ShieldKind(str, Enum):
    A2_SIGNATURE = "A2_SIGNATURE"
    A3_ONCHAIN_COMMITMENT = "A3_ONCHAIN_COMMITMENT"


class ShieldMode(str, Enum):
    A2_NAMED_CALLER = "A2_NAMED_CALLER"
    A2_FIXED_RECIPIENT = "A2_FIXED_RECIPIENT"
    A2_CONSIDERATION_SWAP = "A2_CONSIDERATION_SWAP"
    A3_FIXED_RECIPIENT = "A3_FIXED_RECIPIENT"
    A3_CONSIDERATION_SWAP = "A3_CONSIDERATION_SWAP"
    A3_CUSTODY_RELEASE = "A3_CUSTODY_RELEASE"


class RejectionCode(str, Enum):
    DELEGATION_PROOF_INVALID = "DELEGATION_PROOF_INVALID"
    HARD_RED_LINE_CONTRACT_SPENDER = "HARD_RED_LINE_CONTRACT_SPENDER"
    HARD_RED_LINE_EXTERNAL_PERMIT = "HARD_RED_LINE_EXTERNAL_PERMIT"
    UNENFORCED_CHECK = "UNENFORCED_CHECK"
    ALLOWANCE_NOT_CONSUMED = "ALLOWANCE_NOT_CONSUMED"
    SIGNATURE_BYPASSABLE_ZERO_SIGNERS = "SIGNATURE_BYPASSABLE_ZERO_SIGNERS"
    ZERO_SIGNER_ALLOWED = "ZERO_SIGNER_ALLOWED"
    SIGNATURE_TERMS_UNMATCHED = "SIGNATURE_TERMS_UNMATCHED"
    COMMITMENT_UNAUTHENTIC = "COMMITMENT_UNAUTHENTIC"
    COMMITMENT_INACTIVE = "COMMITMENT_INACTIVE"
    COMMITMENT_TERMS_MISMATCH = "COMMITMENT_TERMS_MISMATCH"
    COMMITMENT_EVIDENCE_INCOMPLETE = "COMMITMENT_EVIDENCE_INCOMPLETE"
    ZERO_AMOUNT_IGNORED = "ZERO_AMOUNT_IGNORED"


class Constraint:
    def to_dict(self) -> dict[str, Any]:
        return {"op": type(self).__name__.lower(), **_record(self)}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> Constraint:
        match data:
            case {"op": ("eq" | "neq") as op, "lhs": str(lhs), "rhs": str(rhs)}:
                return Eq(lhs, rhs) if op == "eq" else Neq(lhs, rhs)
            case {"op": "flag", "name": str(name)}:
                expected = data.get("expected", True)
                if isinstance(expected, bool):
                    return Flag(name, expected)
            case {"op": "not", "clause": clause}:
                return Not(Constraint.from_dict(clause))
            case {"op": ("and" | "or") as op, "clauses": list(clauses)}:
                arguments = tuple(Constraint.from_dict(c) for c in clauses)
                return And(arguments) if op == "and" else Or(arguments)
        raise ValueError(f"Invalid constraint: {data!r}")


@dataclass(frozen=True)
class Eq(Constraint):
    lhs: str
    rhs: str


@dataclass(frozen=True)
class Neq(Constraint):
    lhs: str
    rhs: str


@dataclass(frozen=True)
class Flag(Constraint):
    name: str
    expected: bool = True


@dataclass(frozen=True)
class And(Constraint):
    clauses: tuple[Constraint, ...]


@dataclass(frozen=True)
class Or(Constraint):
    clauses: tuple[Constraint, ...]


@dataclass(frozen=True)
class Not(Constraint):
    clause: Constraint


@dataclass(frozen=True)
class Node:
    node_id: str
    kind: NodeKind
    role_hint: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MoneyEdge:
    edge_id: str
    src: str
    dst: str
    asset: str
    amount: str
    action: MoneyAction
    guard: tuple[Constraint, ...] = ()
    satisfies_price: str | None = None
    source_ref: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AuthEdge:
    edge_id: str
    grantee: str
    owner: str
    auth_kind: PersonAuthKind
    asset: str
    amount: str | None = None
    enforced: bool = True
    consumed: bool = True
    guard: tuple[Constraint, ...] = ()
    source_ref: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EdgeShield:
    shield_id: str
    target_edge_id: str
    kind: ShieldKind
    mode: ShieldMode
    principal: str
    asset: str
    named_caller: str | None = None
    bound_recipient: str | None = None
    bound_payee: str | None = None
    counter_edge_paths: tuple[tuple[str, ...], ...] = ()
    guard: tuple[Constraint, ...] = ()
    evidence_id: str = ""
    reason: str = ""
    source_ref: str | None = None


@dataclass(frozen=True)
class CustodyReleaseShield(EdgeShield):
    delivery_edges: tuple[str, ...] = ()


@dataclass(frozen=True)
class RejectedEvidence:
    rejection_id: str
    code: RejectionCode
    subject: str | None
    target_edge_id: str | None
    message: str
    source_ref: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    guard: tuple[Constraint, ...] = ()


def _record(obj: Any) -> dict[str, Any]:
    return {f.name: _json_value(getattr(obj, f.name)) for f in fields(obj)}


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Constraint):
        return value.to_dict()
    if is_dataclass(value):
        return _record(value)
    if isinstance(value, (tuple, list)):
        return [_json_value(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_value(v) for k, v in value.items()}
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"Not a JSON value: {type(value).__name__}")


_NFT_ITEM = re.compile(r"NFT\(\s*([^,()]+?)\s*,\s*([^,()]+?)\s*\)")
_NFT_COLLECTION = re.compile(r"NFT_ALL\(\s*([^,()]+?)\s*\)")


def valid_auth_scope(kind: PersonAuthKind, asset: str) -> bool:
    if not isinstance(asset, str) or not asset.strip():
        return False
    item = _NFT_ITEM.fullmatch(asset)
    collection = _NFT_COLLECTION.fullmatch(asset)
    if kind == PersonAuthKind.NFT_SINGLE_APPROVAL:
        return bool(item and all(s.strip() and s != "*" for s in item.groups()))
    if kind == PersonAuthKind.NFT_OPERATOR_APPROVAL:
        return bool((collection and collection[1].strip() and collection[1] != "*")
                    or (item and item[1].strip() and item[1] != "*" and item[2] == "*"))
    return True


def asset_matches(auth_asset: str, edge_asset: str, *,
                  allow_nft_collection_wildcard: bool = True) -> bool:
    if auth_asset == edge_asset or auth_asset == "*":
        return True
    if not allow_nft_collection_wildcard:
        return False
    token = _NFT_ITEM.fullmatch(edge_asset)
    if not token or not all(part.strip() for part in token.groups()):
        return False
    collection = (_NFT_COLLECTION.fullmatch(auth_asset)
                  or re.fullmatch(r"NFT\(\s*([^,()]+?)\s*,\s*\*\s*\)", auth_asset))
    return bool(collection and collection[1] == token[1])
