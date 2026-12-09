"""Regression tests for boundaries that affect workload and known-case matching."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"69-token-debit-census"))
sys.path.insert(0, str(HERE))
from flow import assess_source


def test_argument_flow_is_specific_to_entry_and_fixed_operation():
    fixture = """
    interface IERC20 { function transferFrom(address a, address b, uint q) external returns(bool); }
    contract Parent {
        struct Instruction { address payer; address dest; }
        function _pay(IERC20 t, address provider, address d, uint n) internal {
            t.transferFrom(provider, d, n);
        }
    }
    contract Payments is Parent {
        function forParty(IERC20 t, Instruction calldata i, uint n) external {
            _pay(t, i.payer, i.dest, n);
        }
        function self(IERC20 t, address d, uint n) external { _pay(t, msg.sender, d, n); }
        function mandatory(IERC20 t, address payer, uint n) external {
            require(payer == msg.sender); _pay(t, payer, address(this), n);
        }
        function optional(IERC20 t, address payer, uint n, bool check) external {
            if (check) { require(payer == msg.sender); } _pay(t, payer, address(this), n);
        }
        function raw(address target, bytes calldata data) external { target.call(data); }
    }"""
    entries=assess_source(fixture, [], [])
    by_name={e["signature"].split("(")[0]:{f["payer"] for f in e["effects"]} for e in entries}
    assert by_name=={"forParty":{"#1.payer"},"self":{"@caller"},"mandatory":{"@caller"},
                     "optional":{"#1"},"raw":set()}


def test_unexecuted_payload_and_nft_calls_do_not_imply_fungible_payment():
    fixture = """
    interface IERC721 { function transferFrom(address from, address to, uint tokenId) external; }
    contract Instructions {
        function describe(address payer, address d, uint n) external returns(bytes memory) {
            return abi.encodeWithSelector(0x23b872dd, payer, d, n);
        }
        function collect(IERC721 item, address from, address to, uint id) external {
            item.transferFrom(from, to, id);
        }
    }"""
    assert not any(e["effects"] for e in assess_source(fixture,[],[]))


def test_fixed_encoded_instruction_reaches_the_data_argument():
    fixture = """
    contract Payments {
        bytes4 constant S = bytes4(keccak256("transferFrom(address,address,uint256)"));
        function forward(address t, bytes memory b) internal { t.call(b); }
        function literal(address t, address u, uint q) external {
            forward(t, abi.encodeWithSignature("transferFrom(address,address,uint256)", u, address(this), q));
        }
        function selector(address t, address u, uint q) external {
            t.call(abi.encodeWithSelector(S,u,address(this),q));
        }
        function unused(address t, address u, uint q, bytes memory data) external {
            bytes memory ignored = abi.encodeWithSelector(S,u,address(this),q);
            t.call(data);
        }
    }"""
    entries=assess_source(fixture, [], [])
    by_name={e["signature"].split("(")[0]:{f["payer"] for f in e["effects"]} for e in entries}
    assert by_name == {"literal":{"#1"}, "selector":{"#1"}, "unused":set()}


def test_helper_using_only_payload_length_is_not_a_payment():
    fixture = """
    contract Receipts {
        function invoke(address t, bytes memory b, bytes memory data) internal {
            t.call{gas:b.length}(data);
        }
        function record(address t, address u, uint q, bytes calldata data) external {
            invoke(t, abi.encodeWithSignature("transferFrom(address,address,uint256)", u, t, q), data);
        }
    }"""
    assert not assess_source(fixture, [], [])[0]["effects"]


def test_inherited_typed_storage_with_qualifiers():
    fixture = """
    interface IERC20 {
        function transferFrom(address from,address to,uint n) external returns(bool);
    }
    contract Parent {
        IERC20 public immutable token;
        constructor(IERC20 token_) { token = token_; }
    }
    abstract contract Payer is Parent {
        function receiveFor(address u,uint q) public { token.transferFrom(u,address(this),q); }
    }"""
    assert any(f["payer"]=="#0" for e in assess_source(fixture,[],[]) for f in e["effects"])
