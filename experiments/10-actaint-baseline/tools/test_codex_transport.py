"""CLI/file bridge tests use synthetic events only; no subscription inference."""

import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

import codex_transport
from file_bridge import forward


MESSAGES = [{"role": role, "content": text} for role, text in (("system", "SYSTEM"), ("user", "SOURCE"), ("assistant", "FORMAT"))]
SETTINGS = {"model": "gpt-6-luna", "reasoning_effort": "high", "max_requests": 4, "request_timeout_seconds": 2}


class CodexTransportTests(unittest.TestCase):
    def test_cli_job_preserves_content_and_keeps_api_secrets_out(self):
        def fake_cli(args, **kwargs):
            self.assertEqual(kwargs["input"], "SOURCE\n\nFORMAT")
            self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
            self.assertIn("--ignore-user-config", args)
            self.assertIn("shell_tool", args)
            final = Path(args[args.index("--output-last-message") + 1])
            final.write_text("SYNTHETIC FINAL")
            self.assertEqual((Path(args[args.index("--cd") + 1]) / "system.txt").read_text(), "SYSTEM")
            kwargs["stdout"].write(json.dumps({"type": "item.completed", "item": {"type": "error", "message": "Code Mode is unavailable because code-mode host is disabled. Synthetic capability notice."}}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "turn.started"}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "item.completed", "item": {"type": "agent_message"}}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 11, "cached_input_tokens": 2, "output_tokens": 7}}) + "\n")
            return subprocess.CompletedProcess(args, 0)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "0001.codex-job.json"
            job.write_text(json.dumps({"number": 1, "payload": {"messages": MESSAGES}}))
            with patch.object(codex_transport.subprocess, "run", side_effect=fake_cli), patch.dict("os.environ", {"OPENAI_API_KEY": "synthetic-secret"}):
                codex_transport.run_job(job, SETTINGS, root)
            reply = json.loads((root / "0001.codex-reply.json").read_text())
            self.assertTrue(reply["ok"])
            self.assertEqual(reply["content"], "SYNTHETIC FINAL")
            meta = json.loads((root / "0001.cli-meta.json").read_text())
            self.assertFalse(meta["temperature_and_top_p_applied"])
            self.assertEqual(meta["effective_event_item_types"], ["agent_message"])
            self.assertEqual(len(meta["startup_notices"]), 1)

    def test_container_bridge_normalizes_cli_text_and_usage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def host_reply():
                while not (root / "0001.codex-job.json").exists():
                    time.sleep(0.01)
                codex_transport.write_json(root / "0001.codex-reply.json", {"ok": True, "model": "gpt-6-luna", "content": "SYNTHETIC FINAL", "usage": {"input_tokens": 11, "output_tokens": 7}})
            thread = threading.Thread(target=host_reply)
            thread.start()
            response = forward(httpx.Request("POST", "http://unused.invalid/v1/chat/completions", json={"messages": MESSAGES}), root, 1, 2)
            thread.join()
            self.assertEqual(response.json()["usage"]["total_tokens"], 18)
            self.assertEqual(response.json()["choices"][0]["message"]["content"], "SYNTHETIC FINAL")

    def test_tool_activity_is_not_accepted_as_a_plain_model_response(self):
        def fake_cli(args, **kwargs):
            Path(args[args.index("--output-last-message") + 1]).write_text("SYNTHETIC FINAL")
            kwargs["stdout"].write(json.dumps({"type": "item.completed", "item": {"type": "command_execution"}}) + "\n")
            kwargs["stdout"].write(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}}) + "\n")
            return subprocess.CompletedProcess(args, 0)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / "0001.codex-job.json"
            job.write_text(json.dumps({"number": 1, "payload": {"messages": MESSAGES}}))
            with patch.object(codex_transport.subprocess, "run", side_effect=fake_cli):
                codex_transport.run_job(job, SETTINGS, root)
            self.assertFalse(json.loads((root / "0001.codex-reply.json").read_text())["ok"])


if __name__ == "__main__":
    unittest.main()
