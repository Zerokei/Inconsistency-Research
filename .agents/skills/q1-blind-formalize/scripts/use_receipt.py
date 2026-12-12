"""Structural contract for a source-anchored use of one recorded grant."""

import re


class ReceiptError(ValueError):
    def __init__(self, message, issue="binding"):
        super().__init__(message)
        self.issue = issue


def require(condition, message, issue="binding"):
    if not condition:
        raise ReceiptError(message, issue)


def row(data, keys, label):
    require(isinstance(data, dict) and set(data) == set(keys.split()), f"invalid {label} fields")
    for key, value in data.items():
        require(isinstance(value, str) and bool(value.strip()) and "*" not in value,
                f"invalid {label}.{key}")
    for key in ("source_ref", "operation_ref"):
        if key in data:
            require(re.fullmatch(r"[^:\n]+\.sol:L?[1-9]\d*(?:[-–]L?[1-9]\d*)?", data[key]),
                    f"invalid {label}.{key} location")


def inspect_use(proof, *, owner, grantee, scope, amount, target, asset, action, debit_amount,
                debit_ref, check_ref, guard_flags):
    """Return the use mode derived from the grant, observed branch and update."""
    require(isinstance(proof, dict), "missing use receipt")
    require({"grant", "check", "use"} <= proof.keys() <= {"grant", "check", "use", "consume", "item"},
            "invalid use receipt sections")
    grant, check, use = (proof[k] for k in ("grant", "check", "use"))
    row(grant, "form write issuer owner grantee scope cell version source_ref", "grant")
    row(check, "test owner grantee cell version flag operation_ref source_ref", "check")
    row(use, "target version operation_ref asset source_ref", "use")
    require((grant["owner"], grant["grantee"], grant["scope"]) == (owner, grantee, scope),
            "grant operands differ from the use")
    require(grant["issuer"] == owner and (check["owner"], check["grantee"]) == (owner, grantee),
            "grant origin or checked parties differ")
    require((check["cell"], check["version"]) == (grant["cell"], grant["version"])
            and use["version"] == check["version"], "grant cell or state version changed")
    require((use["target"], use["asset"], use["source_ref"]) == (target, asset, debit_ref),
            "different debit occurrence")
    require(check["operation_ref"] == use["operation_ref"], "different operation")
    require(check["source_ref"] == check_ref and check["flag"] in guard_flags,
            "missing positive branch condition on this use", "unchecked")
    kind = grant["form"]
    writes = {"allowance": "set_quantity", "manager": "set_boolean", "item": "set_item_operator",
              "collection": "set_collection_operator"}
    require(kind in writes and grant["write"] == writes[kind], "grant write and form disagree")
    allowed = {"allowance": ("ge_amount", "eq_uint256_max"), "manager": ("is_true",),
               "item": ("approved_equals_actor",), "collection": ("operator_is_true",)}
    require(kind in allowed and check["test"] in allowed[kind], "missing enforced grant check", "unchecked")
    match = re.fullmatch(r"(ERC20|LEDGER|NFT|NFT_ALL)\((\w+)(?:, (\w+))?\)", scope)
    require(match is not None, "individual or collection scope required")
    require(action in ("TRANSFER_FROM", "NFT_TRANSFER_FROM", "BALANCE_DEDUCT", "CUSTODY_DEDUCT", "BURN"),
            "expected a personal debit")
    family, instance, item = match.groups()
    require(bool(item) == (family in ("LEDGER", "NFT")), "invalid scope key")
    require(re.fullmatch(re.escape(instance) + r"\.[A-Za-z_]\w*", grant["cell"]),
            "grant belongs to another instance")
    if kind in ("allowance", "manager"):
        require((family == "ERC20" if kind == "allowance" else family in ("LEDGER", "ERC20"))
                and scope == asset and "item" not in proof, "different account resource")
    else:
        require(family == ("NFT" if kind == "item" else "NFT_ALL"), "wrong collection scope")
        link = proof.get("item")
        row(link, "item field holder operation_ref source_ref", "item")
        require(link["holder"] == owner and link["operation_ref"] == use["operation_ref"]
                and (kind == "collection" or item == link["item"]), "different item, holder or operation")
        token = link["item"]
        if link["field"] == "token":
            require(asset == f"NFT({instance}, {token})" and action == "NFT_TRANSFER_FROM",
                    "different item movement")
        else:
            require(re.fullmatch(r"[a-zA-Z0-9]+", token) and re.fullmatch(r"[a-zA-Z0-9]+", link["field"])
                    and asset == f"LEDGER({instance}, {token}_{link['field']})"
                    and action in ("CUSTODY_DEDUCT", "BALANCE_DEDUCT"), "different item ledger")
    finite = check["test"] == "ge_amount"
    if finite:
        consume = proof.get("consume")
        require(isinstance(consume, dict), "missing matching subtraction", "unconsumed")
        row(consume, "update cell owner grantee version amount source_ref", "consume")
        require(consume["update"] == "subtract", "missing subtraction write", "unconsumed")
        require((consume["owner"], consume["grantee"]) == (owner, grantee),
                "different subtraction keys", "unconsumed")
        require((consume["cell"], consume["version"], consume["amount"]) ==
                (grant["cell"], grant["version"], debit_amount) and amount == debit_amount,
                "subtraction does not cover this quantity", "unconsumed")
    else:
        require("consume" not in proof and (amount is None or amount == debit_amount),
                "inconsistent quantity or update")
    return "finite" if finite else "standing"
