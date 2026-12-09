"""Run structurally distinct positive and negative controls as isolated, independent projects."""
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
SCANNER=HERE.parents[1]/"Scanner"

def controls():
    base=(HERE/"Control.sol").read_text()
    cases={
        "direct":base,
        "renamed_helper":base.replace("samples","readings").replace("AccountBook","Records").replace("stored","lookup"),
        "inline_getter":base.replace("return stored(account);","uint256 prior = samples[account]; return prior;"),
        "branch_only":base.replace("move(who, available);","if (available > 0) { move(who, 7); }"),
        "unconsumed":base.replace("book.remove(who);",""),
        "third_party_receiver":base.replace("move(who, available);","move(msg.sender, available);"),
        "different_debit":base.replace("book.remove(who);","book.remove(msg.sender);"),
        "constant_payment":base.replace("move(who, available);","move(who, 7);"),
        "unbound_instance":base.replace("private book = new AccountBook();","private book; constructor(AccountBook src) { book=src; }"),
        "replaceable_instance":base.replace("function pay(address who)", "function configure(AccountBook src) external {book=src;} function pay(address who)"),
        "public_counter":(HERE.parent/"326-account-clear-probe/Control.sol").read_text(),
    }
    summaries={}
    with TemporaryDirectory() as tmp:
        for case,code in cases.items():
            work=Path(tmp)/case
            work.mkdir()
            source=work/"Input.sol"
            source.write_text(code)
            out=work/"out"
            subprocess.run([sys.executable,"-m","scanner","scan",str(source),"--detectors","E1","--static-only",
                            "--output",str(out)],cwd=SCANNER,check=True,capture_output=True)
            ledger=json.loads((out/"authorization-graphs.json").read_bytes())
            rows={row["entry"]["signature"]: [(d["kind"],d["risk"][0]) for d in row["decisions"]]
                  for row in ledger["entries"]}
            # Rule judgments are only meaningful on actually emitted decisions.
            emitted={name:[risk for kind,risk in records if kind=="redeemable debit"] for name,records in rows.items()}
            summaries[case]={k:v for k,v in emitted.items() if v}
            assert all(not row["limitations"] for row in ledger["entries"])
            expected={"remove(address)":[True],"selfRemove()":[False],"ownedRemove(address)":[False]} if case in ("direct","renamed_helper","inline_getter") else {}
            assert expected==summaries[case],(case,expected,rows)
    return summaries
if __name__=="__main__":
    print(json.dumps(controls()))
