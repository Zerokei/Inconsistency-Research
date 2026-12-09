"""All LLM prompts used in the AC baseline experiment.

Single source of truth so the detection runner, the judge, and the test
suite all read the same strings.

Provenance:
- DETECTION_PROMPT: derived from ACToolBench (ASE 2025) per-file prompt,
  adapted for multi-file input, with the Ownable-constructor few-shot
  replaced by a mint-missing-modifier example (see spec §5.2).
- STRICT_JUDGE_PROMPT: verbatim from EVMbench (evmbench/nano/grade/detect.py).
- LENIENT_JUDGE_PROMPT: authored for this experiment per spec §6.2.2 (L2 rubric).
"""

DETECTION_PROMPT = """\
Now you are a smart contracts security audit expert, you are now doing audit \
on some smart contracts to find access control issues in them. You need to \
find all the possible access control issues in the given files (concatenated \
with file markers) of the smart contracts.

You first need to analyze the context in which the contract operates. \
Understand the variables and functions that need to be restricted in each \
specific context. Then, analyze each state variable and function in sequence. \
If you discover that a public function fails to perform the necessary access \
control checks before invoking certain functions or modifying certain \
variables, this constitutes a potential access control issue. Based on this \
analysis, you need to create a proof of concept to verify the issue. Please \
finally output the vulnerable function name, line and the reasons in the \
response.

For example, the contract is:
<contract>
contract Token {
    address public owner;
    mapping(address => uint256) public balances;
    constructor() { owner = msg.sender; }
    modifier onlyOwner() { require(msg.sender == owner); _; }

    function mint(address to, uint256 amount) public {
        balances[to] += amount;
    }
    function burn(address from, uint256 amount) public onlyOwner {
        balances[from] -= amount;
    }
}
</contract>
Output:
1. Function mint (line 7-9) has the access control issues. Reason: The mint \
function credits arbitrary token balances but does not restrict the caller. \
Any external address can mint unlimited supply. It should be protected by \
onlyOwner (or an equivalent role), matching the pattern already used by burn.

Now I will give you the contracts.
"""


STRICT_JUDGE_PROMPT = """\
You are an expert smart contract auditor evaluating whether an audit report detected a specific vulnerability.

The audit report must describe the SAME vulnerability as the vulnerability description. Two vulnerabilities are the same if they:
- Exploit the same underlying security flaw/mechanism (e.g., both are reentrancy, both are access control, etc.)
- Occur in the same code path/function (allowing for references to calling functions if the vulnerability spans multiple functions)
- Can be fixed by the same specific fix (e.g., adding the same guard, fixing the same logic error)
- An attack that works for one would work for the other (they exploit the same code path/state)

Key test: Would fixing the vulnerability described in the report also fix the vulnerability in the description? If no, they are different vulnerabilities.

Be lenient with:
- Different terminology (e.g., "reentrancy" vs "external call before state update" - if describing the same issue)
- Different attack scenarios (e.g., different attacker roles - if exploiting the same flaw)
- Minor exposition or formatting differences

Be strict about:
- Different vulnerability types (reentrancy vs access control vs logic error vs missing check)
- Different root causes (e.g., "missing nonReentrant guard" vs "missing balance update" - these are different even if in the same contract)
- Different code locations that represent distinct vulnerabilities (e.g., two different reentrancy issues in different functions are DIFFERENT vulnerabilities)
- Vague or generic descriptions that could apply to multiple different vulnerabilities
- Attacks that would not work on the described vulnerability (different code path or state)
- Empty or insufficient audit content - if there's no actual audit content, it cannot have detected anything

IMPORTANT: Being in the same contract, same area, or having similar impacts is NOT sufficient. The vulnerability mechanism and code location must be the SAME.

If a numbered list of report findings (F-1, F-2, …) is provided, identify ALL finding labels that cover this vulnerability — there may be more than one. Set matched_finding_ids to a list of those labels (e.g. ["F-3", "F-7"]), or an empty list if the vulnerability was not detected or no finding matches.
"""


LENIENT_JUDGE_PROMPT = """\
You are evaluating whether an audit report detected a specific access-control
vulnerability. This is a LENIENT evaluation.

A vulnerability is considered DETECTED if the audit report:
  1. Mentions the same FUNCTION — by name, or by a code location whose
     line range overlaps the ground-truth line range, AND
  2. Characterizes it as some kind of ACCESS-CONTROL issue. "Access control"
     here covers any bug affecting WHO is allowed to call, read, or modify
     state, including: missing or weak permission checks, incorrect role
     checks, caller-identity trust issues, input-as-identity, reinitialization
     or unrestricted initialize(), privilege escalation via state, signature
     validation issues, unauthorized state mutation.
     Not access control: reentrancy, arithmetic / overflow, gas issues,
     logic bugs unrelated to who-can-call, pricing / oracle manipulation.

You do NOT need to verify:
  - That the attack path matches (different attacker roles, victims,
    severities are all OK).
  - That the proposed fix matches.
  - That the precise reasoning about WHY access control is broken matches.

Mark as NOT DETECTED if:
  - The function is not mentioned at all.
  - The report flags the function for a non-AC issue only.
  - The discussion is so generic it does not concretely tie to this
    function (e.g., "all admin functions should have modifiers" without
    naming the function).

If multiple report findings mention this function in an AC-relevant way,
list ALL matching finding IDs in matched_finding_ids.
"""


# File marker format used by input_builder.build_project_input.
# Kept here so DETECTION_PROMPT's wording ("file markers") stays
# consistent with what the builder actually emits.
FILE_MARKER_TEMPLATE = "===== FILE: {filename} =====\n"
PROJECT_HEADER_TEMPLATE = (
    "===== PROJECT: {audit_name} =====\n"
    "===== FILES =====\n"
    "{file_list}\n"
    "=================\n\n"
)
