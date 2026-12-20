"""Opt-in, advisory checks for explicit job configuration. Never sends inference."""

import re
import json
import math
import stringprep
from socket import inet_aton
from typing import Any, TypeGuard
from pathlib import Path
from unicodedata import category, combining, normalize
from urllib.parse import SplitResult, unquote, urlsplit
from collections.abc import Iterable

CHAT_CREATE = "https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create"
RESPONSES_CREATE = "https://developers.openai.com/api/reference/resources/responses/methods/create"
METADATA = json.loads(Path(__file__).with_name("job_input_rules.json").read_text())


def diagnostic(code: str, path: str, allowed: list[Any], source: str) -> dict[str, Any]:
    return dict(code=code, path=path, allowed=allowed, source=source, metadata_version=METADATA["version"])


def check_responses_request(body: object) -> list[dict[str, Any]]:
    """Responses only: warn about a non-null top-level retired prompt field."""
    if not isinstance(body, dict) or body.get("prompt") is None:
        return []
    return [
        diagnostic(
            "saved_prompts_deprecated",
            "/prompt",
            ["inline model, instructions, and input"],
            "https://developers.openai.com/api/docs/guides/prompting/migrate-from-prompt-object",
        )
    ]


def _is_finite_number(value: object) -> TypeGuard[int | float]:
    return (isinstance(value, int) and not isinstance(value, bool)) or (
        isinstance(value, float) and math.isfinite(value)
    )


def _top_logprobs_error(top: object, chat: bool) -> str | None:
    if top is None:
        return None
    # Python sends 1.0 as a decimal token. Chat's model-specific limit can vary,
    # but every JSON integer must fit the API's signed 64-bit representation.
    if not isinstance(top, int) or isinstance(top, bool):
        return "invalid_type"
    if top < 0 or top >= 2**63 or (not chat and top > 20):
        return "out_of_range"
    return None


def _check_logprobs(
    settings: dict[str, Any], chat: bool, requires_none: bool, rule: dict[str, Any]
) -> list[dict[str, Any]]:
    logprobs = settings.get("logprobs")
    top = settings.get("top_logprobs")
    top_error = _top_logprobs_error(top, chat)
    if chat:
        return _check_chat_logprobs(logprobs, top is not None, top_error, requires_none, rule)

    result = []
    if logprobs is not None:
        result.append(diagnostic("unsupported_parameter", "/logprobs", ["omit logprobs"], RESPONSES_CREATE))
    use_top = "use a JSON integer such as 2" if requires_none else "use a JSON integer such as 0"
    if top_error == "out_of_range":
        use_top = "use an integer from 0 to 20"
    if not requires_none:
        if top_error:
            result.append(diagnostic(top_error, "/top_logprobs", ["omit field", use_top], RESPONSES_CREATE))
        return result

    fix_top = top_error is not None or (top is not None and top > 0)
    include = settings.get("include")
    item = "message.output_text.logprobs"
    too_long = isinstance(include, (list, tuple)) and len(include) > 16_384
    if too_long:
        result.append(diagnostic("include_budget", "/include", ["review include separately"], RESPONSES_CREATE))
    included = not too_long and isinstance(include, (list, tuple)) and item in include

    if not fix_top and not included:
        return result
    keep_effort = "omit top_logprobs or set it to 0"
    # Changing the count alone may leave a log probability request in an unscanned array.
    if included or too_long:
        remove = f"remove every {item} entry from include"
        keep_effort = f"set top_logprobs=0 and {remove}" if fix_top else remove
    allowed = [keep_effort]
    if "none" in rule["efforts"]:
        allowed.append(f"{use_top} with reasoning.effort=none" if top_error else "reasoning.effort=none")
    if top_error:
        result.append(diagnostic(top_error, "/top_logprobs", allowed, RESPONSES_CREATE))
    else:
        path = "/include" if included else "/top_logprobs"
        result.append(diagnostic("requires_none_effort", path, allowed, rule["source"]))
    return result


