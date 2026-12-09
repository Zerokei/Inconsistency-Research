"""Check dependencies and synthetic static analysis without model/network calls."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", action="append", default=[])
    args = parser.parse_args()
    report = {
        "python": platform.python_version(),
        "system": platform.system(),
        "machine": platform.machine(),
        "model_calls": 0,
        "packages": {
            name: importlib.metadata.version(name)
            for name in ("slither-analyzer", "crytic-compile", "solc-select", "openai", "httpx")
        },
        "compiler_checks": [],
    }
    assert report["python"] == "3.12.4"
    assert report["machine"] == "x86_64"
    # Instantiating and closing the SDK client detects its httpx compatibility;
    # no request is sent and no real credential is read.
    from openai import OpenAI

    client = OpenAI(api_key="environment-check-placeholder", base_url="http://127.0.0.1:9/v1")
    client.close()
    report["sdk_client_constructed_without_request"] = True

    sys.path.insert(0, "/opt/ACTaint/src")
    from build_cv_graph import BuildCVGraph
    from llm.sink_agent import SinkAgent
    from llm.taint_agent import TaintAgent
    from slither.slither import Slither

    for version in args.compiler:
        os.environ["SOLC_VERSION"] = version
        result = subprocess.run(["solc", "--version"], check=True, capture_output=True, text=True)
        constructor = (
            "function EnvironmentProbe() public"
            if tuple(map(int, version.split("."))) < (0, 4, 22)
            else "constructor() public"
        )
        source = (
            f"pragma solidity {version};\n"
            "contract EnvironmentProbe {\n"
            "    address public owner;\n"
            f"    {constructor} {{ owner = msg.sender; }}\n"
            "    function setOwner(address candidate) public { owner = candidate; }\n"
            "    function protectedAction() public { require(msg.sender == owner); }\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory(prefix="actaint-environment-") as directory:
            target = Path(directory) / "EnvironmentProbe.sol"
            target.write_text(source)
            analysis = Slither(str(target))
            contract = next(c for c in analysis.contracts if c.name == "EnvironmentProbe")
            graph = BuildCVGraph(contract)
            assert any(str(variable) == "owner" for variable in graph.critical_variables)
            constructor_name = contract.constructor.full_name if contract.constructor else ""
            sink_messages = SinkAgent(
                "EnvironmentProbe.setOwner(address) writes owner.", constructor_name, source
            ).generate_prompt()
            taint_messages = TaintAgent(
                "{Function:setOwner, Sink:owner write}", constructor_name, source
            ).generate_prompt()
            assert source in sink_messages[1]["content"]
            assert source in taint_messages[1]["content"]
            report["compiler_checks"].append(
                {
                    "version": version,
                    "compiler_output": result.stdout.strip(),
                    "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                    "slither_contracts": len(analysis.contracts),
                    "critical_variables": sorted(str(v) for v in graph.critical_variables),
                    "sink_prompt_constructed": True,
                    "taint_prompt_constructed": True,
                }
            )
    report["passed"] = True
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
