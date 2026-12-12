"""Differential checks against the consumer's preparation and graph-building entry point."""

import inspect
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts/validate_model.py"
validator = runpy.run_path(str(SCRIPT))
sys.path.insert(0, str(SKILL.parents[2] / "experiments/372-q1-minimal-auth-graph"))
from q1_graph.builder import Q1GraphBuilder
from q1_graph.loader import build_from_case_dict


SRC = "Unit.sol:1"
STATE = "state.json#/deployment"
FRAME = {"frame": "logic", "source_ref": SRC}


def sample():
    frames = [
        dict(id="entry", kind="ENTRY", target="Router", args={"who": "Owner"}, source_ref=SRC),
        dict(id="pool", kind="CALL", parent="entry", target="$Router.pool", args={"who": "@who"}, source_ref=SRC),
        dict(id="logic", kind="DELEGATECALL", parent="pool", target="Lib", args={"owner": "@who"}, source_ref=SRC),
    ]
    facts = [
        dict(kind="nft_transfer_from", edge_id="item", src="@owner", dst="Buyer",
             collection="Collection", token_id="ItemKey"),
        dict(kind="transfer_from", edge_id="inflow", src="Buyer", dst="@this", asset="ERC20(Coin)", amount="Gross"),
        dict(kind="contract_transfer", edge_id="outflow", dst="@owner", asset="ERC20(Coin)",
             amount="Net", satisfies_price="Gross"),
        dict(kind="signature", signer="@owner", signed_assets=["NFT(Collection, ItemKey)"],
             signed_price_asset="ERC20(Coin)", signed_price_amount="Gross", signed_payee="@owner"),
        dict(kind="onchain_commitment", creator="@owner", committed_assets=["NFT(Collection, ItemKey)"],
             committed_recipient="Buyer"),
    ]
    origins = [FRAME.copy() for _ in facts]
    for origin in origins[3:]:
        origin.update(domain="Pool", target="logic.item")
    origins[3]["counter_edge_paths"] = [["logic.inflow", "logic.outflow"]]
    return {
        "case_id": "route", "caller": "U", "users": ["Owner", "Buyer"],
        "contracts": ["Router", "Pool", "Lib", "Coin", "Collection"],
        "execution_context": {
            "frames": frames,
            "deployment": {"addresses": {"Router.pool": {"value": "Pool", "source_ref": STATE}}},
            "origins": {"facts": origins, "constraints": [FRAME.copy()]}},
        "extraction_status": "completed", "facts": facts,
        "path_constraints": [{"op": "eq", "lhs": "@owner", "rhs": "Owner"}],
    }


class ModelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "Unit.sol").write_text("contract Unit {}\n")
        (self.root / "state.json").write_text('{"deployment":{}}')
        self.model = self.root / "model.json"

    def validate(self, case):
        self.model.write_text(json.dumps({"cases": [case]}))
        return validator["check"](self.root, self.model)

    def accepted(self, case):
        self.assertEqual(self.validate(case), 1)
        graph = build_from_case_dict(case).build()
        self.assertEqual(graph.validate(), [])
        return graph

    def test_cross_frame_terms_price_and_standalone_cli(self):
        graph = self.accepted(sample())
        self.assertEqual({s.kind.value for s in graph.edge_shields.values()},
                         {"A2_SIGNATURE", "A3_ONCHAIN_COMMITMENT"})
        self.assertEqual(graph.money_edges["logic.outflow"].satisfies_price, "Gross")
        proc = subprocess.run([sys.executable, "-IBS", SCRIPT, self.root, self.model],
                              cwd=self.root, capture_output=True, text=True)
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "Checked 1 paths\n", ""))

    def test_field_inventory_tracks_consumer_methods(self):
        methods = {name[4:] for name in vars(Q1GraphBuilder) if name.startswith("add_")} - {"path_constraint"}
        schema = validator["FACT_FIELDS"]
        self.assertEqual(set(schema), methods)
        for kind, (required, optional) in schema.items():
            fields = set((required + " " + optional).split()) | {"guard", "source_ref"}
            if kind != "external_permit":
                fields.add("evidence_id" if kind in validator["TERMS"] else "edge_id")
            func = getattr(Q1GraphBuilder, "add_" + kind)
            with self.subTest(kind=kind):
                self.assertEqual(fields, set(inspect.signature(func).parameters) - {"self"})

    def test_parent_contract_parameter_and_custody_receipts(self):
        case = sample()
        ctx = case["execution_context"]
        ctx["frames"][0]["args"]["pool"] = "$Router.pool"
        ctx["frames"][1]["target"] = "@pool"
        case["facts"][0] = dict(kind="custody_deduct", edge_id="item", account="@owner",
                                 asset="NFT(Collection, ItemKey)", amount="1")
        case["facts"].append(dict(kind="nft_transfer_from", edge_id="delivery", src="@this",
                                  dst="Buyer", collection="Collection", token_id="ItemKey"))
        ctx["origins"]["facts"].append(FRAME.copy())
        case["custody_receipts"] = {
            key: dict(role=role, source_ref=SRC, occurrence="release")
            for key, role in (("logic.item", "erc721_custody_debit"), ("logic.delivery", "erc721_delivery"),
                              ("logic.fact4", "public_trigger"))}
        self.accepted(case)

    def test_all_fact_kinds_and_nested_conditions_build(self):
        case = sample()
        facts = [
            dict(kind=kind, account="@owner", asset="LEDGER(Pool, Shares)")
            for kind in ("balance_deduct", "burn", "custody_deduct")
        ] + [
            dict(kind="eth_payable_in"), dict(kind="contract_eth_send", dst="Buyer"),
            dict(kind="mint", dst="Buyer", asset="ERC20(Coin)"),
            dict(kind="balance_credit", dst="Buyer", asset="LEDGER(Pool, Shares)"),
            dict(kind="external_permit", owner="Owner", asset="ERC20(Coin)"),
            dict(kind="allowance_spend", owner="Owner", spender="Buyer", asset="ERC20(Coin)"),
            dict(kind="nft_approval", owner="Owner", operator="Buyer", collection="Collection", is_for_all=True),
        ]
        for fact in facts:
            frame = "pool" if fact["kind"] == "eth_payable_in" else "logic"
            origin = dict(FRAME, frame=frame)
            if fact["kind"] in validator["APPROVAL"]:
                origin["target"] = "logic.item"
            case["execution_context"]["origins"]["facts"].append(origin)
            case["facts"].append(fact)
        deploy = case["execution_context"]["deployment"]
        deploy["flags"] = {"Pool.open": {"value": None, "source_ref": STATE}}
        deploy["lists"] = {"Pool.members": {"members": {"Buyer": True}, "closed": False, "source_ref": STATE}}
        case["facts"][0]["guard"] = [{"op": "or", "clauses": [
            {"op": "member", "list": "Pool.members", "key": "Buyer"},
            {"op": "not", "clause": {"op": "flag", "name": "$Pool.open", "expected": False}}]}]
        self.accepted(case)

    def test_rejections_identify_the_field(self):
        mutations = [
            ("execution_context.frames.2.args.owner", "Amount", "frames[2].args.owner"),
            ("execution_context.frames.2.args.owner", 17, "frames[2].args.owner"),
            ("execution_context.frames.2.args.owner", "@missing", "frames[2].args.owner"),
            ("execution_context.frames.0.args.who", "@sender", "frames[0].args.who"),
            ("execution_context.frames.1.target", "Owner", "frames[1].target"),
            ("execution_context.deployment.addresses.Router.pool.value", None, "frames[1].target"),
            ("facts.0.collection", "@this", "facts[0].collection"),
            ("facts.0.collection", "Unknown", "facts[0].collection"),
            ("facts.0.token_id", "@tokenId", "facts[0].token_id"),
            ("facts.0.token_id", "@item", "facts[0].token_id"),
            ("facts.1.asset", "ERC20(Unknown)", "facts[1].asset"),
            ("facts.1.asset", "NFT_ALL(Collection)", "facts[1].asset"),
            ("facts.1.asset", "LEDGER(Lib, Shares)", "facts[1].asset"),
            ("facts.1.asset", "NFT(Collection, @item)", "facts[1].asset"),
            ("facts.3.signed_assets", "Coin", "facts[3].signed_assets"),
            ("facts.3.enforced", "true", "facts[3].enforced"),
            ("facts.3.min_valid_signers", True, "facts[3].min_valid_signers"),
            ("facts.2.satisfies_price", True, "facts[2].satisfies_price"),
            ("facts.2.guard", [{"op": "flag", "name": "Fee", "expected": 1}], "facts[2].guard[0].expected"),
            ("facts.4.typo", True, "facts[4]: unknown fields"),
            ("facts.0.kind", "other", "facts[0].kind"),
            ("path_constraints.0.lhs", "@missing", "path_constraints[0].lhs"),
            ("execution_context.origins.facts.3.domain", "Lib", "origins.facts[3].domain"),
            ("execution_context.origins.facts.3.target", "logic.fact4", "origins.facts[3].target"),
            ("execution_context.origins.facts.3.counter_edge_paths", [], "origins.facts[3].counter_edge_paths"),
            ("execution_context.origins.facts.3.counter_edge_paths", [["logic.item"]], "counter_edge_paths[0]"),
            ("execution_context.origins.facts.3.counter_edge_paths", [["logic.fact4"]], "counter_edge_paths[0]"),
            ("custody_receipts", {"logic.item": {"role": "public_trigger", "source_ref": SRC, "occurrence": "a"}},
             "custody_receipts.logic.item"),
        ]
        for path, value, error in mutations:
            with self.subTest(path=path, value=value):
                case = sample()
                obj = case
                keys = path.replace("Router.pool", "Router/pool").split(".")
                for key in keys[:-1]:
                    obj = obj[int(key) if isinstance(obj, list) else key.replace("/", ".")]
                obj[keys[-1]] = value
                with self.assertRaisesRegex(ValueError, re.escape(error)):
                    self.validate(case)
                # The blind input additionally types amount assertions and binds custody receipts.
                if path not in ("facts.2.satisfies_price", "custody_receipts"):
                    with self.assertRaises((TypeError, ValueError, KeyError)):
                        build_from_case_dict(case).build()

    def test_partial_paths_and_concrete_item(self):
        case = sample()
        case["facts"][0]["token_id"] = 7
        case["extraction_status"] = "incomplete"
        case["notes"] = "Missing instance read."
        self.accepted(case)
        del case["execution_context"]
        case.update(facts=[], path_constraints=[])
        self.accepted(case)


