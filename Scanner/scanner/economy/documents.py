import re

def bind(flag, reason):
    if not flag: raise ValueError(reason)

LEX = re.compile(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""")


def document(raw, source_hash, functions, anchors):
    lines = LEX.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m[0].startswith("/") else m[0],
                    raw.decode()).splitlines()
    selected = {f["id"] for n in anchors for f in functions if f["line"] <= n <= f["end"]}
    frontier = set(selected)
    for _ in range(2):
        frontier = {i for f in functions if f["id"] in frontier for i in f["refs"]} - selected
        selected.update(frontier)
    keep = set(anchors)
    keep.update(i for i, line in enumerate(lines, 1) if re.match(r"\s*pragma\s+solidity", line))
    for f in functions:
        if f["id"] in selected:
            keep.update(range(f["line"], f["end"] + 1))
            keep.add(f["header"])
    return dict(file=source_hash[:10], lines=[f"{i} {lines[i-1].strip()}" for i in sorted(keep) if lines[i-1].strip()])


def attach_declarations(packet, sources, indexes, compiler):
    """Bind every visible declaration to the exact bytes from the typed compilation."""
    visible = {}
    for doc in packet["documents"]:
        file = doc["file"]
        if file not in visible:
            matches = [s for s in sources.values() if s["sha256"].startswith(file)]
            bind(len(matches) == 1, "unknown or ambiguous document source: " + file)
            source = matches[0]
            raw = source["text"].encode()
            starts = [0, *(i + 1 for i, byte in enumerate(raw) if byte == 10), len(raw)]
            visible[file] = (source["sha256"], raw, starts, [])
        _, raw, starts, ranges = visible[file]
        numbered = [(int(line), text) for line, text in (s.split(" ", 1) for s in doc["lines"])]
        bind(all(0 < line < len(starts) for line, _ in numbered), "line outside compiled source: " + file)
        if not doc.get("fragment"):
            ranges.extend((starts[line - 1], starts[line]) for line, text in numbered if text.strip())
            continue
        bind(bool(numbered), "empty source fragment")
        first = numbered[0][0]
        bind(all(line == first + i for i, (line, _) in enumerate(numbered)), "noncontiguous source fragment")
        parts = [text.encode() + (b"\r\n" if raw[starts[line]-2:starts[line]] == b"\r\n" else b"\n")
                 for line, text in numbered[:-1]]
        needle = b"".join([*parts, numbered[-1][1].encode()])
        start, end = starts[first - 1], starts[numbered[-1][0]]
        offset = raw.find(needle, start, end)
        bind(offset >= 0 and raw.find(needle, offset + 1, end) < 0, "unbound or ambiguous source fragment")
        ranges.append((offset, offset + len(needle)))

    entry_file, entry_line, entry_signature = packet["observations"]["entry"]
    normalize = lambda signature: re.sub(r"\baddress payable\b", "address", signature)
    entries, files = [], []
    for file, (source_hash, _, _, ranges) in visible.items():
        functions = [f for f in indexes[source_hash]["declarations"]
                     if any(start < f["end_byte"] and f["start_byte"] < end for start, end in ranges)]
        for decl in functions:
            if (file == entry_file and decl["start_line"] == entry_line
                    and normalize(decl["signature"]) == normalize(entry_signature)):
                entries.append(dict(file=file, start_byte=decl["start_byte"]))
        files.append(dict(file=file, source_sha256=source_hash, compiler=compiler, functions=functions))
    bind(len(entries) == 1, "entry not uniquely bound to a visible compiled declaration")
    packet["observations"]["compiler_declarations"] = dict(entry=entries[0], files=files)


