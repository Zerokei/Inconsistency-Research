"""Build Solidity import closures from already pinned source trees, without edits."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strip_comments(text):
    pattern = r'''("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|//[^\n]*|/\*.*?\*/'''
    return re.sub(pattern, lambda m: m.group(1) if m.group(1) else ''.join('\n' if c == '\n' else ' ' for c in m.group()), text, flags=re.S)


def imports(text):
    # Parse import declarations while treating Solidity strings as opaque tokens.
    # This handles all three import forms, including `import "x" as X;`, and
    # avoids matching words that merely occur in comments or string literals.
    source = strip_comments(text)
    found = []
    i = 0
    n = len(source)
    while i < n:
        if source[i] in "\"'":
            quote = source[i]
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                elif source[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
            continue
        if source.startswith("import", i) and (i == 0 or not (source[i - 1].isalnum() or source[i - 1] in "_$")) and (i + 6 == n or not (source[i + 6].isalnum() or source[i + 6] in "_$")):
            start = i + 6
            j = start
            literals = []
            while j < n and source[j] != ";":
                if source[j] in "\"'":
                    quote = source[j]
                    j += 1
                    value = []
                    while j < n:
                        if source[j] == "\\" and j + 1 < n:
                            value.extend((source[j], source[j + 1]))
                            j += 2
                        elif source[j] == quote:
                            j += 1
                            break
                        else:
                            value.append(source[j])
                            j += 1
                    literals.append("".join(value))
                else:
                    j += 1
            if j < n and source[j] == ";" and literals:
                found.append(literals[-1])
                i = j + 1
                continue
        i += 1
    return found


def safe_name(name):
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or '\\' in name or p.as_posix() != name:
        raise ValueError('Unsafe logical source path')
    return name


def build(job, output):
    registered = Path(job['registered_path']).resolve(strict=True)
    if sha(registered) != job['registered_sha256']:
        raise ValueError('Registered source changed')
    key = job['key']
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', key):
        raise ValueError('Unsafe context key')
    entry = safe_name(job['entrypoint'])
    upstream = Path(job['upstream_path']).resolve(strict=True) if job.get('upstream_path') else None
    if upstream and registered.read_bytes() != upstream.read_bytes():
        if registered.read_bytes().rstrip(b'\r\n') != upstream.read_bytes().rstrip(b'\r\n'):
            raise ValueError('Registered source differs from repository beyond trailing newlines')
        binding = 'identical_except_trailing_newlines; registered bytes preserved'
    else:
        binding = 'byte_exact' if upstream else 'standalone_registered_source'
    directory = output / key / 'src'
    directory.mkdir(parents=True, exist_ok=False)
    aliases = job.get('aliases', [])
    seen = {};missing = [];used = set();queue = [(entry, registered, upstream)]
    while queue:
        logical, source, original = queue.pop(0)
        safe_name(logical)
        h = sha(source)
        if logical in seen:
            if seen[logical] != h:
                raise ValueError('Different dependency bytes collide at one source path')
            continue
        if source.is_symlink():
            raise ValueError('Symlink source is forbidden')
        target = directory / logical;target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target);seen[logical] = h
        for spec in imports(source.read_text()):
            if spec.startswith('.'):
                child_logical = posixpath.normpath(posixpath.join(posixpath.dirname(logical), spec))
                child_source = (original.parent / spec).resolve() if original else None
            else:
                match = next((a for a in sorted(aliases,key=lambda a:len(a['prefix']),reverse=True) if spec.startswith(a['prefix'])),None)
                if match:
                    used.add(match['prefix']); suffix=spec[len(match['prefix']):]
                    child_logical=posixpath.normpath(match['target']+suffix)
                    child_source=(Path(match['physical_root'])/suffix).resolve()
                else:
                    child_source=None;child_logical=spec
            try:
                safe_name(child_logical)
            except ValueError:
                missing.append({'importer':logical,'import':spec,'reason':'path escapes context'});continue
            if child_source is None or not child_source.is_file():
                missing.append({'importer':logical,'import':spec,'reason':'no verified source mapping'});continue
            # Repository and package paths are approved only within this experiment's caches.
            cache = Path(__file__).resolve().parents[1]/'.runtime/dependencies'
            if not child_source.is_relative_to(cache.resolve()):
                raise ValueError('Dependency escapes pinned cache workspace')
            queue.append((child_logical,child_source,child_source))
    return {**{k:v for k,v in job.items() if k!='aliases'},'upstream_binding':binding,
            'source_dir':str(directory),'entrypoint':entry,'files_sha256':dict(sorted(seen.items())),
            'remappings':[a['prefix']+'='+a['target'] for a in aliases if a['prefix'] in used],
            'missing':missing,'closure_complete':not missing,'compiled':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    if args.report.exists():raise FileExistsError('Use a new context report')
    rows=[build(job,args.output) for job in json.loads(args.plan.read_text())]
    args.report.write_text(json.dumps({'schema_version':1,'contexts':rows},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'contexts':len(rows),'complete':sum(r['closure_complete'] for r in rows),'files':sum(len(r['files_sha256']) for r in rows)}))


if __name__=='__main__':main()
