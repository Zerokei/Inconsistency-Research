"""Read-only regression checks on frozen packets and a small source fixture."""
import importlib.util
import json
from pathlib import Path

from continuation import baseline, summarize_path

HERE = Path(__file__).resolve().parent
# continuation imported the frozen detector; use an explicit module name for the new runner.
spec = importlib.util.spec_from_file_location('continuation_runner', HERE/'run.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

source = """
pragma solidity ^0.8.20;
contract Fixture {
    address owner;
    bool closed;
    modifier gate(bytes calldata policy) { if (closed) { require(policy.length > 1); } _; }
    modifier opaque(bytes calldata policy) { require(keccak256(policy) != bytes32(0)); _; }
    modifier shut(bytes calldata policy) { require(false); _; }
    function a(bytes calldata data) external gate(data) { require(msg.sender == owner); }
    function b(bytes calldata data) external opaque(data) { require(msg.sender == owner); }
    function c(bytes calldata data) external shut(data) { require(msg.sender == owner); }
}
"""
p = baseline.Program(source, {'instances': {}, 'bindings': []})
ids = {fn['name']: fid for fid, fn in p.functions.items()}
for name, reached, has_condition in [('a', True, True), ('b', True, False), ('c', False, False)]:
    fid = ids[name]
    steps = summarize_path(p, [(fid, p.checks[fid][0][0])])
    assert (steps[-1]['kind'] == 'site') == reached
    assert ('fallthrough_if' in steps[0]) == has_condition
    assert steps[0]['status'] == ('pending' if reached else 'blocked')

fid, mid = ids['a'], ids['gate']
steps = summarize_path(p, [(fid, p.functions[fid]['modifiers'][0]), (mid, p.checks[mid][0][0])])
assert steps[0]['status'] == 'descend' and steps[-1]['code'].startswith('require(policy.length')

old = json.loads((runner.BASE/'results.json').read_text())
new = json.loads((HERE/'results.json').read_text())
for case, packet in runner.packets():
    rows = new[case]['evidence']
    original = old[case]
    assert new[case]['packet_sha256'] == original['packet_sha256']
    assert [{k:v for k,v in r.items() if k != 'conditional_paths'} for r in rows] == original['evidence']
    if case != 'traitforge-h6':
        continue
    paths = rows[0]['conditional_paths']
    assert {path['entry'] for path in paths} == {'TraitForgeNft.mintToken','TraitForgeNft.mintWithBudget'}
    assert all(path['structurally_reached_guard'] for path in paths)
    assert all(any(step.get('fallthrough_if', [{}])[0].get('code') == 'block.timestamp <= whitelistEndTime'
                   for step in path['steps']) for path in paths)
    assert rows[0]['verdict'] == 'candidate'
    # Replay 241's lawful owner binding counterfactual, with the same registered graph topology.
    graph = packet['graph']
    for edge in graph['bindings']:
        if graph['instances'][edge[-1]] == '@deployment_signer':
            incoming, = {src for src, _, _, dst in graph['bindings'] if dst == edge[0]}
            edge[-1] = incoming
    control, = runner.analyze(packet)['evidence']
    assert control['verdict'] == 'excluded' and 'conditional_paths' not in control
print('Modifier fixtures, frozen verdicts, structural continuations and owner control verified')
