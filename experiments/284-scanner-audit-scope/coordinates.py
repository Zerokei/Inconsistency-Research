"""Post-scan relocation of annotated line spans in exact historical source extracts."""
from collections import defaultdict
from functools import lru_cache
from experiment import ROOT, fingerprint, file_arg, read


@lru_cache(maxsize=256)
def lines(path, sha):
    if fingerprint(path)!=sha: raise ValueError("Source content changed: "+str(path))
    return path.read_bytes().decode("utf-8").splitlines()


def visible(sections, path, start, end):
    return not any(s["start_line"] <= start and end <= s["end_line"] for s in sections.get(path,[]))


def inherited_entries(report, sections):
    # B2 reports both the declaration and the concrete host of inherited public entries.
    # A declaration in a dependency section can still be called on the production host.
    hosts=defaultdict(list)
    for source in report["sources"]:
        if source["role"]=="production": hosts[source["sha256"]].append(source["path"])
    entries=defaultdict(set)
    for item in report["detectors"].get("B2",{}).get("items",[]):
        if item.get("source_mode")!="typed": continue
        for evidence in item["evidence"]:
            host=evidence.get("entryHostLocation")
            if (not host or evidence.get("entryContract")!=item["contract"] or
                    evidence.get("declaringContract") in {None,item["contract"]}): continue
            if (evidence.get("entrySource"),evidence.get("entryLine"))!=(item["source_sha256"],item["line"]): continue
            paths=hosts[host[0]]
            if len(paths)==1 and visible(sections,paths[0],host[1],host[1]):
                entries[item["path"]].add(item["line"])
    return entries


def in_production(sections, inherited, path, start, end):
    return visible(sections,path,start,end) or any(start<=line<=end for line in inherited.get(path,()))


def locate(job, report, case, sections, inherited):
    files=[(f,file_arg(job,"project")/f["path"]) for f in report["sources"] if f["role"]=="production"]
    mapped=defaultdict(list)
    for ref,finding in case["findings"].items():
        for loc in finding["locations"]:
            if loc["role"] not in {"root_cause","entry_point"}: continue
            if any(f["sha256"]==loc["sha256"] for f,_ in files):
                continue
            original=ROOT/case["directory"]/loc["path"]
            if not original.is_file(): continue
            data=lines(original,loc["sha256"])
            first,last=loc["start_line"]-1,loc["end_line"]
            if not 0<=first<last<=len(data): continue
            left,right=max(0,first-3),min(len(data),last+3)
            window=data[left:right]
            if len("".join(t.strip() for t in window))<95 or len(window)<4: continue
            matches=[]
            for f,path in files:
                content=lines(path,f["sha256"])
                for i,line in enumerate(content):
                    if line!=window[0] or content[i:i+len(window)]!=window: continue
                    start,end=i+first-left+1,i+last-left
                    if in_production(sections,inherited,f["path"],start,end):
                        matches.append(dict(path=f["path"],sha256=f["sha256"],start_line=start,end_line=end))
            if len(matches)==1:
                mapped[ref].append({"registered":loc,"scanned":matches[0],"context_lines":len(window)})
    return dict(mapped)
