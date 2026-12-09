#!/usr/bin/env python3
"""Legacy raw-corpus baseline runner, retained for explicit historical work.

New experiments select their frozen cases through ``src.detection.curated``.
This runner requires --legacy-raw-baseline and never silently treats raw
metadata or historical model-generated reports as the curated benchmark.

Usage::

    uv run python scripts/run_detection.py \\
        --dataset Code4rena \\
        --model-label claude-opus-4.7 \\
        --model-id anthropic/claude-opus-4.7 \\
        [--audit-filter 2024-05-olas] \\
        [--concurrency 4]

For each audit under `datasets/raw/2021-2024/<dataset>/<audit>/source_code/`, builds a
project-level prompt via `src.detection.input_builder.build_project_input`,
sends it to OpenRouter with `src.prompts.DETECTION_PROMPT` as the
system prompt, and writes:

    experiments/01-baseline/results/raw/<dataset>/<audit>/<model-label>.txt
    experiments/01-baseline/results/raw/<dataset>/<audit>/<model-label>.meta.json

The .meta.json records: model_id, input_chars, output_chars,
latency_seconds, attempt count, fallback_mode (currently always
"per-project"; placeholder for future per-file fallback), errors.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# Allow direct invocation like `uv run python src/detection/runner.py`: make
# the project root importable so `from src.prompts import ...` works.
_PROJECT_ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from openai import AsyncOpenAI
except ImportError:
    print("ERROR: pip install openai", file=sys.stderr)
    sys.exit(1)

# OpenAI-compat SDK pointed at OpenRouter.
if os.environ.get("OPENROUTER_API_KEY") and not os.environ.get("OPENAI_API_KEY"):
    os.environ["OPENAI_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
    os.environ.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")

from src.detection.input_builder import build_project_input  # noqa: E402
from src.prompts import DETECTION_PROMPT  # noqa: E402


DATASET_CHOICES = ["Code4rena", "DeFiHackLabsCVEs"]


@dataclass
class RunMeta:
    audit: str
    model_label: str
    model_id: str
    input_chars: int
    output_chars: int = 0
    latency_seconds: float = 0.0
    attempts: int = 0
    fallback_mode: str = "per-project"  # or "per-file"
    errors: list[str] = field(default_factory=list)


async def _call_model(
    client: AsyncOpenAI,
    model_id: str,
    user_content: str,
) -> str:
    """Single OpenRouter call. Temperature=0, no tools, no extended thinking."""
    resp = await client.chat.completions.create(
        model=model_id,
        messages=[
            {"role": "system", "content": DETECTION_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0,
        # Cap output so OpenRouter's pre-flight "max affordable tokens" check
        # passes even when account balance runs low. Baseline outputs are
        # ~1-2k tokens in practice; 16k is generous headroom.
        max_tokens=16384,
        # Do NOT enable reasoning / extended thinking at baseline.
    )
    choice = resp.choices[0]
    text = choice.message.content or ""
    if not text.strip():
        # Some providers (observed on z-ai/glm-5.1 via OpenRouter) occasionally
        # return an empty content body with no HTTP error. Treat that as a
        # failure so the outer retry loop kicks in.
        raise RuntimeError(f"empty content (finish_reason={choice.finish_reason!r})")
    return text


def _previously_ok(out_dir: Path, model_label: str) -> bool:
    """Return True if a previous run for this (audit, model) succeeded.

    Criterion: meta.json exists, is readable, and its `errors` list is empty.
    Used to skip re-running successful audits when --skip-if-ok is set.
    """
    meta_path = out_dir / f"{model_label}.meta.json"
    if not meta_path.is_file():
        return False
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    return not data.get("errors")


async def _run_one_audit(
    client: AsyncOpenAI,
    dataset: str,
    audit_dir: Path,
    out_dir: Path,
    model_label: str,
    model_id: str,
    sem: asyncio.Semaphore,
    skip_if_ok: bool = False,
) -> RunMeta | None:
    if skip_if_ok and _previously_ok(out_dir, model_label):
        return None  # signal: skipped
    meta = RunMeta(
        audit=audit_dir.name,
        model_label=model_label,
        model_id=model_id,
        input_chars=0,
    )
    async with sem:
        t0 = time.time()
        try:
            body = build_project_input(audit_dir)
            meta.input_chars = len(body)
            # Primary attempt: one shot per project.
            text = ""
            for attempt in range(1, 4):
                meta.attempts = attempt
                try:
                    text = await _call_model(client, model_id, body)
                    break
                except Exception as e:  # broad — retry on any transient error
                    err = f"attempt {attempt}: {type(e).__name__}: {e}"
                    meta.errors.append(err)
                    if attempt < 3:
                        await asyncio.sleep(2 ** attempt)
                    else:
                        raise
            meta.output_chars = len(text)
        except Exception as outer:
            meta.errors.append(f"FINAL: {type(outer).__name__}: {outer}")
            text = f"<RUN FAILED: {outer}>"
        meta.latency_seconds = round(time.time() - t0, 2)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{model_label}.txt").write_text(text, encoding="utf-8")
    (out_dir / f"{model_label}.meta.json").write_text(
        json.dumps(meta.__dict__, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return meta


async def run(args: argparse.Namespace) -> int:
    if not getattr(args, "legacy_raw_baseline", False):
        print("ERROR: this legacy runner uses raw data. New experiments must select "
              "datasets/manifest.json through python -m src.detection.curated. "
              "Historical raw baseline work requires --legacy-raw-baseline.", file=sys.stderr)
        return 1
    dataset_dir = _PROJECT_ROOT / "datasets/raw/2021-2024" / args.dataset
    if not dataset_dir.is_dir():
        print(f"ERROR: dataset dir not found: {dataset_dir}", file=sys.stderr)
        return 1

    audits = sorted(p for p in dataset_dir.iterdir() if p.is_dir())
    if args.audit_filter:
        audits = [a for a in audits if a.name == args.audit_filter]

    out_root = Path("experiments/01-baseline/results/raw") / args.dataset
    sem = asyncio.Semaphore(args.concurrency)

    client = AsyncOpenAI()

    tasks = [
        _run_one_audit(
            client,
            args.dataset,
            a,
            out_root / a.name,
            args.model_label,
            args.model_id,
            sem,
            skip_if_ok=args.skip_if_ok,
        )
        for a in audits
    ]

    print(
        f"Running {len(tasks)} audit(s) on {args.model_id} (label: {args.model_label})"
        + (" [--skip-if-ok enabled]" if args.skip_if_ok else "")
    )
    results = await asyncio.gather(*tasks, return_exceptions=False)

    n_skip = sum(1 for m in results if m is None)
    metas = [m for m in results if m is not None]
    n_ok = sum(1 for m in metas if not m.errors or m.errors[-1].startswith("attempt"))
    n_fail = len(metas) - n_ok
    print(
        f"Done. OK={n_ok} FAIL={n_fail} SKIP={n_skip}. "
        f"Outputs under {out_root}/"
    )

    return 0 if n_fail == 0 else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="legacy_raw_baseline.py")
    p.add_argument("--legacy-raw-baseline", action="store_true",
                   help="Explicitly use the historical raw corpus, outside the curated benchmark.")
    p.add_argument("--dataset", choices=DATASET_CHOICES, required=True)
    p.add_argument("--model-label", required=True,
                   help="Short label used in filenames, e.g. claude-opus-4.7.")
    p.add_argument("--model-id", required=True,
                   help="OpenRouter model id, e.g. anthropic/claude-opus-4.7.")
    p.add_argument("--audit-filter", default=None,
                   help="Only run this audit (by dir name).")
    p.add_argument("--concurrency", type=int, default=4,
                   help="Max parallel audits (default: 4).")
    p.add_argument("--skip-if-ok", action="store_true",
                   help="Skip audits whose previous meta.json has no errors. "
                        "Use this to resume after partial failures without re-spending on successful audits.")
    return p


def main() -> None:
    args = build_parser().parse_args()
    code = asyncio.run(run(args))
    sys.exit(code)


if __name__ == "__main__":
    main()
