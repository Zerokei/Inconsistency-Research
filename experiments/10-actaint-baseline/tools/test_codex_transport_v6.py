"""Judge v6 transport tests with a mocked CLI; never invoke model inference."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import codex_transport_v6 as transport

MESSAGES = [{"role": role, "content": text} for role, text in (("system", "SYSTEM"), ("user", "SOURCE"), ("assistant", "FORMAT"))]
SETTINGS = {"model": "gpt-6-astra", "reasoning_effort": "high", "max_requests": 4, "request_timeout_seconds": 2}
SCHEMA = {"type": "object", "properties": {"decision": {"type": "string"}}, "required": ["decision"], "additionalProperties": False}


class CodexTransportV6Tests(unittest.TestCase):
    def test_legacy_reuse_provenance_hashes_exact_frozen_bytes(self):
        prompts = Path(__file__).resolve().parents[1] / "evaluation" / "prompts"
        provenance = json.loads((prompts / "legacy-reuse-v3.json").read_text())
        for rubric in ("strict", "lenient"):
            row = provenance["rubrics"][rubric]
            legacy_bytes = (prompts / row["legacy_rubric_file"]).read_bytes()
            combined_bytes = (prompts / row["combined_prompt_file"]).read_bytes()
            self.assertTrue(combined_bytes.startswith(legacy_bytes))
            self.assertEqual(hashlib.sha256(legacy_bytes).hexdigest(), row["legacy_prompt_sha256"])
            self.assertEqual(
                hashlib.sha256(combined_bytes[len(legacy_bytes):]).hexdigest(),
                row["interface_adapter_sha256"],
            )

    def test_schema_argument_hash_and_request_content_are_preserved(self):
        expected_schema = (json.dumps(SCHEMA, ensure_ascii=False, indent=2) + "\n").encode()
        expected_hash = hashlib.sha256(expected_schema).hexdigest()

        def fake_cli(args, **kwargs):
            self.assertEqual(kwargs["input"], "SOURCE\n\nFORMAT")
            self.assertIn("--output-schema", args)
            schema_path = Path(args[args.index("--output-schema") + 1])
            self.assertEqual(schema_path.read_bytes(), expected_schema)
            final = Path(args[args.index("--output-last-message") + 1])
            final.write_text('{"decision":"matched"}')
            kwargs["stdout"].write(json.dumps({"type": "turn.started"}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "item.completed", "item": {"type": "agent_message"}}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 11, "output_tokens": 7}}) + "\n")
            return subprocess.CompletedProcess(args, 0)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "0001.codex-job.json"
            original = {"number": 1, "payload": {"messages": MESSAGES}, "output_schema": SCHEMA}
            original_bytes = json.dumps(original).encode()
            job.write_bytes(original_bytes)
            with patch.object(transport.subprocess, "run", side_effect=fake_cli):
                transport.run_job(job, SETTINGS, root)
            self.assertEqual(job.read_bytes(), original_bytes)
            reply = json.loads((root / "0001.codex-reply.json").read_text())
            self.assertTrue(reply["ok"])
            self.assertEqual(reply["output_schema_sha256"], expected_hash)
            meta = json.loads((root / "0001.cli-meta.json").read_text())
            self.assertEqual(meta["output_schema_sha256"], expected_hash)

    def test_missing_schema_fails_closed_without_running_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "0001.codex-job.json"
            job.write_text(json.dumps({"number": 1, "payload": {"messages": MESSAGES}}))
            with patch.object(transport.subprocess, "run") as cli:
                transport.run_job(job, SETTINGS, root)
            cli.assert_not_called()
            reply = json.loads((root / "0001.codex-reply.json").read_text())
            self.assertFalse(reply["ok"])
            self.assertEqual(reply["error_type"], "ValueError")

    def test_command_schema_argument_is_optional_for_compatibility(self):
        args = transport.command("gpt-6-astra", "high", Path("/tmp"), Path("/tmp/system"), Path("/tmp/final"))
        self.assertNotIn("--output-schema", args)


if __name__ == "__main__":
    unittest.main()
