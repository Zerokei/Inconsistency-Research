import hashlib
import json

import pytest

from src.detection import delegate_context
from src.detection.curated import CuratedRegistry


def test_selected_delegate_uses_bound_inherited_field_and_historical_value(tmp_path, monkeypatch):
    base = "datasets/test_cases/example"
    case_root = tmp_path / base
    sources = {"buggy/Pool.sol": """pragma solidity ^0.8.0;
contract Base { address internal module; }
contract Pool is Base {
    function inspect(bytes memory value) public returns (bool) {
        (bool ok,) = module.delegatecall(value);
        return ok;
    }
}
""", "buggy/Module.sol": "pragma solidity ^0.8.0;\ncontract Module { function version() public pure returns(uint) {return 1;} }\n"}
    def register(name, raw):
        p = case_root / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(raw)
        return {"path": f"{base}/{name}", "sha256": hashlib.sha256(raw).hexdigest()}
    records = [register(u,s.encode()) for u,s in sources.items()]
    instances = {"pool": {"source_unit":"buggy/Pool.sol","contract":"Pool"},
                 "module":{"source_unit":"buggy/Module.sol","contract":"Module"}}
    field = {"source_unit":"buggy/Pool.sol","declaring_contract":"Base","name":"module"}
    bindings = {"schema_version":1, "instances":instances,"bindings":[{"from_instance":"pool","field":field,"to_instance":"module"}]}
    name = "description/assets/storage-snapshots/example.json"
    snap = {"schema_version":2,"at":{"chain_id":1,"block_number":42,"block_hash":"0x"+"ab"*32,"position":"block_end"},
            "instances":{k:v|{"address":"0x"+i*40} for (k,v),i in zip(instances.items(), "12")},
            "storage":[{"instance":"pool","slot":"0x"+"0"*64,"word":"0x"+"0"*24+"2"*40,
                        "fields":[field|{"type":"address","offset_bytes":0}]}]}
    case = {"case_id":"example","directory":base,"source_files":records,
            "assets":[register("description/assets/instance-bindings.json",json.dumps(bindings).encode()),
                      register(name,json.dumps(snap).encode())]}
    registry = CuratedRegistry(tmp_path/"manifest.json",{},[case])
    # Exercise real declaration/AST resolution once per compilation across the three controls.
    real_compile = delegate_context._compile_sources
    cache = {}
    def compile_once(sources, units, **kwargs):
        key = tuple(units)
        if key not in cache:
            cache[key] = real_compile(sources, units, **kwargs)
        return cache[key]
    monkeypatch.setattr(delegate_context, "_compile_sources", compile_once)
    assert registry.instance_bindings("example",root=tmp_path) == bindings
    monkeypatch.setattr(registry,"instance_bindings",lambda *args,**kwargs: bindings)
    short = records[0]["sha256"][:10]
    task = {"observations":{"entry":[short,4,"inspect"]},
            "documents":[{"file":short,"lines":["4 function inspect(bytes memory value) public returns (bool) {",
                                               "5 (bool ok,) = module.delegatecall(value);"]}]}
    def build(limit):
        return delegate_context.attach_delegate_context(registry,"example",task,root=tmp_path,
                    snapshot_path=name,from_instance="pool",max_lines=limit)
    full = build(8)
    assert full["delegate_context"][0]["code"] == [records[1]["sha256"][:10],"Module"]
    assert full["documents"][1]["lines"][-1].startswith("2 contract Module")
    limited = build(0)
    assert limited["documents"] == task["documents"] and "超出" in limited["delegate_context"][0]["implementation_scope"]
    snap["storage"][0]["word"]="0x"+"0"*64
    case["assets"][1]=register(name,json.dumps(snap).encode())
    with pytest.raises(ValueError,match="does not uniquely bind"):
        build(8)
    bindings["instances"]["deployer"] = {"role": "deployment_signer"}
    bindings["bindings"][0]["to_instance"] = "deployer"
    assert build(8) == task
