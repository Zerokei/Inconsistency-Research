"""Offline transport integration checks; all model responses here are synthetic."""

from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI

sys.path.insert(0, "/opt/ACTaint/src")
from llm import call_gpt
import run_in_container


SOURCE = """pragma solidity 0.8.25;
contract RunnerProbe {
    address public owner;
    function setOwner(address candidate) public { owner = candidate; }
    function protectedAction() public { require(msg.sender == owner); }
}
"""


class RunnerTransportTests(unittest.TestCase):
    def run_probe(self, max_requests=2, finish_reason="stop"):
        observed = []

        def respond(request):
            payload = json.loads(request.content)
            observed.append(payload)
            text = "--Sink--:\n{Function: setOwner, Sink: owner assignment}" if len(observed) == 1 else "--Vulnerability--:\nno vulnerability"
            return httpx.Response(200, json={
                "id": "synthetic-test-response", "object": "chat.completion", "created": 0,
                "model": "synthetic-test-model", "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
                "choices": [{"index": 0, "finish_reason": finish_reason, "message": {"role": "assistant", "content": text}}],
            })

        def local_client(**kwargs):
            return OpenAI(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(respond)))

        with TemporaryDirectory(prefix="actaint-transport-test-") as temp:
            directory = Path(temp)
            (directory / "Probe.sol").write_text(SOURCE)
            manifest = {
                "mode": "detect", "entrypoint": "Probe.sol",
                "entrypoint_sha256": hashlib.sha256(SOURCE.encode()).hexdigest(),
                "compiler_version": "0.8.25",
                "settings": {"model": "synthetic-test-model", "base_url": "https://synthetic.invalid/v1", "request_timeout_seconds": 2, "max_requests": max_requests},
            }
            (directory / "manifest.json").write_text(json.dumps(manifest))
            original_directory = Path.cwd()
            try:
                os.chdir(directory)
                with patch.object(call_gpt, "OpenAI", local_client), patch.dict(os.environ, {"ACTAINT_API_KEY": "synthetic-test-secret"}), patch.object(sys, "argv", ["run_in_container.py", "--manifest", str(directory / "manifest.json"), "--out", str(directory / "output")]), redirect_stdout(StringIO()):
                    code = run_in_container.main()
            finally:
                os.chdir(original_directory)
            result = json.loads((directory / "output/result.json").read_text())
            logs = {str(p.relative_to(directory / "output")): p.read_text() for p in (directory / "output").rglob("*.json")}
            return code, result, observed, logs

    def test_two_stage_payloads_and_audit_records(self):
        code, result, payloads, logs = self.run_probe()
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "completed")
        self.assertEqual([c["stage"] for c in result["calls"]], ["sink", "taint"])
        self.assertEqual(len(payloads), 2)
        for number, payload in enumerate(payloads, 1):
            self.assertEqual(payload, json.loads(logs[f"calls/{number:04d}.request.json"]))
            self.assertEqual([m["role"] for m in payload["messages"]], ["system", "user", "assistant"])
            self.assertIn("contract RunnerProbe", payload["messages"][1]["content"])
            self.assertEqual((payload["temperature"], payload["top_p"], payload["n"], payload["stop"]), (0, 0.9, 1, None))
        self.assertNotIn("synthetic-test-secret", "".join(logs.values()))

    def test_limit_stops_before_second_network_request(self):
        code, result, payloads, logs = self.run_probe(max_requests=1)
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "request_limit_reached")
        self.assertEqual(len(payloads), 1)
        self.assertEqual(result["model_requests_attempted"], 1)
        self.assertNotIn("calls/0002.request.json", logs)

    def test_truncated_response_is_saved_and_reported_as_failure(self):
        code, result, payloads, logs = self.run_probe(finish_reason="length")
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(len(payloads), 1)
        self.assertEqual(result["calls"][0]["error_type"], "InvalidModelOutput")
        self.assertIn("calls/0001.response.json", logs)


if __name__ == "__main__":
    unittest.main()
