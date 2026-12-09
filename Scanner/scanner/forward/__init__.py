"""Forwarding paths followed by the fixed-prefix proof from rule 71."""
from . import selectors, v4
from ..source import canonical, digest


def paths(files, scope_id=None, bundles=None, typed_context=None):
    units = {f["sha256"]: v4.abi.Source(f["sha256"], f["text"]) for f in files}
    if typed_context is not None:
        # Files with identical bytes may import different definitions. Use a
        # shape only when every copy carrying that fingerprint agrees.
        by_hash = {}
        for f in files:
            by_hash.setdefault(f["sha256"], []).append(typed_context["structs"].get(f["path"], {}))
        for sha, tables in by_hash.items():
            units[sha].unit.structs = {
                key: shape for key, shape in tables[0].items()
                if all(table.get(key) == shape for table in tables)
            }
    source_paths = {f["sha256"]: [f["path"]] for f in files}
    partitions = [tuple(sorted(units))] if bundles is None else sorted({tuple(sorted(g)) for g in bundles})
    readers = [(set(group), selectors.Analysis([units[h] for h in group], source_paths)) for group in partitions]
    graphs = [v4.Graph([units[h] for h in group]) for group in partitions]
    retained = {}
    project = scope_id or ""
    for f in files:
        if typed_context is None and f["role"] != "production":
            continue
        sha = f["sha256"]
        for index, item in enumerate(units[sha].unit.functions):
            fn = item["fn"]
            if (item["decl_kind"] != "contract" or fn["kind"] in {"constructor","modifier"} or fn["readonly"]
                    or fn["visibility"] not in {"public","external"}):
                continue
            declaration = item["declaration"]
            if typed_context is None:
                if (f["contracts"] is not None and declaration not in f["contracts"]
                        or any(s["start_line"] <= fn["start_line"] and fn["end_line"] <= s["end_line"]
                               for s in f["target_scope"]["dependency_only_sections"])):
                    continue
                hosts = [None]
            else:
                byte = len(f["text"][:fn["start_offset"]].encode())
                hosts = typed_context["entries"].get(f["path"], {}).get(str(byte), [])
                if not hosts:
                    continue
            entry = {k:fn[k] for k in ("signature","start_line","end_line","start_offset","end_offset")}
            fingerprint = digest(f["text"][fn["start_offset"]:fn["end_offset"]].encode())
            candidate = digest(("exp71/candidate-v1|" + "|".join((project,declaration,fingerprint))).encode())
            entry.update(declaration=declaration,candidate_key=candidate,project=project,source_sha256=sha)
            local = [
                {**{k:w[k] for k in ("selector","target_constraints","target_sources")},
                 "call":{**w["call"],"source_sha256":sha},
                 "call_path":[dict(frame,source_sha256=sha) for frame in w["call_path"]]}
                for w in v4.v3._entry_evidence(units[sha].unit,index,False)
            ]
            node = (sha,index)
            for graph in graphs:
                if node in graph.reaches_boundary:
                    local.extend(graph.cross_paths(node))
            for witness in local:
                call = witness["call"]
                required = {frame["source_sha256"] for frame in witness["call_path"]}
                proofs = [analyzer.prove_call(call["source_sha256"],call["declaration"],
                          call["function"],call["start_offset"]) for group,analyzer in readers if required <= group]
                if proofs and all(proofs) and selectors.Analysis.agree([proof.prefix for proof in proofs]):
                    continue
                for host in hosts:
                    inherited = host and (host["path"] != f["path"] or host["contract"] != declaration)
                    key = digest(canonical([candidate,host])) if inherited else candidate
                    record = dict(entry=entry,witness=witness)
                    if inherited:
                        record["runtime_host"] = host
                    identity = digest(canonical(record))
                    row = dict(path=f["path"],contract=host["contract"] if host else declaration,entry=fn["signature"],
                               line=fn["start_line"],id=identity,candidate=key,witness=witness)
                    if inherited:
                        row["runtime_host"] = host
                    retained[identity] = row
    return [retained[k] for k in sorted(retained)]


def group_candidates(rows):
    groups = {}
    for row in rows:
        # Merged entries must describe the same instance and deployment phase.
        key = (row["candidate"], canonical(row.get("instance_state")))
        groups.setdefault(key, []).append(row)
    output = []
    for group in groups.values():
        paths = sorted(((p,row) for row in group for p in row["evidence"]["paths"]), key=lambda tied:tied[0]["id"])
        chosen = next((row for proof,row in paths if proof["proof"]["status"] == "conditional"),paths[0][1])
        item = {**chosen,"evidence":{"paths":[p for p,_ in paths]},
                "other_locations":[{"path":r["path"],"line":r["line"]} for r in group if r is not chosen]}
        packets = [r for r in group if "downstream" in r]
        if packets:
            # Each site retains its witness and runtime instance. One unresolved
            # site must remain visible even when another equivalent entry is complete.
            sites = {canonical(site):site for r in packets for site in r["downstream"]["sites"]}
            item["downstream"] = {**packets[0]["downstream"], "sites":list(sites.values()),
                                  "complete":all(r["downstream"]["complete"] for r in packets)}
            item["downstream_documents"] = [doc for r in packets for doc in r["downstream_documents"]]
        if "task" in chosen:
            entry = chosen["task"]["observations"]["entry"]
            references = dict.fromkeys(
                (frame["source_sha256"][:10],frame["line"]) for p,_ in paths if p["proof"]["status"]=="conditional"
                for frame in [*p["witness"]["call_path"],p["witness"]["call"]])
            for proof, row in paths:
                if "runtime_host" in proof and proof["proof"]["status"] == "conditional":
                    for ref in row["task"]["observations"]["related_lines"]:
                        references[tuple(ref)] = None
            files = dict.fromkeys([entry[0], *(h for h,_ in references)])
            docs = {}
            for r in group:
                for doc in r.get("task",{}).get("documents",[]):
                    lines = docs.setdefault(doc["file"],{})
                    for line in doc["lines"]:
                        number = int(line.split(" ",1)[0])
                        if number in lines and lines[number] != line:
                            raise ValueError("Conflicting source lines under the same file fingerprint")
                        lines[number] = line
            item["task"] = {"question":chosen["task"]["question"],
                            "observations":{"entry":entry,"related_lines":[list(ref) for ref in references]},
                            "documents":[{"file":h,"lines":[docs[h][n] for n in sorted(docs[h])]} for h in files]}
        output.append(item)
    return output