def _check_chat_logprobs(
    logprobs: object, has_top: bool, top_error: str | None, requires_none: bool, rule: dict[str, Any]
) -> list[dict[str, Any]]:
    invalid = {}
    if logprobs is not None and not isinstance(logprobs, bool):
        invalid["/logprobs"] = "invalid_type"
    if top_error:
        invalid["/top_logprobs"] = top_error
    omit = "omit logprobs and top_logprobs" if has_top else "omit field"
    if "none" not in rule["efforts"]:
        if invalid:
            return [diagnostic(code, path, [omit], CHAT_CREATE) for path, code in invalid.items()]
        if has_top or logprobs is True:
            path = "/logprobs" if logprobs is True else "/top_logprobs"
            return [diagnostic("unsupported_parameter", path, [omit], rule["source"])]
        return []
    if invalid:
        use = "set logprobs=true and use an integer for top_logprobs" if has_top else "use a JSON boolean"
        if top_error == "out_of_range":
            use = "set logprobs=true and use a nonnegative integer such as 0 for top_logprobs"
        if requires_none:
            use += " with reasoning_effort=none"
        return [diagnostic(code, path, [omit, use], CHAT_CREATE) for path, code in invalid.items()]
    if requires_none and (has_top or logprobs is True):
        path = "/top_logprobs" if logprobs is None else "/logprobs"
        use = "reasoning_effort=none and logprobs=true" if has_top else "reasoning_effort=none"
        return [diagnostic("requires_none_effort", path, [omit, use], rule["source"])]
    if has_top and logprobs is not True:
        return [
            diagnostic(
                "requires_logprobs",
                "/top_logprobs",
                ["omit top_logprobs", "logprobs=true"],
                "https://developers.openai.com/api/docs/api-reference/chat/create#chat-create-logprobs",
            )
        ]
    return []


def _function_tool_paths(settings: dict[str, Any]) -> tuple[str | None, str | None]:
    """Find the first declared function and the first collection we can't safely inspect."""
    confirmed = unchecked = None
    for field in ("functions", "tools"):
        items = settings.get(field)
        # Only inspect plain lists and tuples. Other iterables may be single-use.
        if type(items) in (list, tuple):
            if not items or confirmed:
                continue
            if field == "functions" or any(
                isinstance(tool, dict) and isinstance(tool.get("type"), str) and tool["type"] == "function"
                for tool in items
            ):
                confirmed = "/" + field
        elif isinstance(items, Iterable) and not isinstance(items, (str, bytes, dict)):
            unchecked = unchecked or "/" + field
    return confirmed, unchecked


