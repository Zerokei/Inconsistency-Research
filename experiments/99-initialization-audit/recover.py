"""Separate replay for model output truncation. Preserve all first-pass observations."""
import argparse
from freeze import HERE, read, save, digest
import taint
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["prepare","run"])
    action=parser.parse_args().action
    dest=HERE/"budget-replay"
    if action=="prepare":
        m=read(HERE/"manifest.json")
        tasks=read(HERE/"inputs.json")
        replay={}
        for k,v in tasks.items():
            r=read(HERE/"receipts"/(k+".json"))
            if r["status"]=="started":
                raise ValueError("First pass still running")
            if r.get("response",{}).get("incomplete_details")=={"reason":"max_output_tokens"}:
                replay[k]=v
        dest.mkdir(exist_ok=True)
        for f in ("taint.py","prompt.txt"):
            target=dest/f
            if not target.exists():
                target.write_bytes((HERE/f).read_bytes())
            assert digest(target)==m["artifacts"][f]
        save(dest/"inputs.json",replay)
        save(dest/"manifest.json",dict(m,output_cap=16000,budget=len(replay),artifacts=dict(m["artifacts"],**{"inputs.json":digest(dest/"inputs.json")}),parent=digest(HERE/"manifest.json")))
        print(len(replay))
    else:
        import sys
        sys.argv=sys.argv[:1]
        taint.HERE=dest
        taint.main()
if __name__=="__main__":
    main()
