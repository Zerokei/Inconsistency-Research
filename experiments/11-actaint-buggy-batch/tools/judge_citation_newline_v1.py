"""Lossless end-of-line citation compatibility over binary/local-read v5.

No new source, changed line range, inferred quotation or model retry is allowed.
Raw model responses stay untouched; a separately recorded effective reply may
omit a final line terminator that the legacy splitlines/join validator removes.
"""
from copy import deepcopy
import hashlib
import json

import judge_local_read_v5 as parent


def response_sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def normalize(reply, sources, audit):
    try:
        parent.validate_read_screening(reply, sources, audit)
        return reply, []
    except ValueError as error:
        if str(error) != "Citation quote does not occur in the claimed source lines":
            raise
    fixed = deepcopy(reply)
    by_path = {s["path"]: s["text"] for s in sources}
    changes = []
    for n, evidence in enumerate(fixed["source_evidence"]):
        text = by_path[evidence["source_path"]]
        lo, hi = evidence["start_line"], evidence["end_line"]
        joined = "\n".join(text.splitlines()[lo - 1:hi])
        quote = evidence["quote"]
        if quote in joined:
            continue
        raw_lines = "".join(text.splitlines(keepends=True)[lo - 1:hi])
        suffix = "\r\n" if quote.endswith("\r\n") else "\n"
        if not quote.endswith(suffix) or quote not in raw_lines or not quote[:-len(suffix)] \
                or quote[:-len(suffix)] not in joined:
            raise ValueError("Citation mismatch is not an exact terminal-newline-only difference")
        evidence["quote"] = quote[:-len(suffix)]
        changes.append({"evidence_index": n, "source_path": evidence["source_path"],
            "start_line": lo, "end_line": hi, "removed": repr(suffix),
            "original_quote_sha256": hashlib.sha256(quote.encode()).hexdigest(),
            "effective_quote_sha256": hashlib.sha256(evidence["quote"].encode()).hexdigest()})
    if not changes:
        raise ValueError("No terminal-newline compatibility change was available")
    parent.validate_read_screening(fixed, sources, audit)
    return fixed, changes


class LocalReadJudge(parent.LocalReadJudge):
    def __call__(self, stage, payload):
        try:
            return super().__call__(stage, payload)
        except ValueError as error:
            if stage != "screen" or str(error) != "Citation quote does not occur in the claimed source lines":
                raise
            prefix = self.output / "calls" / f"{self.attempted:04d}"
            meta = json.loads(prefix.with_suffix(".cli-meta.json").read_text())
            raw_path = prefix.with_suffix(".codex-reply.json")
            envelope = json.loads(raw_path.read_text())
            if meta.get("status") != "completed" or envelope.get("ok") is not True:
                raise
            original = json.loads(envelope["content"])
            fixed, changes = normalize(original, self.sources, prefix.with_suffix(".source-reads.jsonl"))
            parent.parent._new_json(prefix.with_suffix(".citation-format-recovery.json"), {
                "protocol_id": "actaint-citation-newline-v1", "new_model_calls": 0,
                "raw_reply_sha256": parent.parent.digest(raw_path),
                "original_response_sha256": response_sha(original),
                "effective_response_sha256": response_sha(fixed), "changes": changes})
            parent.parent._new_json(prefix.with_suffix(".parsed.json"), fixed)
            return fixed
