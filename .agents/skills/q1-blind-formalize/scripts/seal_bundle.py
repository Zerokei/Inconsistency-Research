"""Coordinator-only check. Hash the exact, text-only input tree after inspection."""

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path


MARKERS = re.compile(
    r"buggy|fixed|expected[\s_-]*verdict|ground[\s_-]*truth|"
    r"(?<![a-z0-9])(?:safe|suspicious|path_infeasible|pr(?:[\s#_-]*\d+)?|poc|(?-i:GT)|gt(?!\s*\()|[tf][pn]|c\d+|[hml]-\d+)(?![a-z0-9])|"
    r"/(?:pull|commit|issues)/|pull[\s_-]*request|vulnerabilit|漏洞|预期判定|预期结论|"
    r"(?:^|[/\\])(?:\.git|datasets|experiments)(?:[/\\]|$)",
    re.IGNORECASE,
)


# Skip identifiers, and distinguish actual comments from comment-like bytes in strings.
SOL_TEXT = re.compile(
    r"""//[^\r\n]*|/\*[\s\S]*?(?:\*/|\Z)|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'"""
)
ASSESSMENT = re.compile(
    r"\b(?:ground[\s_-]*truth|expected[\s_-]*verdict|verdict|case[\s_-]*id|(?-i:GT))\b[\s\"']*[:=]|"
    r"预期(?:判定|结论)\s*[:：=]",
    re.IGNORECASE,
)
SOURCE_LINE_LINK = re.compile(r"""\b(?P<url>(?i:https?)://[^\s#<>"'`]+)#L[0-9]+(?:-L?[0-9]+)?(?![\w-])""")
COMMENT_LABEL = re.compile(
    r"@(?i:(?:custom:)?audit)\b|漏洞|(?i:\b(?:buggy|fixed[ \t]+here|ground[\s_-]*truth|expected[\s_-]*verdict|"
    r"audit[\s_-]+finding|known[\s_-]+vulnerability)\b)|(?i:\b(?:audit|vulnerability))\s*[:=]|"
    r"(?<![a-zA-Z0-9])(?:GT|TP|TN|FP|FN|SUSPICIOUS|PATH_INFEASIBLE|[CHML]-?\d+)(?![a-zA-Z0-9])|"
    r"^\s*(?i:buggy|fixed|safe)(?:\s+(?i:version|variant))?\s*(?:$|[:=])",
    re.MULTILINE,
)


def scan_solidity(content, location):
    for match in SOL_TEXT.finditer(content):
        token = unicodedata.normalize("NFKC", match.group())
        if token.startswith(("//", "/*")):
            comment = token[2:-2] if token.endswith("*/") and token.startswith("/*") else token[2:]
            comment = re.sub(r"(?m)^[ \t]*\*[ \t]?", "", comment)
            # Keep the URL path and adjacent prose visible to the label check.
            label_text = SOURCE_LINE_LINK.sub(r"\g<url>#", comment)
            if ASSESSMENT.search(comment) or COMMENT_LABEL.search(label_text):
                raise ValueError(f"assessment annotation in {location}")
        elif ASSESSMENT.search(token[1:-1]):
            raise ValueError(f"assessment annotation in {location}")


def decoded_strings(value):
    if isinstance(value, dict):
        for key, entry in value.items():
            yield key
            yield from decoded_strings(entry)
    elif isinstance(value, list):
        for entry in value:
            yield from decoded_strings(entry)
    elif isinstance(value, str):
        yield value


def seal(directory, private_terms):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("input must be a directory, not a link")
    directory = directory.resolve()
    if private_terms.resolve().is_relative_to(directory):
        raise ValueError("keep the private terms outside the input")
    terms = [unicodedata.normalize("NFKC", x.strip()).casefold()
             for x in private_terms.read_text().splitlines() if x.strip()]
    if not terms:
        raise ValueError("supply the identifiers specific to this input")
    records = []

    def scan(value, location):
        value = unicodedata.normalize("NFKC", value)
        folded = value.casefold()
        if MARKERS.search(value) or any(term in folded for term in terms):
            raise ValueError(f"disallowed marker in {location}")

    scan(directory.name, "directory name")
    for path in sorted(directory.rglob("*")):
        name = path.relative_to(directory).as_posix()
        scan(name, name)
        if path.is_symlink() or any(part.startswith(".") for part in path.relative_to(directory).parts):
            raise ValueError(f"link or hidden entry: {name}")
        if path.is_dir():
            continue
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"only standalone regular files are allowed: {name}")
        raw = path.read_bytes()
        content = raw.decode("utf-8")
        if "\0" in content:
            raise ValueError(f"binary input: {name}")
        suffix = path.suffix.casefold()
        if suffix == ".sol":
            scan_solidity(content, name)
        else:
            scan(content, name)
        if suffix == ".json":
            for value in decoded_strings(json.loads(content)):
                scan(value, name)
        records.append([name, hashlib.sha256(raw).hexdigest()])
    if not records:
        raise ValueError("empty input")
    manifest = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode()
    return {"sha256": hashlib.sha256(manifest).hexdigest(), "files": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("private_terms", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(seal(args.directory, args.private_terms), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Input rejected: {error}\n")