def check_settings(model: object, settings: object) -> list[dict[str, Any]]:
    rule = METADATA["settings"].get(model) if isinstance(model, str) else None
    chat_effort = settings.get("reasoning_effort") if isinstance(settings, dict) else None
    chat = chat_effort is not None or (isinstance(settings, dict) and settings.get("messages") is not None)
    if rule is None or (chat and not rule.get("chat_effort")):
        return [diagnostic("unknown_model_settings", "/model", [], "https://developers.openai.com/api/docs/models")]
    if not isinstance(settings, dict):
        return [diagnostic("invalid_settings_shape", "/settings", ["object"], rule["source"])]
    reasoning = settings.get("reasoning")
    responses = reasoning is not None or settings.get("input") is not None
    if chat_effort is not None and reasoning is not None:
        return [
            diagnostic(
                "ambiguous_reasoning",
                "/reasoning_effort",
                ["Chat Completions uses reasoning_effort", "Responses uses reasoning.effort"],
                rule["source"],
            )
        ]
    if chat and responses:
        return [diagnostic("ambiguous_endpoint", "/settings", ["use fields for one API"], rule["source"])]
    if not chat and not responses:
        return []
    if reasoning is not None and not isinstance(reasoning, dict):
        return [diagnostic("invalid_reasoning_shape", "/reasoning", ["object", "null"], rule["source"])]
    effort = chat_effort if reasoning is None else reasoning.get("effort")
    path = "/reasoning_effort" if chat else "/reasoning/effort"
    if effort is None:
        effort = rule.get("default_effort")
    unverified = rule.get("unverified_chat_efforts", []) if chat else []
    tool_path = unchecked_path = None
    if chat and rule.get("chat_function_tools_require_none"):
        tool_path, unchecked_path = _function_tool_paths(settings)
    allowed = [value for value in rule["efforts"] if value not in unverified]
    if tool_path or unchecked_path:
        allowed = ["none"] if "none" in allowed else []
    unsupported = effort is not None and effort not in rule["efforts"]
    result = []
    if unsupported or (tool_path and allowed and effort != "none"):
        result.append(diagnostic("unsupported_effort", path, allowed, rule["source"]))
    elif chat_effort in unverified:
        result.append(diagnostic("unverified_effort", path, allowed, rule["source"]))
    if tool_path and not allowed:
        result.append(diagnostic("unsupported_parameter", tool_path, [], rule["source"]))
    if unchecked_path:
        advice = "convert to a list once and use the same list for check_settings and the request"
        result.append(diagnostic("unverified_tools", unchecked_path, [advice], CHAT_CREATE))
    if unsupported:
        return result
    reasoning_enabled = effort is not None and effort != "none"
    restricted = rule.get("none_only", []) if reasoning_enabled else []
    source = CHAT_CREATE if chat else RESPONSES_CREATE
    correction = "reasoning_effort=none" if chat else "reasoning.effort=none"
    for field, maximum in (("temperature", 2), ("top_p", 1)):
        value = settings.get(field)
        if value is None:
            continue
        invalid_type = not _is_finite_number(value)
        # The API truncates to 16 decimal places. Responses replaces zero with the model default.
        zero_top_p = field == "top_p" and not invalid_type and abs(value) < 1e-16
        if not invalid_type and (value == 1 if chat or field == "temperature" else zero_top_p):
            continue
        chat_top_p = chat and field == "top_p"
        error = None
        if invalid_type:
            error = "invalid_type"
        elif value <= -1e-16 or value > maximum:
            error = "out_of_range"
        # A value inside the numeric range can still require an unavailable effort.
        if (chat_top_p or error) and "none" not in rule["efforts"]:
            result.append(diagnostic(error or "unsupported_parameter", "/" + field, ["omit field"], source))
        elif error or (zero_top_p and field not in restricted):
            use = "use a JSON number" if invalid_type else f"use a JSON number from 0 to {maximum}"
            if not invalid_type and chat_top_p:
                use = "use a positive JSON number up to 1, such as 0.5"
            if field in restricted:
                use += f" with {correction}"
            result.append(diagnostic(error or "out_of_range", "/" + field, ["omit field", use], source))
        elif field in restricted:
            # Some Chat models reject top_p truncated to zero even at effort none.
            change = f"set top_p=0.5 with {correction}" if zero_top_p else correction
            result.append(diagnostic("requires_none_effort", "/" + field, ["omit field", change], rule["source"]))
    penalty = settings.get("presence_penalty") if chat else None
    if _is_finite_number(penalty) and not -2 <= penalty <= 2:
        result.append(diagnostic("out_of_range", "/presence_penalty", ["omit field"], CHAT_CREATE))
    # Responses disallows log probabilities with reasoning even when sampling settings vary by model.
    requires_none = "logprobs" in restricted if chat else reasoning_enabled or "none" not in rule["efforts"]
    result.extend(_check_logprobs(settings, chat, requires_none, rule))
    # Null cannot identify an endpoint, but the API receives explicit nulls in a request body.
    fields = ("input", "reasoning", "reasoning_effort") if chat else ("messages", "reasoning_effort", "logprobs")
    for field in fields:
        if field in settings and settings[field] is None:
            result.append(
                diagnostic("omit_null_field", "/" + field, ["omit field"], CHAT_CREATE if chat else RESPONSES_CREATE)
            )
    return result


def _valid_image_data_url(value: str) -> bool:
    # Match one MIME subtype token. A raw # starts a URL fragment.
    match = re.fullmatch(r"data:image/[A-Za-z0-9!$%&'*+.^_`{|}~-]+;base64,([A-Za-z0-9+/]+)(={0,2})", value)
    if not match or (len(value) - match.start(1)) % 4:
        return False
    # Each padding character leaves two unused bits in the last Base64 symbol.
    padding = len(match[2])
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    return alphabet.index(value[-padding - 1]) % (4**padding) == 0


