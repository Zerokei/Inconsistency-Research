"""Join verified historical deployments to the original project with Scanner's scope assembler."""
import argparse
import gzip
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

from historical import CASES, HERE, NAMES, PROJECTS, ROOT, binding, read
from inputs import canonical, digest, export, imports, installed_compiler, new_directory, save
from scanner import project_scope
from scanner.source import load_audit_scope, read_project

ORIGINAL = {"alp":"ALP / StableCoinVault", "novo":"NOVO", "dodo":"DODO VendingMachine"}


def freeze(key, dest):
    archived = runpy.run_path(str(HERE.parent / "291-project-audit-scope/projects.py"))
    project = ORIGINAL[key]
    jobs = archived["inventory"]()[project]["project"]
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        builds, origins = [], {}
        for i, job in enumerate(sorted(jobs, key=lambda j: j["id"]), 1):
            name = f"b{i:02d}"
            record, proof = archived["effective"](job, stage, name)
            builds.append(project_scope.read_build(record, stage))
            origins[name] = proof
        for tag, name in NAMES.items():
            if tag.split("-")[0] != key:
                continue
            member = PROJECTS / "members" / name
            work = stage / name
            export(member, work)
            meta = read(member / "provenance.json")
            _, rows, settings, config_hash = read_project(work / "project", work / "build.json", load_audit_scope(work / "scope.txt"))
            builds.append(dict(id=name, compiler=meta["compiler"], config_sha256=config_hash,
                               settings=settings, sources=rows, role="production"))
            origins[name] = {"member": "members/" + name, "provenance_sha256":digest((member / "provenance.json").read_bytes())}
        combined = stage / "joined"
        combined.mkdir()
        summary = project_scope.assemble(builds, combined)
        scope = (combined / "scope.txt").read_bytes()
        profiles = []
        for p in summary["analysis_profiles"]:
            profiles.append(dict(**p, build_sha256=digest((combined / p["config"]).read_bytes()),
                                 soljson_sha256=digest((installed_compiler(p["compiler"]) / "soljson.js").read_bytes())))
        _, rows, settings, _ = read_project(combined / "project", combined / "build.json", load_audit_scope(combined / "scope.txt"))
        sources = {s["path"]:s["text"] for s in rows}
        graph = {p:dict(imports(p, text, settings["remappings"])) for p, text in sources.items()}
        blob = gzip.compress(canonical(sources), mtime=0)
        with new_directory(dest) as out:
            (out / "sources.json.gz").write_bytes(blob)
            (out / "scope.txt").write_bytes(scope)
            for p in profiles:
                (out / p["config"]).write_bytes((combined / p["config"]).read_bytes())
            save(out / "provenance.json", dict(schema="scanner-project-input/v1",
                 compiler=profiles[0]["compiler"], profiles=profiles,
                 origin={"project":project, "historical_binding":binding(key, HERE / "archive"), "members":origins},
                 scope_sha256=digest(scope), build_sha256=profiles[0]["build_sha256"], sources_archive_sha256=digest(blob),
                 compilation={"mode":"per_deployment", "graph_sha256":digest(canonical(graph))},
                 sources={s["path"]:dict(sha256=s["sha256"], role=s["role"], imports=graph[s["path"]],
                     origins=[{"build":n,"source_unit":p,"production":m["role"]=="production" and ref["role"]=="production"}
                              for n,m in summary["builds"].items()
                              for p,ref in m["sources"].items() if ref["path"] == s["path"]]) for s in rows}))
            export(out, stage / "readback")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("project", choices=CASES)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    freeze(args.project, args.output)
