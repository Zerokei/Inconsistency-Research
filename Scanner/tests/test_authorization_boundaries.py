"""Exercise module boundaries and equivalent source expressions from the public interface."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from scanner.authorization.decider import CreditDecider, QUESTION
from scanner.authorization.rule import classify


def test_decider_uses_one_semantic_question_for_different_writes(tmp_path):
    with patch("scanner.authorization.decider.ask", return_value=(None,{"status":"missing_receipt"})) as ask:
        decider=CreditDecider(tmp_path,False,False)
        statements=("positions[member] += units;", "records[user].push(item);")
        for statement in statements:
            assert decider.choose(statement)["choice"] is None
        bodies=[c.args[1] for c in ask.call_args_list]
    assert [b["state"] for b in bodies]==[{"target":s} for s in statements]
    assert all(set(b)=={"state","model","questions"} and b["questions"]==QUESTION for b in bodies)
    assert set(QUESTION["credit"]["criteria"])=={"yes","no"}


def test_debit_survives_alias_and_helper_lowering(tmp_path):
    project=tmp_path/"Ledger.sol"
    project.write_text("""pragma solidity ^0.8.0;
contract Ledger {
    mapping(address => uint256) public balanceOf;
    function direct(address holder, uint256 n) external { balanceOf[holder] -= n; }
    function indirect(address participant, uint256 n) external { update(participant, n); }
    function update(address who, uint256 n) internal {
        uint256 old = balanceOf[who];
        balanceOf[who] = old - n;
    }
    function own(uint256 n) external { update(msg.sender, n); }
}""")
    output=tmp_path/"result"
    subprocess.run([sys.executable,"-m","scanner","scan",str(project),"--detectors","E1",
                    "--static-only","--output",str(output)],cwd=Path(__file__).resolve().parents[1],check=True)
    entries=json.loads((output/"authorization-graphs.json").read_bytes())["entries"]
    answers={}
    for row in entries:
        if not row["decisions"]:
            continue
        debit,=row["decisions"]
        graph = row["graphs"][debit["graph"]]["graph"]
        assert set(graph)=={"schema","terms","path","nodes","edges"}
        result=classify(graph)
        assert result["feasible"]
        answers[row["entry"]["signature"]]=result["risk"]
    assert answers=={"direct(address,uint256)":[True],"indirect(address,uint256)":[True],"own(uint256)":[False]}
