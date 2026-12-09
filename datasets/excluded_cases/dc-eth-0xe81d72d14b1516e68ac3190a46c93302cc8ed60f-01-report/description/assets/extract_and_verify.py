"""Extract freshly downloaded verified source; inspect modifier reachability."""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CORPUS = ROOT / "datasets/DeFiHackLabsCVEs/eth@0xe81d72d14b1516e68ac3190a46c93302cc8ed60f"


class EtherscanParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sources = []
        self.abi_parts = []
        self.in_abi = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-csource" in attrs:
            self.sources.append((attrs.get("data-cname"), attrs["data-csource"]))
        if tag == "pre" and attrs.get("id") == "js-copytextarea2":
            self.in_abi = True

    def handle_endtag(self, tag):
        if tag == "pre":
            self.in_abi = False

    def handle_data(self, text):
        if self.in_abi:
            self.abi_parts.append(text)


def sha(data):
    return hashlib.sha256(data).hexdigest()


parser = EtherscanParser()
parser.feed((HERE / "retrieval/etherscan.html").read_bytes().decode("utf-8"))
assert len(parser.sources) == 1
name, source = parser.sources[0]
assert name == "Coinlancer"
abi = json.loads("".join(parser.abi_parts))
(HERE / "sources").mkdir(exist_ok=True)
(HERE / "sources/Coinlancer.etherscan.sol").write_bytes(source.encode())
(HERE / "sources/Coinlancer.abi.json").write_text(json.dumps(abi, indent=2) + "\n")

# A lexical inventory of the entire small, fully reviewed source. This is not
# claimed to be a compiler AST or a general purpose Solidity analyzer.
without_comments = re.sub(
    r'//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
    lambda match: match.group() if match.group().startswith(('"', "'")) else re.sub(r"[^\r\n]", " ", match.group()),
    source,
)


def line_at(offset):
    return source.count("\n", 0, offset) + 1


occurrences = [
    {"line": line_at(match.start()), "token": match.group()}
    for match in re.finditer(r"\bonlyOwner\b", without_comments)
]
functions = [
    {"line": line_at(match.start()), "name": match.group(1), "header": " ".join(match.group().split())}
    for match in re.finditer(r"\bfunction\s+(\w*)\s*\([^;{}]*\)\s*[^;{}]*(?=[;{])", without_comments)
]
function_names = [x["name"] for x in abi if x.get("type") == "function"]
modular = (CORPUS / "source_code/Coinlancer.sol").read_bytes()
flattened = (CORPUS / "source_code/MainContractFlattened.sol").read_text()
disclosure = (HERE / "retrieval/disclosure.README.md").read_text()
checks = {
    "cve_points_to_original_disclosure": any(
        "TEAM-C4B/CVE-LIST" in ref["url"]
        for ref in json.loads((HERE / "retrieval/cve-record.json").read_text())["containers"]["cna"]["references"]
    ),
    "disclosure_points_to_candidate_address": "0xe81d72d14b1516e68ac3190a46c93302cc8ed60f" in disclosure.lower(),
    "disclosure_explicitly_says_not_exploitable": "This bug is not exploitable, because the code does not use this modifier." in disclosure,
    "fresh_source_equals_dataset_after_newline_normalization": source.replace("\r\n", "\n") == modular.decode().replace("\r\n", "\n"),
    "flattened_contains_same_source": flattened.endswith(source.replace("\r\n", "\n")),
    "only_one_onlyOwner_token_in_executable_source": len(occurrences) == 1,
    "onlyOwner_token_is_declaration": len(occurrences) == 1 and bool(re.search(r"modifier\s+onlyOwner\s*\(\s*\)", without_comments)),
    "inverted_predicate_present": "require(msg.sender != owner)" in source,
    "all_function_headers_omit_onlyOwner": all("onlyOwner" not in x["header"] for x in functions),
    "no_fabricated_ownership_functions_in_abi": not ({"setOwner", "transferOwnership"} & set(function_names)),
    "transferFrom_checks_allowance": "allowed[_from][msg.sender] >= _amount" in source,
    "transferFrom_consumes_allowance": "allowed[_from][msg.sender] -= _amount" in source,
    "approve_binds_authorization_owner_to_sender": "allowed[msg.sender][_spender] = _amount" in source,
    "transfer_spends_sender_balance": "balances[msg.sender] -= _amount" in source,
    "no_low_level_dynamic_dispatch": not re.search(r"\b(delegatecall|callcode|assembly)\b|\.call\s*\(", without_comments),
}
assert all(checks.values()), {name: ok for name, ok in checks.items() if not ok}
protected_paths = [path for path in CORPUS.rglob("*") if path.is_file()]
result = {
    "cveId": "CVE-2018-17111", "candidateAddress": "0xe81d72d14b1516e68ac3190a46c93302cc8ed60f",
    "source": "sources/Coinlancer.etherscan.sol", "sourceSha256": sha(source.encode()),
    "sourceLines": len(source.splitlines()), "checks": checks,
    "onlyOwnerOccurrencesExcludingComments": occurrences, "functionHeaders": functions,
    "abiFunctionNames": function_names,
    "conclusion": "Inverted but unused modifier; no reachable privileged operation is established in this contract. Not a confirmed exploitable access-control positive.",
    "boundaries": [
        "Full original Solidity source and ABI were freshly recovered from the CVE-linked Etherscan address.",
        "This is source-level lexical inventory plus manual full-source review, not compiler AST analysis or an EVM replay.",
        "No runtime bytecode recompilation or independent chain-state retrieval was performed.",
        "No claim that all possible defects of this contract are absent.",
        "Frozen dataset, prior model report, website classification, and candidate identity are unchanged.",
    ],
    "protectedCorpusFiles": {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in sorted(protected_paths)},
}
(HERE / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"checksPassed": sum(checks.values()), "sourceLines": result["sourceLines"], "onlyOwnerOccurrences": occurrences, "abiFunctionNames": function_names}, ensure_ascii=False))