def _valid_image_host(parsed: SplitResult) -> bool:
    host = parsed.hostname
    if not host:
        return False
    if "[" in parsed.netloc:
        # urlsplit validates the address but also accepts IPv6 zone identifiers.
        return re.fullmatch(r"\[[0-9A-Fa-f:.]+\](?::[0-9]*)?", parsed.netloc) is not None
    host = unquote(host, errors="strict")
    forbidden = r"[\s\x00-\x1f\x7f#%/:<>?@\[\\\]^|]"
    if re.search(forbidden, host):
        return False
    if not host.isascii():
        # Check common Unicode mappings after percent decoding, without doing DNS lookups.
        host = re.sub(r"[\u00ad\u034f\u200b\u2060\ufe00-\ufe0f\ufeff]", "", host)
        host = normalize("NFKC", host).replace("\u3002", ".")
        if not host or re.search(forbidden, host):
            return False
        for i, char in enumerate(host):
            # Private use, surrogates, noncharacters and replacement markers (RFC 3454, C.3-C.6).
            if category(char) in ("Co", "Cs") or stringprep.in_table_c4(char) or stringprep.in_table_c6(char):
                return False
            # A nonzero combining class cannot start a domain label.
            if (i == 0 or host[i - 1] == ".") and combining(char):
                return False
            # Neither join control can start a label or follow ASCII (RFC 5892, Appendix A).
            if char in "\u200c\u200d" and (i == 0 or host[i - 1].isascii()):
                return False
    # URL hosts ending in a number must parse as IPv4. inet_aton performs no lookup.
    host = host.removesuffix(".")
    if re.fullmatch(r"[0-9]+|0[xX][0-9A-Fa-f]*", host.rpartition(".")[2]):
        # The URL standard treats a bare hexadecimal prefix as zero.
        inet_aton(re.sub(r"(^|\.)0[xX](?=\.|$)", r"\g<1>0", host))
    return True


def check_image_url(value: object) -> list[dict[str, Any]]:
    """Syntax only. No retrieval, decode, MIME sniffing, size, or reachability check."""
    valid = False
    if isinstance(value, str) and not re.search(r"[\s\x00-\x1f\x7f\\]", value):
        # The API checks literal prefixes. A valid URL scheme can still need different casing.
        if re.match(r"^(?:https?://|data:image/)", value, re.ASCII | re.IGNORECASE) and not value.startswith(
            ("http://", "https://", "data:image/")
        ):
            return [
                diagnostic(
                    "image_url_prefix", "/image_url", ["http://", "https://", "data:image/"], METADATA["image_source"]
                )
            ]
        if value.startswith("data:image/"):
            valid = _valid_image_data_url(value)
        elif match := re.match(r"^https?://[^/?#]+", value):
            # urlsplit caches its input. Keep credentials, paths, and queries out.
            # Strip empty user info as URL does in Node. Reject any credentials.
            authority = re.sub(r"^(https?://):?@", r"\1", match[0])
            if "@" not in authority:
                try:
                    parsed = urlsplit(authority)
                    valid = parsed.port != 0 and _valid_image_host(parsed)
                except (ValueError, OSError):
                    # Report malformed hosts and ports without echoing the URL.
                    valid = False
    return (
        []
        if valid
        else [
            diagnostic(
                "image_url_syntax",
                "/image_url",
                ["http:// or https:// without credentials", "data:image/...;base64, with standard Base64 padding"],
                METADATA["image_source"],
            )
        ]
    )


def check_image_content(content: object) -> list[dict[str, Any]]:
    """Check image sources in one message's content array without echoing the input."""
    result = []
    if not isinstance(content, list):
        return []
    # Allow one text part per image at the documented 1,500-image limit.
    count = min(len(content), 3000)
    for index in range(count):
        part = content[index]
        if not isinstance(part, dict):
            continue
        url = part.get("image_url")
        path = f"/content/{index}/image_url"
        if part.get("type") == "image_url":
            # Check a legacy Chat URL string at its original path.
            if not isinstance(url, str):
                url = url.get("url") if isinstance(url, dict) else None
                path += "/url"
        elif part.get("type") == "input_image":
            has_url = url is not None
            has_file = part.get("file_id") is not None
            if has_url == has_file:
                # Keep a specific URL problem and offer one complete correction per choice.
                if has_url and (warnings := check_image_url(url)):
                    result.append(
                        {
                            **warnings[0],
                            "path": path,
                            "allowed": [
                                "omit image_url and use a valid file_id",
                                "omit file_id and supply a valid image_url",
                            ],
                        }
                    )
                    continue
                result.append(
                    diagnostic(
                        "image_source_count",
                        f"/content/{index}",
                        ["provide exactly one non-null image_url or file_id"],
                        RESPONSES_CREATE,
                    )
                )
                continue
            if has_file:
                continue
        else:
            continue
        for warning in check_image_url(url):
            result.append({**warning, "path": path})
    if count < len(content):
        result.append(
            diagnostic(
                "image_content_budget", "/content", ["check remaining parts separately"], METADATA["image_source"]
            )
        )
    return result


