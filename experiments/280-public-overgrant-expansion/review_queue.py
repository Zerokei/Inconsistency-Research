"""Derive the monthly inventory, a time-stratified pilot and stable batches."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from catalog import CAT, HERE, read, write


def batches(items, source):
    ordered=sorted(items,key=lambda r:(r["date"],r["id"]))
    chosen=[]
    projects=set()
    for i in range(10):
        stratum=ordered[i*len(ordered)//10:(i+1)*len(ordered)//10]
        rank=lambda r:sha256(("r257/"+r["id"]).encode()).digest()
        selected=min((r for r in stratum if r["project"] not in projects),key=rank)
        chosen.append(selected["id"])
        projects.add(selected["project"])
    pending=[r["id"] for r in ordered if r["id"] not in chosen]
    return {source+"-pilot":chosen,**{f"{source}-{i//20+1:03}":pending[i:i+20] for i in range(0,len(pending),20)}}


def products():
    c4=read(CAT/"c4-reports.json")
    dhl=read(CAT/"dhl-incidents.json")
    notes=[]
    findings=[]
    completed=Counter()
    for report in c4:
        path=CAT/"reports"/(report["slug"]+".json")
        item=read(path) if path.exists() else {"status":"pending"}
        if item["status"]!="reconciled":
            notes.append({"slug":report["slug"],"status":item["status"]})
            continue
        completed[report["date"][:7]]+=1
        for finding in item["findings"]:
            findings.append(dict(finding,project=report["slug"],date=report["date"]))
    months=[f"{year:04}-{month:02}" for year in range(2024,2027) for month in range(1,13)
            if "2024-10"<=f"{year:04}-{month:02}"<="2026-10"]
    c_counts=Counter(r["date"][:7] for r in c4)
    f_counts=Counter(r["date"][:7] for r in findings)
    d_counts=Counter(r["date"][:7] for r in dhl)
    monthly=[dict(month=m,c4_reports=c_counts[m],c4_reports_reconciled=completed[m],
                  c4_verified_findings=f_counts[m],dhl_source_items=d_counts[m]) for m in months]
    schedule=batches(dhl,"dhl")
    if not notes:
        schedule.update(batches(findings,"c4"))
    return {"monthly":monthly,"unreconciled_reports":notes},schedule


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    monthly,schedule=products()
    for name,value in [("months.json",monthly),("batches.json",schedule)]:
        if args.write:write(CAT/name,value)
        else:assert read(CAT/name)==value,name
    jobs=[j for group in schedule.values() for j in group]
    assert len(jobs)==len(set(jobs)) and len(monthly["monthly"])==25
    print("已分配的来源条目",len(jobs),"目录报告缺口",len(monthly["unreconciled_reports"]))
