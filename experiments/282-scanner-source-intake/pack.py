"""Persist pinned source inputs. Only registered, hash-identical declarations may be targets."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path, PurePosixPath
import gzip
import json
import os
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STORE = ROOT / "datasets/scanner_inputs/r405"
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
COMMENTS = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")
DECL = re.compile(r"\b(?:abstract\s+)?(contract|library|interface)\s+([a-zA-Z_$][\w$]*)")
MARKER = re.compile(r"^\s*//(?!/)(?:\s*(?:File\s*:?)\s+([^\n]+?\.sol)|\s*([@\w./+-]+\.sol)|[^\n]*?\(([@\w./+-]+\.sol)\))[ \t]*\r?$", re.M)
AUX_PATH = re.compile(r"(?:^|/)(?:tests?|mocks?|fixtures?|pocs?|exploits?|harness(?:es)?|scripts?|examples?|deploy(?:ments?)?|node_modules|vendor|forge-std|ds-test|@openzeppelin)(?:/|$)|\.t\.sol$", re.I)
AUX_NAME = re.compile(r"^(?:I?Mock|Test|Harness|PoC|Exploit)(?:[A-Z0-9_]|$)|(?:Mock|Harness|Test|PoC|Exploit)(?:V?\d*)$")
BLOCK_FLAGS = {"reconstructed", "public-reproduction", "report-excerpt"}


def digest(raw):
    return sha256(raw).hexdigest()


def unit_name(value):
    value = str(value)
    p = PurePosixPath(value)
    if (not value.endswith(".sol") or p.is_absolute() or ".." in p.parts or str(p) != value
            or "\\" in value or ":" in value or any(ord(ch) < 32 for ch in value)):
        raise ValueError(f"Invalid source unit: {value!r}")
    return value


def atomically(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == data:
        return
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def blob(sha):
    if not re.fullmatch("[0-9a-f]{64}", sha):
        raise ValueError("Invalid object digest")
    return STORE / "objects" / sha[:2] / (sha + ".gz")


def read_blob(sha):
    raw = gzip.decompress(blob(sha).read_bytes())
    if digest(raw) != sha:
        raise ValueError(f"Source object changed: {sha}")
    return raw


def write_json(path, value):
    atomically(path, (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode())


@lru_cache(maxsize=1)
def frozen_rows():
    from_dir = HERE.parent / "281-scanner-source-readiness"
    p = json.loads((from_dir / "manifest.json").read_bytes())
    def snapshot(name):
        descriptor = p["snapshots"][name]
        raw = gzip.decompress((from_dir / descriptor["snapshot"]).read_bytes())
        if digest(raw) != descriptor["sha256"]:
            raise ValueError("Frozen registry changed")
        return json.loads(raw)
    records = {}
    for row in snapshot("datasets/manifest.json")["cases"]:
        if Path(row["directory"]).parent.name == "test_cases":
            records[("test_cases", row["case_id"])] = {s["path"]: s for s in row["source_files"]}
    archive = "experiments/280-public-overgrant-expansion/catalog/registry-at-freeze-r404.json.gz"
    compressed = (ROOT / archive).read_bytes()
    if digest(compressed) != p["inputs_sha256"][archive]:
        raise ValueError("Changed source registry at transfer")
    previous = {r["case_id"]: r for r in json.loads(gzip.decompress(compressed))["cases"]}
    for r in snapshot("datasets/pending_review/manifest.json")["cases"]:
        old = previous[r["case_id"]]
        records[("pending_review", r["case_id"])] = {
            str(Path(r["directory"]) / Path(s["path"]).relative_to(old["directory"])): s for s in old["source_files"]}
    return records


def declarations(raw):
    text = raw.decode()
    markers = [(m.end(), next(x for x in m.groups() if x)) for m in MARKER.finditer(text)]
    clean = COMMENTS.sub(lambda m: " " * len(m.group()), text)
    result = {}
    for match in DECL.finditer(clean):
        section = next((name for offset, name in reversed(markers) if offset <= match.start()), "")
        result[match[2]] = (match[1], section)
    return result


def target_names(unit, path, raw, record, requested):
    scope = require_scope_coverage(raw, record.get("target_scope"))
    sections = scope["dependency_only_sections"] if scope else []
    blocked = {name for row in sections for name in row["contracts"]}
    found = declarations(raw)
    origin = str(record.get("source_origin", ""))
    blocked_path = AUX_PATH.search(unit) or AUX_PATH.search(path.split("/buggy/", 1)[-1])
    exception = json.loads((HERE/"scope-exceptions.json").read_bytes()).get(path, {})
    reviewed = (exception.get("sha256") == digest(raw) and requested
                and sorted(requested) == exception.get("declarations"))
    if (blocked_path and not reviewed) or BLOCK_FLAGS.intersection(record.get("source_flags", [])):
        return [], sections, "registered_auxiliary"
    eligible = [name for name, (kind, section) in found.items()
                if kind != "interface" and name not in blocked and not AUX_NAME.search(name)
                and not AUX_PATH.search(section.replace("\\", "/"))]
    if requested is not None:
        names = sorted(set(requested))
        if any(n not in eligible for n in names):
            return [], sections, "explicit_declaration_requires_review"
        return names, sections, "explicit_declarations" if names else "dependency_only"
    if not eligible:
        return [], sections, "dependency_only"
    stems = {PurePosixPath(v).name.split(".")[0] for v in [unit, path, origin]}
    matches = [n for n in eligible if n in stems]
    if len(matches) == 1:
        return matches, sections, "registered_filename"
    if len(eligible) == 1:
        return eligible, sections, "single_registered_declaration"
    return [], sections, "ambiguous_production_declarations"


def emit(layer, case_id, bundle_id, *, sources, targets, provenance, remappings=(),
         settings=None, compiler=None, contracts=None, sections=None):
    if layer not in ("test_cases", "pending_review") or not all(ID.fullmatch(v) for v in (case_id, bundle_id)):
        raise ValueError("Invalid bundle identity")
    registry = frozen_rows()[(layer, case_id)]
    units = {unit_name(n): v if isinstance(v, bytes) else v.encode() for n, v in sources.items()}
    if not units or not set(targets) <= units.keys() or (contracts and not set(contracts) <= targets.keys()):
        raise ValueError("Invalid source/target scope")
    hashes = {n: digest(v) for n, v in units.items()}
    names, bound_sections, decisions, bindings = {}, {}, {}, {}
    for n, target in targets.items():
        p = Path(target)
        rel = str(p.relative_to(ROOT) if p.is_absolute() else p)
        s = registry.get(rel)
        if not s or s["sha256"] != hashes[n] or digest((ROOT / rel).read_bytes()) != hashes[n]:
            raise ValueError(f"Target outside frozen case or changed bytes: {n}, {rel}")
        bindings[n] = rel
        selected, rows, reason = target_names(n, rel, units[n], s, (contracts or {}).get(n))
        decisions[n] = reason
        if selected:
            names[n] = selected
            if rows:
                bound_sections[n] = [{**r, "section_sha256": r["sha256"], "sha256": hashes[n]} for r in rows]
    if sections and sections != bound_sections:
        raise ValueError("Cannot override frozen dependency-only sections")
    settings = {k:v for k,v in (settings or {}).items() if k in ("optimizer","viaIR","evmVersion","libraries")}
    config = {"production": sorted(names), "contracts": names, "dependencies": sorted(set(units)-set(names)),
              "dependency_only_sections": bound_sections, "remappings": list(remappings), "compiler_settings": settings}
    for n, raw in units.items():
        obj = blob(hashes[n])
        if not obj.exists():
            atomically(obj, gzip.compress(raw, compresslevel=6, mtime=0))
    result = {"schema":1,"registry_version":405,"layer":layer,"case_id":case_id,"bundle_id":bundle_id,
              "compiler":compiler,"sources":hashes,"registered_sources":bindings,"decisions":decisions,
              "config":config,"provenance":provenance}
    output = STORE / layer / case_id / (bundle_id + ".json")
    write_json(output, result)
    return output
