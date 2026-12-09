"""Offline project-scope regression. The GT table is used only after scanning."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = HERE.parent/"284-scanner-audit-scope"
ALIGN = HERE.parent/"285-target-gt-alignment/alignment.json"
SCANNER = ROOT/"Scanner"

# GT, concrete runtime host, operation names and the previously successful Detector.
TARGETS = [
    ("8","TransactionManager","addLiquidity","E2"),("13","GymSinglePool","depositFromOtherContract","A2"),
    ("18","StableCoinVault","_swap","A1,C1"),("AC-INIT-APOLLO-VAULT-01","ApolloXBscVault","initialize","B1,B3"),
    ("29","NovoNFT","initialize","B1,B2,B3"),("31","Reward","setReward","A2"),("33","Reward","generateReward","A2"),
    ("34","Reward","releaseCoin","A2"),("39","MintableAutoCompundRelockBonus","setToken","B3"),
    ("AC-INIT-FEE-MODEL-OWNER-01","FeeRateModel","initOwner","B1,B2"),("53","Land","_burn","A1"),
    ("82","StakedUSDe","withdraw,redeem","A3"),("86","Controller","distributeStrategyGainLoss","D1"),
    ("91","MinterReconstructed","mint","E3"),("94","LensHandles","approve","A3"),("101","VirtualAccount","payableCall","C1"),
    ("115","RngRelayAuction","rngComplete","A2"),("116","PrizePool","setDrawManager","B1"),
    ("142","USDV","transferTo","E1"),("143","Vader","transferTo","E1"),
    ("AC-LP-COLLATERAL-CONSENT-01","Router","borrowForMember","A1"),("166","VaderPoolV2","mintSynth,mintFungible","E2"),
    ("168","Vault","mintYieldFee","E3"),("169","WalletLibrary","initWallet,initMultiowned","B1"),
]


def read(p):
    return json.loads(p.read_bytes())


def save(p,obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n")


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def cases():
    aligned=read(ALIGN)
    targets={}
    for gt,host,entries,detectors in TARGETS:
        row,= [v for k,v in aligned.items() if k.split("/")[-1]==gt]
        targets[gt]=(set(s.rsplit("/",1)[0] for s in row["findings"]),host,entries.split(","),detectors.split(","))
    return targets


def run_job(output,group,job,detectors):
    folder=output/job["id"]
    folder.mkdir()
    opts=[]
    for k,opt in (("solc","--solc-js"),("build","--config"),("scope","--audit-scope")):
        if job.get(k): opts.extend([opt,str((BASE/job[k]).resolve(strict=True))])
    if group=="formal-c4" and not job.get("solc"):
        profile=read(BASE/job["evidence"])["compiler"]
        version=profile.get("requested")
        if version:
            adapter=ROOT/"experiments/17-generic-expansion-validation/environment/solcjs/node_modules"/("solc-"+version.replace(".","-"))
            if adapter.is_dir() and read(adapter/"package.json")["version"].split("+")[0]==version:
                opts+=["--solc-js",str(adapter)]
    def invoke(command,args):
        proc=subprocess.run([sys.executable,"-m","scanner",command,str((BASE/job["project"]).resolve(strict=True)),*args],
                            cwd=SCANNER,capture_output=True,text=True)
        if proc.returncode not in (0,2):
            raise RuntimeError(proc.stderr)
        return proc
    if group=="deployments":
        prepared=folder/"scope"
        res=invoke("deployment-scope",[*opts,"--output",str(prepared)])
        if res.returncode==0:
            opts[opts.index("--config")+1]=str(prepared/"build.json")
            opts[opts.index("--audit-scope")+1]=str(prepared/"scope.txt")
        elif not (prepared/"provenance.json").is_file():
            raise RuntimeError(res.stderr)
    if job.get("fixture"): opts+=["--audit-fixture",str((BASE/job["fixture"]).resolve(strict=True))]
    with tempfile.TemporaryDirectory() as tmp:
        result=invoke("scan",[*opts,"--detectors",",".join(sorted(detectors)),"--static-only","--output",tmp])
        report=Path(tmp)/"report.json"
        if not report.exists(): raise RuntimeError(result.stderr)
        raw=report.read_bytes()
        (folder/"report.json.gz").write_bytes(gzip.compress(raw,mtime=0))
        report=json.loads(raw)
    assert report["run_config"]["mode"]=="static_only"
    before=list((BASE/"runs"/group/job["id"]).glob("*/final/report.json"))
    if not before: before=list((BASE/"runs"/group/job["id"]).glob("*/initial/report.json"))
    assert len(before)==1,(job["id"],before)
    pin=read(before[0].parents[1]/"pin.json")
    assert sorted((s["path"],s["sha256"]) for s in pin["sources"])==sorted((s["path"],s["sha256"]) for s in report["sources"])
    return job,report,before[0]


def matches(report,host,entries,detectors):
    return [dict(detector=d,entry=r["entry"],path=r["path"],line=r["line"],status=r["status"])
            for d in detectors for r in report["detectors"][d]["items"]
            if r["contract"]==host and r["entry"].split("(")[0] in entries]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    out=args.output.resolve()
    out.mkdir(exist_ok=False)
    targets=cases()
    jobs=[]
    for group in ("deployments","formal-c4"):
        for job in read(BASE/group/"index.json")["jobs"]:
            members=set(c.partition("/")[2] for c in job["cases"])
            relevant={gt for gt,(ids,*_) in targets.items() if members&ids}
            if relevant:
                detectors={d for gt in relevant for d in targets[gt][3]}
                jobs.append((group,job,detectors,relevant))
    ledger={gt:[] for gt in targets}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures=[executor.submit(run_job,out,g,j,ds) for g,j,ds,_ in jobs]
        for (_,_,_,relevant),future in zip(jobs,futures):
            job,report,before=future.result()
            prior=read(before)
            for gt in sorted(relevant):
                _,host,entries,ds=targets[gt]
                ledger[gt].append(dict(job=job["id"],old_report=str(before.relative_to(ROOT)),
                                       before=matches(prior,host,entries,ds),after=matches(report,host,entries,ds)))
    assert len(ledger)==24 and all(ledger.values())
    save(out/"alignment.json",ledger)
    print(f"{sum(any(j['after'] for j in jobs) for jobs in ledger.values())}/{len(ledger)} GT operations have a static candidate in {len(futures)} builds")


if __name__=="__main__":
    main()
