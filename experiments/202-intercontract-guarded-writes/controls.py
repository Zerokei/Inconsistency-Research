"""Counterfactual controls on disposable copies. The detector sees anonymous source only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from run import HERE, bundle, detect, read, sha


def replace(src, old, new):
    assert src.count(old) == 1, old
    return src.replace(old, new)


def change(unit, src):
    if unit == "S02":
        # The helper exercises parameter substitution and a reversed, negated predicate.
        src = replace(src, "function deposit(uint256 assets, address receiver) public returns",
                      "function _checkHolder(address who) internal view { if (who != msg.sender) revert(); }\n"
                      "    function deposit(uint256 assets, address receiver) public returns")
        src = replace(src, "shares = investmentManager.processDeposit(receiver, assets);",
                      "_checkHolder(receiver);\n        shares = investmentManager.processDeposit(receiver, assets);")
        return replace(src, "assets = investmentManager.processMint(receiver, shares);",
                       "require(receiver == msg.sender && shares > 0);\n        assets = investmentManager.processMint(receiver, shares);")
    if unit == "S10":
        return replace(src, "_require(_collAmt <= collAmt, Errors.INPUT_TOO_HIGH);\n\n        order.triggerPrice",
                       "_require(_collAmt <= collAmt, Errors.INPUT_TOO_HIGH);\n"
                       "        require(initPosId == order.initPosId && _collAmt > 0);\n        order.triggerPrice")
    if unit == "S11":
        old = "modifier requiresPortStrategy(address _token) {"
        return replace(src, old, old + "\n        if (!isStrategyToken[_token]) revert UnrecognizedStrategyToken();")
    if unit == "S16":
        # Leave the caller-role and strategy checks unchanged in each entry.
        for mark in ["require(_vaultDetails[_vault].converter != address(0),",
                     "VaultDetail storage vaultDetail = _vaultDetails[_vault];\n        // get the index of the strategy to remove"]:
            src = replace(src, mark, "require(manager.allowedVaults(_vault));\n        " + mark)
        return src
    raise ValueError(unit)


def targets(sample, output):
    targets_by_sample = {"S02": ({"deposit", "mint"}, {"withdraw", "redeem"}),
                         "S10": ({"updateOrder"}, {"cancelOrder"}),
                         "S11": ({"manage"}, {"replenishReserves"}),
                         "S16": ({"addStrategy", "removeStrategy"}, {"reorderStrategies"})}
    targets, refs = targets_by_sample[sample]
    return {(d["a"], d["b"]) for c in output for r in c["candidates"] for d in r["directions"]
            if d["a"].split("(")[0] in targets and d["b"].split("(")[0] in refs}


def run():
    for spec in read(HERE / "manifest.json")["samples"]:
        sample = spec["sample"]
        original = targets(sample, read(HERE / "rankings" / (sample + ".json")))
        assert len(original) == {"S02": 4, "S10": 1, "S11": 1, "S16": 2}[sample]
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "input"
            bundle(spec, root)
            units = read(root / "units.json")
            src = root / units[0]["path"]
            src.write_text(change(sample, src.read_text()))
            units[0]["sha256"] = sha(src.read_bytes())
            (root / "units.json").write_text(json.dumps(units))
            updated = json.loads(detect(root))
        assert not targets(sample, updated), sample
        print(sample, len(original), "registered pairs removed")



def check_dispatch_and_unrelated_guard(spec):
    for mode in ("no implementation", "two implementations", "amount check only", "post-call holder check"):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "input"
            bundle(spec, folder)
            units = read(folder / "units.json")
            if mode in ("no implementation", "two implementations"):
                file = folder / "u002"
                original = file.read_text()
                marker = "contract InvestmentManager is Auth"
                if mode == "no implementation":
                    # Retain the utility sections used to compile the pool.
                    changed = original[:original.index(marker)]
                else:
                    alternate = replace(original[original.index(marker):], marker,
                                        "contract AlternateImplementation is Auth")
                    changed = original + "\n" + alternate
                file.write_text(changed)
                units[1]["sha256"] = sha(file.read_bytes())
            else:
                file = folder / "u001"
                old = "shares = investmentManager.processDeposit(receiver, assets);"
                addition = ("require(assets > 0);\n        " + old if mode == "amount check only" else
                            old + "\n        require(msg.sender == receiver);")
                file.write_text(replace(file.read_text(), old, addition))
                units[0]["sha256"] = sha(file.read_bytes())
            (folder / "units.json").write_text(json.dumps(units))
            output = json.loads(detect(folder))
        pool, = [c for c in output if c["contract"] == "LiquidityPool"]
        if mode == "amount check only":
            assert len(targets("S02", output)) == 4
        elif mode == "post-call holder check":
            remaining = targets("S02", output)
            assert len(remaining) == 2 and all(a.startswith("mint(") for a, _ in remaining)
        else:
            count = 0 if mode == "no implementation" else 2
            assert not pool["candidates"]
            assert any("processDeposit(" in s and f"({count} implementations)" in s
                       for s in pool["unresolvedCalls"])
        print(mode, "passed")

if __name__ == "__main__":
    run()
    spec, = [s for s in read(HERE / "manifest.json")["samples"] if s["sample"] == "S02"]
    check_dispatch_and_unrelated_guard(spec)
