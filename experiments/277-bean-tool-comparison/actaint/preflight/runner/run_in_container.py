"""Run the pinned ACTaint entry point with isolated configuration and audit logs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import time


class RequestLimitReached(RuntimeError):
    pass


class InvalidModelOutput(RuntimeError):
    pass


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    output = args.out
    output.mkdir(parents=True, exist_ok=True)
    (output / "calls").mkdir()
    mode = manifest["mode"]
    settings = manifest["settings"]
    backend = settings.get("backend", "api")
    result = {
        "mode": mode,
        "status": "running",
        "model_requests_attempted": 0,
        "calls": [],
        "contracts": [],
        "issues": [],
        "preflight_is_detection_result": False,
    }
    started = time.monotonic()
    clients = []
    active_contract = None
    active_stage = None
    restore = None
    try:
        source = Path(manifest["entrypoint"])
        assert hashlib.sha256(source.read_bytes()).hexdigest() == manifest["entrypoint_sha256"]
        os.environ["SOLC_VERSION"] = manifest["compiler_version"]
        sys.path.insert(0, "/opt/ACTaint/src")
        import config
        import build_cv_graph
        from llm import call_gpt
        from llm.sink_agent import SinkAgent
        from llm.taint_agent import TaintAgent

        config.SOL_FILE_PATH = manifest["entrypoint"]
        config.SOL_FILE = source.name
        config.DATASET_PATH = "./"
        config.slither_library = manifest.get("remappings", [])
        config.No_static = False
        config.No_taint = False
        config.gpt_model = settings.get("model") or "not-used-in-preflight"
        config.gpt_url = settings.get("base_url") or "http://127.0.0.1:9/v1"
        config.gpt_key = os.environ.get("ACTAINT_API_KEY", "") if backend == "api" else "local-file-bridge-placeholder"
        config.gpt_temperature = 0
        config.gpt_top_p = 0.9
        config.total_token = 0
        if mode == "detect" and not config.gpt_key:
            raise ValueError("ACTAINT_API_KEY is required for detection")

        original_graph = build_cv_graph.BuildCVGraph

        def observed_graph(contract):
            nonlocal active_contract
            graph = original_graph(contract)
            active_contract = {
                "contract": contract.name,
                "source_mapping": str(contract.source_mapping),
                "critical_variables": sorted(str(v) for v in graph.critical_variables),
                "tx_origin_reports": sorted(str(f) for f in graph.get_tx()),
            }
            result["contracts"].append(active_contract)
            return graph

        build_cv_graph.BuildCVGraph = observed_graph
        original_sink = SinkAgent.process
        original_taint = TaintAgent.process

        def observed_sink(agent):
            nonlocal active_stage
            active_stage = "sink"
            if mode == "preflight":
                number = len(list(output.glob("candidate-*.sink.messages.json"))) + 1
                name = f"candidate-{number:04d}.sink.messages.json"
                write_json(output / name, agent.generate_prompt())
                active_contract["sink_prompt"] = name
                active_contract["static_rules"] = agent.static_rules
                # This sentinel only lets the original loop enumerate the next
                # contract offline. It is never recorded as a model finding.
                active_contract["offline_sentinel_used"] = True
                return "no sinks"
            parsed = original_sink(agent)
            active_contract["parsed_sinks"] = parsed
            if not parsed:
                result["issues"].append({"contract": active_contract["contract"], "issue": "upstream_sink_parser_returned_empty"})
            return parsed

        def observed_taint(agent):
            nonlocal active_stage
            active_stage = "taint"
            response = original_taint(agent)
            active_contract["taint_report"] = response
            return response

        SinkAgent.process = observed_sink
        TaintAgent.process = observed_taint
        original_client = call_gpt.OpenAI
        restore = (build_cv_graph, original_graph, SinkAgent, original_sink, TaintAgent, original_taint, call_gpt, original_client)

        def audited_client(**kwargs):
            transport_kwargs = {}
            if backend == "codex-cli":
                import httpx
                from file_bridge import forward

                transport_kwargs["http_client"] = httpx.Client(transport=httpx.MockTransport(
                    lambda request: forward(request, output / "calls", result["model_requests_attempted"], settings["request_timeout_seconds"])
                ))
            client = original_client(
                **kwargs, timeout=settings["request_timeout_seconds"], max_retries=0, **transport_kwargs
            )
            clients.append(client)
            original_create = client.chat.completions.create

            def create(**payload):
                if result["model_requests_attempted"] >= settings["max_requests"]:
                    raise RequestLimitReached("Configured request limit reached")
                result["model_requests_attempted"] += 1
                number = result["model_requests_attempted"]
                prefix = output / "calls" / f"{number:04d}"
                write_json(prefix.with_suffix(".request.json"), payload)
                record = {"number": number, "contract": active_contract["contract"], "stage": active_stage, "status": "started"}
                record["backend"] = backend
                record["response_is_normalized_cli_output"] = backend == "codex-cli"
                result["calls"].append(record)
                call_started = time.monotonic()
                try:
                    response = original_create(**payload)
                    write_json(prefix.with_suffix(".response.json"), response.model_dump(mode="json"))
                    record["returned_model"] = response.model
                    record["model_field_source"] = "CLI requested alias" if backend == "codex-cli" else "API response"
                    record["usage"] = response.usage.model_dump(mode="json") if response.usage else None
                    choice = response.choices[0]
                    record["finish_reason"] = choice.finish_reason
                    if choice.finish_reason != "stop" or not isinstance(choice.message.content, str):
                        raise InvalidModelOutput("Incomplete, refused or unsupported model response")
                    record["status"] = "completed"
                    return response
                except Exception as error:
                    # SDK errors can echo credentials; log type/status only.
                    record["status"] = "failed"
                    record["error_type"] = type(error).__name__
                    record["http_status"] = getattr(error, "status_code", None)
                    raise
                finally:
                    record["seconds"] = round(time.monotonic() - call_started, 3)
                    write_json(prefix.with_suffix(".meta.json"), record)

            client.chat.completions.create = create
            return client

        call_gpt.OpenAI = audited_client
        # Experiment 11 observation-only probe: wrap the exact Slither call the
        # upstream entry point imports. This neither recompiles nor changes its
        # source-file or candidate filtering.
        from slither import slither as slither_module
        original_slither = slither_module.Slither

        def observed_slither(*args, **kwargs):
            settings = manifest.get("compiler_settings")
            compiler_args = []
            if settings:
                optimizer = settings.get("optimizer")
                if optimizer and optimizer["enabled"]:
                    compiler_args.append("--optimize")
                    if "runs" in optimizer:
                        compiler_args.extend(("--optimize-runs", str(optimizer["runs"])))
                if settings.get("viaIR") is True:
                    compiler_args.append("--via-ir")
                if "evmVersion" in settings:
                    compiler_args.extend(("--evm-version", settings["evmVersion"]))
            if compiler_args != manifest.get("compiler_args", []):
                raise ValueError("Neutral compiler settings and their snapshot arguments disagree")
            result["compiler_settings"] = settings
            result["compiler_args"] = compiler_args
            if compiler_args:
                # CryticCompile parses this controlled token string; values were
                # schema-validated on the host and checked against the snapshot.
                kwargs["solc_args"] = " ".join(compiler_args)
            instance = original_slither(*args, **kwargs)
            inventory = []
            for contract in instance.contracts:
                short_name = contract.source_mapping.filename.short
                functions = contract.functions_declared
                implemented = [function for function in functions if function.is_implemented]
                all_pure_or_view = all(function.pure or function.view for function in implemented)
                if short_name != config.SOL_FILE_PATH:
                    reason = "filename_mismatch"
                elif contract.is_interface:
                    reason = "interface"
                elif contract.is_abstract:
                    reason = "abstract"
                elif contract.is_library:
                    reason = "library"
                elif not implemented:
                    reason = "no_implemented_functions"
                elif all_pure_or_view:
                    reason = "all_implemented_functions_pure_or_view"
                else:
                    reason = None
                inventory.append({
                    "contract": contract.name,
                    "filename_short": short_name,
                    "filename_matches_entrypoint": short_name == config.SOL_FILE_PATH,
                    "is_interface": bool(contract.is_interface),
                    "is_abstract": bool(contract.is_abstract),
                    "is_library": bool(contract.is_library),
                    "has_implemented_functions": bool(implemented),
                    "all_implemented_functions_pure_or_view": bool(all_pure_or_view),
                    "upstream_skip_reason": reason,
                    "upstream_eligible": reason is None,
                })
            result["slither_contract_inventory"] = inventory
            result["entrypoint_contract_count"] = sum(item["filename_matches_entrypoint"] for item in inventory)
            result["upstream_entrypoint_eligible_count"] = sum(item["upstream_eligible"] for item in inventory)
            from source_target_scope import scope_slither
            return scope_slither(instance, manifest.get("target_scope"), config.SOL_FILE_PATH, result)

        slither_module.Slither = observed_slither
        runpy.run_path("/opt/ACTaint/src/analyze_smart_contract.py", run_name="__main__")
        result["build_cv_graph_observed_count"] = len(result["contracts"])
        result["eligible_to_graph_count_match"] = result.get("upstream_entrypoint_eligible_count") == result["build_cv_graph_observed_count"]
        if mode == "preflight":
            result["status"] = "preflight_ready" if any(c.get("sink_prompt") for c in result["contracts"]) else "preflight_no_model_candidates"
        else:
            result["status"] = "completed" if result["model_requests_attempted"] else "completed_without_model_calls"
        result["upstream_reported_total_tokens"] = config.total_token
    except Exception as error:
        result["status"] = "request_limit_reached" if isinstance(error, RequestLimitReached) else "failed"
        result["error_type"] = type(error).__name__
        if not result["model_requests_attempted"]:
            # Compilation/configuration errors are useful, but redact a key if
            # one was present before writing the diagnostic.
            detail = str(error)
            secret = os.environ.get("ACTAINT_API_KEY")
            result["error"] = detail.replace(secret, "[REDACTED]") if secret else detail
    finally:
        for client in clients:
            client.close()
        if restore:
            graph_module, graph_class, sink_class, sink_method, taint_class, taint_method, call_module, client_class = restore
            graph_module.BuildCVGraph = graph_class
            sink_class.process = sink_method
            taint_class.process = taint_method
            call_module.OpenAI = client_class
        result["seconds"] = round(time.monotonic() - started, 3)
        write_json(output / "result.json", result)
    return 0 if result["status"] in {"preflight_ready", "preflight_no_model_candidates", "completed", "completed_without_model_calls"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