_SCHEMA_FIELDS = {"properties", "required", "additionalProperties", "items", "prefixItems"}
_SCHEMA_ANNOTATIONS = {"title", "description", "default", "examples", "readOnly", "writeOnly", "deprecated", "$comment"}


def lint_schema(schema: object) -> list[dict[str, Any]]:
    """Bounded structural lint; ordinal paths never contain submitted key names."""
    result: list[dict[str, Any]] = []
    stack: list[tuple[Any, str | None, Any, bool, bool]] = [(schema, "/schema", None, False, False)]
    active: set[int] = set()
    definitions: dict[str, Any] | None = None
    scheduled = 1
    truncated = False
    while stack:
        node, path, parent_type, in_union, direct_branch = stack.pop()
        # Remove ancestors on exit so shared schemas can inherit different types.
        if path is None:
            active.remove(id(node))
            continue
        if not isinstance(node, dict) or id(node) in active:
            continue
        active.add(id(node))
        stack.append((node, None, None, False, False))

        def issue(code: str, field: str, allowed: list[Any], path: str = path) -> None:
            result.append(diagnostic(code, path + "/" + field, allowed, METADATA["schema_source"]))

        # An anyOf branch can be ignored when another branch satisfies a literal.
        in_any_of = "/anyOf/" in path
        if (not in_any_of or direct_branch) and "allOf" in node:
            issue("schema_all_of", "allOf", ["express the same constraints without allOf"])
        root = path == "/schema"
        kind = node.get("type", parent_type)
        types = kind if isinstance(kind, list) else [kind]
        if root and "$ref" not in node and types != ["object"]:
            issue("schema_root_type", "type", ["object"])
        if root and "anyOf" in node:
            issue("schema_root_union", "anyOf", ["omit anyOf at root"])
        if len(types) > 1000:
            truncated = True
            types = []

        # anyOf branches inherit the wrapper type. Array items stay in the branch.
        # Named properties start a separate schema.
        plain = not any(key in node for key in ("anyOf", "$ref", "const", "enum", "oneOf", "allOf", "not"))
        is_object = plain and "object" in types
        is_array = plain and not root and "array" in types
        in_union = in_union or len(types) > 1
        if is_object:
            if node.get("additionalProperties") is not False:
                issue("schema_additional_properties", "additionalProperties", [False])
            props, required = node.get("properties"), node.get("required", [])
            if not isinstance(required, list):
                issue("schema_required", "required", ["all property names"])
            elif len(required) > 1000:
                truncated = True
            elif any(not isinstance(x, str) for x in required) or len(set(required)) != len(required):
                issue("schema_required", "required", ["all property names"])
            elif not isinstance(props, dict):
                if "properties" in node or not in_union:
                    issue("schema_properties", "properties", ["object"])
            elif len(props) > 1000 - scheduled:
                truncated = True
            elif set(props) != set(required):
                issue("schema_required", "required", ["all property names"])
        maps = ["properties"] if is_object else []
        if root:
            # Both reference spellings use $defs when the root provides it.
            keyword = "$defs" if "$defs" in node else "definitions"
            if keyword in node:
                maps.append(keyword)
            else:
                definitions = {}
        for keyword in maps:
            values = node.get(keyword)
            if isinstance(values, dict):
                if keyword != "properties" and len(values) <= 1000 - scheduled:
                    definitions = values
                for index, key in enumerate(values):
                    if scheduled >= 1000:
                        truncated = True
                        break
                    stack.append((values[key], path + "/" + keyword + "/@" + str(index), None, False, False))
                    scheduled += 1
        # Parsers disagree on reference siblings inside typed anyOf branches.
        if "$ref" in node:
            ref = node["$ref"]
            if (
                isinstance(ref, str)
                and ref.startswith("#")
                and not in_any_of
                and any(key in node for key in _SCHEMA_FIELDS | {"type", "anyOf", "oneOf", "allOf"})
            ):
                issue("schema_ref_siblings", "$ref", ["use a standalone $ref or inline the schema"])
            elif (
                definitions is not None
                and isinstance(ref, str)
                and (not in_any_of or (direct_branch and len(node) == 1))
            ):
                target = re.fullmatch(r"#/(?:\$defs|definitions)/([A-Za-z0-9_.-]{1,256})", ref)
                if target and target[1] not in definitions:
                    issue("schema_missing_definition", "$ref", ["define the target in the active root map"])
                elif target and root and "$defs" in node and "definitions" in node:
                    issue("schema_ref_siblings", "$ref", ["keep only the active root definition map"])
            continue
        # Do not infer which branch matches an enum or constant. Check only
        # unambiguous shapes without scanning literal values.
        if not in_any_of and "anyOf" not in node:
            choices = node.get("enum")
            if "enum" in node:
                if isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], (dict, list)):
                    issue("schema_literal", "enum", ["use a scalar or describe the structure explicitly"])
            elif "const" in node:
                if isinstance(node["const"], (dict, list)):
                    issue("schema_literal", "const", ["use a scalar or describe the structure explicitly"])
                elif not root and kind is None and node.keys() <= _SCHEMA_FIELDS | _SCHEMA_ANNOTATIONS | {"const"}:
                    issue("schema_missing_type", "type", ["set the intended schema type"])
            else:
                for field in ("oneOf", "not"):
                    if field in node:
                        issue("schema_composition", field, [f"express the same constraints without {field}"])

        # Enums and typed constants can satisfy a composition through a single branch.
        if "enum" in node or (kind is not None and "const" in node):
            continue
        if not root and kind is None and node.keys() <= _SCHEMA_FIELDS | _SCHEMA_ANNOTATIONS:
            issue("schema_missing_type", "type", ["set the intended schema type"])
        if plain and not root and (not in_any_of or direct_branch):
            if "string" in types and node.get("format") == "uri":
                issue(
                    "schema_uri_format",
                    "format",
                    ["omit format and check the returned string against your URI rules before use"],
                )
            if is_array and node.get("uniqueItems") is True:
                issue(
                    "schema_unique_items",
                    "uniqueItems",
                    ["omit uniqueItems and check for duplicates before using the array or converting it to a set"],
                )
        if is_array and not isinstance(node.get("items"), dict):
            issue("schema_items", "items", ["object schema"])
        for keyword, enabled in (("items", is_array), ("additionalProperties", is_object)):
            if enabled and isinstance(node.get(keyword), dict):
                if scheduled >= 1000:
                    truncated = True
                    break
                stack.append(
                    (node[keyword], f"{path}/{keyword}", None, in_union or keyword == "additionalProperties", False)
                )
                scheduled += 1
        for keyword in ("anyOf", "allOf", "oneOf", "prefixItems"):
            if keyword == "prefixItems" and not is_array:
                continue
            values = node.get(keyword)
            if isinstance(values, list):
                count = min(len(values), 1000 - scheduled)
                truncated |= count < len(values)
                inherited = kind if keyword == "anyOf" else None
                branch = keyword == "anyOf" or (keyword == "prefixItems" and in_union)
                # A typed or literal wrapper can skip a branch. Preserve
                # the direct allOf check for a plain, untyped anyOf.
                direct = keyword == "anyOf" and not in_any_of and not in_union and kind is None and "const" not in node
                for index in range(count):
                    stack.append((values[index], f"{path}/{keyword}/{index}", inherited, branch, direct))
                scheduled += count
    if truncated:
        result.append(
            diagnostic(
                "schema_lint_budget", "/schema", ["review remaining schema privately"], METADATA["schema_source"]
            )
        )
    if not isinstance(schema, dict):
        result.append(diagnostic("schema_object", "/schema", ["object schema"], METADATA["schema_source"]))
    return result


if __name__ == "__main__":
    # Synthetic inputs only; no client, credentials, or network requests.
    model = next(
        name
        for name, rule in METADATA["settings"].items()
        if rule.get("chat_effort") and "temperature" in rule.get("none_only", [])
    )
    results = check_settings(model, {"reasoning_effort": "high", "temperature": 0.3})
    results += check_image_content(
        [
            {"type": "image_url", "image_url": {"url": "https://example.test/image.png"}},
            {"type": "image_url", "image_url": {"url": "file:///synthetic.png"}},
        ]
    )
    results += lint_schema({"type": "object", "properties": {"example": {"type": "string"}}})
    for item in results:
        print(json.dumps(item, sort_keys=True))
