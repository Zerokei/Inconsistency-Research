"""Lexical call and token-debit facts for the delegated-payer census.

This module recognizes syntax only. It does not decide whether a call is
authorized, whether its path can succeed, or whether an address is a victim.
Ambiguous ERC-20/ERC-721 transfer-shaped calls are conservatively omitted.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Iterable, Mapping


_IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*")
_LEX_TOKEN = re.compile(
    r"0[xX][0-9a-fA-F]+|[A-Za-z_$][\w$]*|\d+|"
    r"=>|==|!=|<=|>=|&&|\|\||\+\+|--|\+=|-=|\.\.\.|[^\s]"
)
_SKIP_CALLS = {
    "if", "for", "while", "do", "return", "emit", "require", "assert",
    "revert", "new", "delete", "keccak256", "sha256", "ecrecover",
    "blockhash", "addmod", "mulmod", "selfdestruct", "type", "address",
}
_TRANSFER_FROM_SELECTOR = "0x23b872dd"
_TRANSFER_FROM_SIGNATURE = "transferFrom(address,address,uint256)"
_STATE_QUALIFIERS = {"public", "private", "internal", "external", "immutable", "constant", "override"}


@lru_cache(maxsize=2)
def _parsed_declarations(source: str) -> list[dict[str, Any]]:
    from solidity import parse
    return parse(source).get("contracts", [])


def _matching(tokens: list[str], start: int, left: str, right: str) -> int | None:
    depth = 0
    for index in range(start, len(tokens)):
        if tokens[index] == left:
            depth += 1
        elif tokens[index] == right:
            depth -= 1
            if depth == 0:
                return index
    return None


def _arguments(tokens: list[str], open_paren: int) -> tuple[tuple[str, ...], ...] | None:
    close_paren = _matching(tokens, open_paren, "(", ")")
    if close_paren is None:
        return None
    if close_paren == open_paren + 1:
        return ()
    result: list[tuple[str, ...]] = []
    current: list[str] = []
    stack: list[str] = []
    paired = {")": "(", "]": "[", "}": "{"}
    for token in tokens[open_paren + 1:close_paren]:
        if token == "," and not stack:
            result.append(tuple(current))
            current = []
            continue
        current.append(token)
        if token in "([{":
            stack.append(token)
        elif token in ")]}" and stack and stack[-1] == paired[token]:
            stack.pop()
    result.append(tuple(current))
    return tuple(result)


def _call_sites(
    fn: dict[str, Any],
) -> Iterable[tuple[int, str | None, str, tuple[tuple[str, ...], ...], int]]:
    tokens = list(fn.get("body_tokens", ()))
    lines = list(fn.get("body_token_lines", ()))
    for index, name in enumerate(tokens[:-1]):
        if not _IDENTIFIER.fullmatch(name) or tokens[index + 1] != "(":
            continue
        args = _arguments(tokens, index + 1)
        if args is None:
            continue
        qualifier = None
        if index >= 2 and tokens[index - 1] == "." and _IDENTIFIER.fullmatch(tokens[index - 2]):
            qualifier = tokens[index - 2]
        line = lines[index] if index < len(lines) else int(fn.get("start_line", 0))
        yield index, qualifier, name, args, line


def _library_names(libraries: Any) -> set[str]:
    if libraries is None:
        return set()
    if isinstance(libraries, Mapping):
        return {str(name) for name in libraries}
    return {str(name) for name in libraries}


def local_calls(
    fn: dict[str, Any],
    libraries: set[str] | frozenset[str] | Iterable[str],
) -> list[tuple[str | None, str, tuple[tuple[str, ...], ...], int]]:
    """Return unqualified calls and explicit super/same-file library calls.

    Unqualified calls are potential same-contract edges; the caller should
    retain only names and arities that resolve to local implementations.
    Qualified calls are included only for `super` and parsed same-file library
    names. External object calls and casts are omitted.
    """
    tokens = list(fn.get("body_tokens", ()))
    known_libraries = _library_names(libraries)
    result = []
    for index, qualifier, name, args, line in _call_sites(fn):
        if name in _SKIP_CALLS:
            continue
        if index and tokens[index - 1] == ".":
            if index >= 2 and tokens[index - 2] == "super":
                result.append(("super", name, args, line))
            elif index >= 2 and tokens[index - 2] in known_libraries:
                result.append((tokens[index - 2], name, args, line))
            continue
        if qualifier is None:
            result.append((None, name, args, line))
    return result


def _parameter_types(fn: dict[str, Any]) -> dict[str, str]:
    return {
        str(parameter["name"]): str(parameter.get("type", ""))
        for parameter in fn.get("parameters", ())
        if parameter.get("name")
    }


def _is_erc20_type(type_name: str) -> bool:
    return bool(re.search(r"\b(?:I?ERC20(?:Metadata|Extended|Burnable|Permit)?|I?BEP20)\b", type_name)) \
        and not bool(re.search(r"ERC721|ERC1155", type_name))


@lru_cache(maxsize=2)
def _source_metadata(source: str) -> tuple[set[str], list[dict[str, Any]]]:
    """Cache likely fungible types and parsed declarations for this source."""
    declarations = _parsed_declarations(source)
    by_name = {declaration["name"]: declaration for declaration in declarations}
    fungible_types: set[str] = set()
    for declaration in declarations:
        name = declaration["name"]
        if re.search(r"(?:IERC20|ERC20|BEP20)", name, re.I) and not re.search(
            r"ERC721|ERC1155|NFT", name, re.I
        ):
            fungible_types.add(name)
    for declaration in declarations:
        if declaration.get("kind") not in {"contract", "interface"}:
            continue
        names = {function.get("name") for function in declaration.get("functions", ())}
        if {"transfer", "transferFrom", "balanceOf"} <= names and (
            "allowance" in names or "totalSupply" in names
        ):
            if not re.search(r"ERC721|ERC1155|NFT", declaration["name"], re.I):
                fungible_types.add(declaration["name"])

    changed = True
    while changed:
        changed = False
        for declaration in declarations:
            if declaration["name"] in fungible_types:
                continue
            base_names = [base.split("(")[0].split(".")[-1].strip() for base in declaration.get("bases", ())]
            if any(base in fungible_types for base in base_names):
                fungible_types.add(declaration["name"])
                changed = True
    return fungible_types, list(declarations)


def _erc20_names(source: str, fn: dict[str, Any]) -> set[str]:
    fungible_types, declarations = _source_metadata(source)
    names = {
        name for name, type_name in _parameter_types(fn).items()
        if any(
            type_word in fungible_types
            or (re.search(r"(?:IERC20|ERC20|BEP20)", type_word, re.I)
                and not re.search(r"ERC721|ERC1155|NFT", type_word, re.I))
            for type_word in re.findall(_IDENTIFIER, type_name)
        )
        and not re.search(r"ERC721|ERC1155|NFT", type_name, re.I)
    }

    # Function-local typed declarations.
    body = list(fn.get("body_tokens", ()))
    for index in range(len(body) - 1):
        if body[index] in fungible_types and _IDENTIFIER.fullmatch(body[index + 1]):
            names.add(body[index + 1])

    # State variables are restricted to the containing declaration by source
    # line. If the lexical parser cannot identify a unique declaration, they
    # are not used to classify an otherwise ambiguous receiver.
    start_line = int(fn.get("start_line", 0))
    containing = [
        declaration for declaration in declarations
        if declaration.get("start_line", 0) <= start_line <= declaration.get("end_line", 0)
    ]
    if len(containing) == 1:
        by_name = {declaration["name"]: declaration for declaration in declarations}
        lineage = []
        visited = set()
        pending = [containing[0]]
        while pending:
            declaration = pending.pop()
            if declaration["name"] in visited:
                continue
            visited.add(declaration["name"])
            lineage.append(declaration)
            for base in declaration.get("bases", ()):
                base_name = base.split("(")[0].split(".")[-1].strip()
                if base_name in by_name:
                    pending.append(by_name[base_name])
        state = [token for declaration in lineage for token in declaration.get("state_tokens", ())]
        for index in range(len(state) - 1):
            if (state[index] in fungible_types
                    or (re.search(r"(?:IERC20|ERC20|BEP20)", state[index], re.I)
                        and not re.search(r"ERC721|ERC1155|NFT", state[index], re.I))):
                name_index = index + 1
                while name_index < len(state) and state[name_index] in _STATE_QUALIFIERS:
                    name_index += 1
                if name_index < len(state) and _IDENTIFIER.fullmatch(state[name_index]):
                    names.add(state[name_index])
    return names


def _receiver_is_erc20(
    tokens: list[str],
    method_index: int,
    erc20_names: set[str],
    fungible_types: set[str],
) -> bool:
    if method_index < 2 or tokens[method_index - 1] != ".":
        return False
    receiver = tokens[method_index - 2]
    if receiver in erc20_names:
        return True

    # Explicit casts such as IERC20(token).transferFrom(...).
    close = method_index - 2
    if close < 0 or tokens[close] != ")":
        return False
    depth = 0
    open_paren = None
    for index in range(close, -1, -1):
        if tokens[index] == ")":
            depth += 1
        elif tokens[index] == "(":
            depth -= 1
            if depth == 0:
                open_paren = index
                break
    if open_paren is None or open_paren == 0:
        return False
    cast_type = tokens[open_paren - 1]
    return _is_erc20_type(cast_type) or (
        cast_type in fungible_types
        or (re.search(r"(?:IERC20|ERC20|BEP20)", cast_type, re.I)
            and not re.search(r"ERC721|ERC1155|NFT", cast_type, re.I))
    )


def _expression(tokens: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(token for token in tokens if token not in {"memory", "calldata"})


@lru_cache(maxsize=2)
def _transfer_from_selectors(source: str) -> set[str]:
    """Find selector names explicitly defined as the ERC20 transferFrom selector."""
    values = {_TRANSFER_FROM_SELECTOR}
    tokens = _lex_with_strings(source)
    for index, token in enumerate(tokens):
        if token not in {"bytes4", "uint32"}:
            continue
        end = next((i for i in range(index + 1, len(tokens)) if tokens[i] == ";"), None)
        if end is None:
            continue
        declaration = tokens[index:end]
        if "constant" not in declaration or "=" not in declaration:
            continue
        assignment = declaration.index("=")
        names = [part for part in declaration[1:assignment] if _IDENTIFIER.fullmatch(part)]
        if not names:
            continue
        rhs = declaration[assignment + 1:]
        if _TRANSFER_FROM_SELECTOR in [part.lower() for part in rhs] or any(
            _unquote(part) == _TRANSFER_FROM_SIGNATURE for part in rhs
        ):
            values.add(names[-1])
    return values


def _unquote(token: str) -> str:
    if len(token) >= 2 and token[0] in {"'", '"'} and token[-1] == token[0]:
        return token[1:-1]
    return token


@lru_cache(maxsize=64)
def _lex_with_strings(source: str) -> list[str]:
    """Tokenize Solidity while preserving string literals and removing comments."""
    return [token for token, _ in _lex_with_strings_and_lines(source)]


def _lex_with_strings_and_lines(
    source: str,
    initial_line: int = 1,
) -> list[tuple[str, int]]:
    result: list[tuple[str, int]] = []
    index = 0
    line = initial_line
    while index < len(source):
        if source[index].isspace():
            if source[index] == "\n":
                line += 1
            index += 1
            continue
        if source.startswith("//", index):
            end = source.find("\n", index)
            index = len(source) if end < 0 else end
            continue
        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            stop = len(source) if end < 0 else end + 2
            line += source.count("\n", index, stop)
            index = stop
            continue
        start = index
        token_line = line
        if source[index] in "uUxX" and index + 1 < len(source) and source[index + 1] in "'\"":
            index += 1
        if source[index] in "'\"":
            quote = source[index]
            index += 1
            while index < len(source):
                if source[index] == "\\":
                    index += 2
                elif source[index] == quote:
                    index += 1
                    break
                else:
                    if source[index] == "\n":
                        line += 1
                    index += 1
            result.append((source[start:index], token_line))
            continue
        match = _LEX_TOKEN.match(source, index)
        if match is None:
            index += 1
            continue
        result.append((match.group(0), token_line))
        index += len(match.group(0))
    return result


def _raw_body(fn: dict[str, Any], source: str) -> tuple[list[str], list[int]]:
    """Return one function body with literal strings preserved."""
    start, end = int(fn.get("start_offset", 0)), int(fn.get("end_offset", 0))
    if not end or end <= start:
        return list(fn.get("body_tokens", ())), list(fn.get("body_token_lines", ()))
    fragment = source[start:end]
    token_lines = _lex_with_strings_and_lines(fragment, source.count("\n", 0, start) + 1)
    tokens = [token for token, _ in token_lines]
    try:
        open_brace = tokens.index("{")
    except ValueError:
        return list(fn.get("body_tokens", ())), list(fn.get("body_token_lines", ()))
    close_brace = _matching(tokens, open_brace, "{", "}")
    if close_brace is None:
        return list(fn.get("body_tokens", ())), list(fn.get("body_token_lines", ()))
    body = tokens[open_brace + 1:close_brace]
    lines = [line for _, line in token_lines[open_brace + 1:close_brace]]
    return body, lines


def _call_sites_from_tokens(
    tokens: list[str],
    lines: list[int],
    fn: dict[str, Any],
) -> Iterable[tuple[int, str | None, str, tuple[tuple[str, ...], ...], int]]:
    for index, name in enumerate(tokens[:-1]):
        if not _IDENTIFIER.fullmatch(name) or tokens[index + 1] != "(":
            continue
        args = _arguments(tokens, index + 1)
        if args is None:
            continue
        qualifier = None
        if index >= 2 and tokens[index - 1] == "." and _IDENTIFIER.fullmatch(tokens[index - 2]):
            qualifier = tokens[index - 2]
        line = lines[index] if index < len(lines) else int(fn.get("start_line", 0))
        yield index, qualifier, name, args, line


def _encoded_local_name(tokens: list[str], encode_index: int) -> str | None:
    statement_start = encode_index
    while statement_start > 0 and tokens[statement_start - 1] not in {";", "{"}:
        statement_start -= 1
    equals = next((i for i in range(statement_start, encode_index) if tokens[i] == "="), None)
    if equals is None or equals == statement_start:
        return None
    name = tokens[equals - 1]
    if not _IDENTIFIER.fullmatch(name):
        return None
    reassigned = any(
        tokens[index] == name and index + 1 < len(tokens)
        and tokens[index + 1] in {"=", "+=", "-=", "++", "--"}
        for index in range(encode_index + 1, len(tokens))
    )
    return None if reassigned else name


def _encoded_expression(tokens: list[str], encode_index: int) -> tuple[str, ...] | None:
    open_paren = encode_index + 1
    close_paren = _matching(tokens, open_paren, "(", ")")
    if close_paren is None:
        return None
    start = encode_index
    if start >= 2 and tokens[start - 1] == "." and tokens[start - 2] == "abi":
        start -= 2
    return tuple(tokens[start:close_paren + 1])


def _contains_sequence(values: tuple[str, ...], sequence: tuple[str, ...]) -> bool:
    return bool(sequence) and any(
        values[index:index + len(sequence)] == sequence
        for index in range(len(values) - len(sequence) + 1)
    )


def _helper_executes_bytes(
    source: str,
    helper_name: str,
    argument_index: int,
    argument_count: int,
    owner_name: str | None,
) -> bool:
    """Verify this helper argument is a bytes parameter sent to a call."""
    declarations = _parsed_declarations(source)
    for declaration in declarations:
        if owner_name is not None and declaration.get("name") != owner_name:
            continue
        for candidate in declaration.get("functions", ()):
            if (candidate.get("name") != helper_name or not candidate.get("has_body")
                    or len(candidate.get("parameters", ())) != argument_count):
                continue
            parameters = candidate.get("parameters", ())
            if argument_index >= len(parameters):
                continue
            parameter = parameters[argument_index]
            parameter_name = parameter.get("name")
            if not parameter_name or not re.search(r"\bbytes(?:\d+)?\b", parameter.get("type", "")):
                continue
            for _, _, call_name, args, _ in _call_sites(candidate):
                if call_name not in {"call", "functionCall", "functionCallWithValue"}:
                    continue
                # Solidity address.call(data) and OpenZeppelin
                # Address.functionCall(target, data) use different slots.
                if call_name == "call" and len(args) >= 7:
                    # Yul call(gas, destination, value, inputOffset,
                    # inputSize, outputOffset, outputSize).
                    data_slot = 3
                else:
                    data_slot = 0 if call_name == "call" else 1
                if len(args) > data_slot and parameter_name in args[data_slot]:
                    return True
    return False


def _containing_declaration_name(fn: dict[str, Any], source: str) -> str | None:
    _, declarations = _source_metadata(source)
    line = int(fn.get("start_line", 0))
    matches = [
        declaration for declaration in declarations
        if declaration.get("start_line", 0) <= line <= declaration.get("end_line", 0)
    ]
    return matches[0]["name"] if len(matches) == 1 else None


def _selector_encoded_sinks(
    fn: dict[str, Any],
    source: str,
    libraries: Any,
) -> list[tuple[tuple[str, ...], int, str]]:
    """Recognize fixed calldata only when that data reaches a verified call."""
    body_tokens = set(fn.get("body_tokens", ()))
    if not ({"encodeWithSelector", "encodeWithSignature"} & body_tokens):
        return []
    selectors = _transfer_from_selectors(source)
    known_libraries = _library_names(libraries)
    tokens, lines = _raw_body(fn, source)
    calls = list(_call_sites_from_tokens(tokens, lines, fn))
    encodings = []
    for index, qualifier, name, args, line in calls:
        if name not in {"encodeWithSelector", "encodeWithSignature"} or qualifier != "abi" or len(args) < 4:
            continue
        first = _unquote("".join(args[0])).strip()
        if name == "encodeWithSignature":
            if first != _TRANSFER_FROM_SIGNATURE:
                continue
        elif first not in selectors:
            continue
        expression = _encoded_expression(tokens, index)
        if expression is not None:
            encodings.append((index, _expression(args[1]), line, expression))

    results = []
    for index, payer, line, encoded_expr in encodings:
        assigned_name = _encoded_local_name(tokens, index)
        for _, qualifier, name, args, _ in calls:
            arg_index = next(
                (arg_i for arg_i, arg in enumerate(args)
                 if _contains_sequence(arg, encoded_expr)
                 or (assigned_name is not None and arg == (assigned_name,))),
                None,
            )
            if arg_index is None:
                continue
            if name in {"call", "functionCall", "functionCallWithValue"}:
                # The encoded calldata itself must occupy the call's data
                # argument, not a value/gas/target argument.
                data_slot = 0 if name == "call" else 1
                if arg_index != data_slot:
                    continue
                results.append((payer, line, "encoded-transferFrom"))
                break
            is_local_or_library = qualifier is None or qualifier == "super" or qualifier in known_libraries
            owner_name = qualifier if qualifier in known_libraries else _containing_declaration_name(fn, source)
            if is_local_or_library and _helper_executes_bytes(source, name, arg_index, len(args), owner_name):
                results.append((payer, line, "encoded-transferFrom-helper"))
                break
    return results


def fixed_sinks(
    fn: dict[str, Any],
    source: str,
    libraries: Any,
) -> list[tuple[tuple[str, ...], int, str]]:
    """Return direct fixed token-debit sink facts for one function body.

    Each result is (payer_tokens, source_line, form). The caller should use
    local_calls to follow same-file internal/library implementations and
    report the line at which the actual sink occurs.

    Direct typed IERC20/BEP20 transferFrom calls and fixed ERC20 selector
    encodings are recognized. Calls on untyped receivers are omitted because
    transferFrom has the same shape as ERC-721, and three-argument
    safeTransferFrom is ambiguous with ERC-721. Bare implementations do not
    count as external sinks.
    """
    tokens = list(fn.get("body_tokens", ()))
    erc20_names = _erc20_names(source, fn)
    fungible_types, _ = _source_metadata(source)
    results = []
    for index, _, name, args, line in _call_sites(fn):
        if name not in {"transferFrom", "safeTransferFrom"}:
            continue
        if not _receiver_is_erc20(tokens, index, erc20_names, fungible_types) or len(args) != 3:
            continue
        payer = _expression(args[0])
        if payer:
            results.append((payer, line, "typed-erc20-transferFrom"))
    results.extend(_selector_encoded_sinks(fn, source, libraries))
    return sorted(set(results), key=lambda item: (item[1], item[0], item[2]))
