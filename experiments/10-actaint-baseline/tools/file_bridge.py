"""Local HTTP-shaped adapter backed by files, with no network in the container."""

import json
from pathlib import Path
import time

import httpx


def forward(request: httpx.Request, calls: Path, number: int, timeout: int) -> httpx.Response:
    prefix = calls / f"{number:04d}"
    job = prefix.with_suffix(".codex-job.json")
    temporary = job.with_suffix(".tmp")
    temporary.write_text(json.dumps({"number": number, "payload": json.loads(request.content)}, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(job)
    reply = prefix.with_suffix(".codex-reply.json")
    deadline = time.monotonic() + timeout + 15
    while not reply.exists():
        if time.monotonic() > deadline:
            raise TimeoutError("Host CLI bridge did not reply")
        time.sleep(0.1)
    data = json.loads(reply.read_text())
    if not data["ok"]:
        return httpx.Response(500, json={"error": {"message": "CLI bridge failed; see saved CLI logs", "type": data["error_type"]}})
    usage = data["usage"]
    return httpx.Response(200, json={
        "id": f"codex-cli-adapter-{number}", "object": "chat.completion", "created": 0,
        "model": data["model"],
        "usage": {"prompt_tokens": usage["input_tokens"], "completion_tokens": usage["output_tokens"], "total_tokens": usage["input_tokens"] + usage["output_tokens"]},
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": data["content"]}}],
    })