class DelegationParity(unittest.TestCase):
    def test_offline_checks_match_the_consumer(self):
        # Import the synthetic schema vectors only in the coordinator test process.
        engine = SKILL.parents[2] / "experiments/372-q1-minimal-auth-graph"
        vectors = runpy.run_path(str(engine / "tests/test_delegation.py"))
        example, confirmed = vectors["example"], vectors["confirmed"]
        self.assertEqual((SKILL / "scripts/use_receipt.py").read_bytes(),
                         (engine / "q1_graph/use_receipt.py").read_bytes())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "Unit.sol").write_text("\n" * 6)
            model = root / "path.json"
            for form in ("allowance", "manager", "item", "collection"):
                case = example(form, maximum=True)
                model.write_text(json.dumps({"cases": [case]}))
                self.assertEqual(validator["check"](root, model), 1)
                self.assertEqual(len(build_from_case_dict(case, verified_uses=confirmed(case)).build().auth_edges), 1)
                for section, key, value in (("use", "version", "Old"), ("use", "target", "entry.other"),
                                            ("grant", "issuer", "Other"), ("check", "test", "omitted")):
                    invalid = json.loads(model.read_text())["cases"][0]
                    invalid["use_proofs"]["receipt"][section][key] = value
                    with self.assertRaises(ValueError):
                        validator["check_path"](root, invalid, {})
                    self.assertFalse(build_from_case_dict(invalid, verified_uses=confirmed(invalid)).build().auth_edges)
                case["use_proofs"]["receipt"]["grant"]["source_ref"] = "Unit.sol:999"
                with self.assertRaisesRegex(ValueError, "invalid span"):
                    validator["check_path"](root, case, {})
