"""Check every truth-table row of real compiled helper-call expressions."""
import json
import subprocess
from pathlib import Path
from scanner.authorization.extract import Extractor
from scanner.authorization.graph import Graph
from scanner.authorization.rule import classify

HERE = Path(__file__).resolve().parent


def controls():
    source = (HERE / "Control.sol").read_text()
    out = {}
    for variant, code in (("source", source), ("renamed", source.replace("left(", "first(").replace("right(", "second("))):
        p = subprocess.run(["node",str(HERE.parent/"328-instance-evidence-ablation/control.cjs")],
                           input=code, text=True, capture_output=True, check=True)
        compiled = json.loads(p.stdout)
        table = {}
        for row in compiled["rows"]:
            assert row["entry"]["codegen"]
            model = Extractor(row["ir"],row["entry"],compiled["state"],{}, {}, None)
            effect, = [w for w in model.writes if w["k"] == "state_write"]
            method = row["entry"]["signature"].split("(")[0]
            values = {}
            for a in (False,True):
                for b in ((False,True) if method != "same" else (False,)):
                    g = Graph(model,effect,[],"U")
                    for i,bit in enumerate([a] if method == "same" else [a,b]):
                        term = ("pred", f"A{i}")
                        g.path.append(g.predicate(term if bit else ("not",term)))
                    values[f"{int(a)}{int(b)}"] = classify(g.export())["feasible"]
            table[method] = values
        out[variant] = table
    return out


def account_controls():
    from hashlib import sha256
    from study import compile_group, evaluate, ROOT
    text = (HERE/"Accounts.sol").read_text()
    fp = sha256(text.encode()).hexdigest()
    src = "Accounts.sol"
    file = dict(path=src,unit=src,text=text,role="production",sha256=fp,target_scope={"dependency_only_sections":[]})
    group = compile_group([file],{},ROOT/"Scanner/node_modules/solc")
    def host(alias,contract):
        return dict(instance=alias,code_instance=alias,source=src,contract=contract,sha256=fp)
    client,ledger = host("a","Client"),host("b","Accounts")
    fact = dict(instance="a",kind="immutable",member="book",status="known",target="b",target_code=ledger,
                declaration=dict(source=src,contract="Client"),evidence="construction")
    out = evaluate([group],dict(hosts=[client,ledger],reads=[fact]),{src:fp})
    return {r["entry"]["signature"].split("(")[0]:dict(feasible=r["feasible"],risk=r["risk"],
            records=len(r["records"]),record_risks=[x["risk"] for x in r["records"]]) for r in out["receipts"]}
