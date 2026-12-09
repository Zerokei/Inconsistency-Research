import json
from pathlib import Path
from .documents import bind
RULES=json.loads((Path(__file__).parent.parent/"config/bindings.json").read_text())
def obligation(candidate):
    spec = RULES[candidate["kind"]]
    values = {"effect": candidate["effect"], "action": spec["action"]}
    for key, path in spec.items():
        if key == "action":
            continue
        value = candidate
        for field in path.split("."):
            value = value[field]
        bind(isinstance(value, str) and value.strip(), "empty binding: " + path)
        values[key] = value
    return values


def project(effect, host):
    """Static operands retain their original frame and measurement semantics."""
    kind = effect["kind"]
    executor = effect.get("receiver", host)
    authority = f"{executor} 对该权益的分配政策（具体授权主体待源码绑定）"
    if kind in {"allowance", "external_allowance"}:
        if kind == "allowance":
            holder, recipient = effect["keys"]
            account = effect["ledger"]
        else:
            holder, recipient = host, effect["beneficiary"]
            account = f"{executor}.allowance"
        return dict(beneficiary=recipient, executor=executor, account=account, authority=holder,
                    amount=effect["value"], measure="额度写入值，实际增加量取决于原额度")
    if kind == "balance":
        recipient, = effect["keys"]
        return dict(beneficiary=recipient, executor=executor, account=effect["ledger"], authority=authority,
                    amount=effect["value"], measure={"=":"余额写入值，净增量依赖原余额",
                                                    "+=":"余额加项，单位由账本定义"}[effect["operation"]])
    if kind == "share_deposit":
        return dict(beneficiary=effect["beneficiary"], executor=executor, account=f"{executor}.shares",
                    authority=f"归属本次出资的主体及 {executor} 的份额分配政策（出资归属待绑定）",
                    amount=f"return {effect['receiver']}.deposit({effect['value']}, {effect['beneficiary']})",
                    measure=f"返回值为候选份额数量，投入资产数量表达式为 {effect['value']}")
    if kind in {"external_issuance", "issuance_event_with_storage_write"}:
        return dict(beneficiary=effect["beneficiary"], executor=executor, account=f"{executor}.issuance",
                    authority=authority, amount=effect.get("value") or effect["token_or_amount"],
                    measure="发行参数，须从实现辨别数量或 token ID")
    raise ValueError(f"Unrecognized credit operand: {kind}")


def candidates(packet):
    effects = packet["effects"]
    result = []
    for effect in effects:
        # Corroboration inside one function and for the same recipient. An event does
        # not certify another positive delta. All original observations remain visible.
        if effect["kind"] == "issuance_event_with_storage_write" and any(
            e["kind"] == "balance" and e["document"] == effect["document"] and
            e["keys"] == [effect["beneficiary"]] for e in effects
        ):
            continue
        result.append(dict(effect="effect:" + str(len(result) + 1), kind="entitlement_credit",
                           caller="msg.sender（外层入口）", source=effect,
                           **project(effect, packet["host"])))
    return result


def documents(packet, sources):
    out = []
    for key, frag in packet["documents"].items():
        start = frag["line"]
        code = frag["code"].splitlines()
        raw = sources[frag["unit"]]
        # AST fragments start/end at token boundaries within a source line.
        block = "\n".join(raw[start - 1:start - 1 + len(code)])
        bind("\n".join(code) in block, "archived source excerpt changed: " + key)
        out.append(dict(file=frag["unit"], fragment=key, contract=frag["contract"],
                        signature=frag["signature"], lines=[f"{start+i} {s}" for i,s in enumerate(code)]))
    return out


