"""Offline behavior and diagnostic privacy for the opt-in example."""

import gc
import copy
import json
import weakref
import unittest
from pathlib import Path

from examples import check_job_inputs as checks


def load_fixtures():
    return json.loads((Path(__file__).parent / "fixtures/job-inputs.json").read_text(encoding="utf-8"))


class InputChecksTests(unittest.TestCase):
    def test_fixtures(self):
        fixtures = load_fixtures()
        model = fixtures["settings"][0]["model"]
        fixtures["settings"].extend({"model": model, **case} for case in fixtures["sampling"])
        for group in ("settings", "images", "content", "schemas"):
            for case in fixtures[group]:
                if group == "settings":
                    result = checks.check_settings(case["model"], case["settings"])
                elif group == "images":
                    result = checks.check_image_url(case["value"])
                elif group == "content":
                    result = checks.check_image_content(case["value"])
                else:
                    result = checks.lint_schema(case["value"])
                self.assertEqual([d["code"] for d in result], case["codes"])
                for field in ("path", "allowed"):
                    expected = case.get("paths" if field == "path" else field)
                    if expected is not None:
                        self.assertEqual([d[field] for d in result], expected)
                self.assertNotIn("secret", json.dumps(result))

    def test_sampling_types_match_python_json_encoding(self):
        model = load_fixtures()["settings"][0]["model"]
        for endpoint in [{"messages": [], "logprobs": True}, {"input": "secret"}]:
            # Python encodes 1.0 with a decimal point. The API expects an integer token.
            body = {**endpoint, "top_logprobs": 1.0}
            self.assertEqual([d["path"] for d in checks.check_settings(model, body)], ["/top_logprobs"])
            self.assertEqual(checks.check_settings(model, {**body, "top_logprobs": 1}), [])
            for value in [float("inf"), float("nan")]:
                result = checks.check_settings(model, {**endpoint, "temperature": value})
                self.assertEqual([d["code"] for d in result], ["invalid_type"])

    def test_logprob_counts_follow_json_integer_bounds(self):
        model = load_fixtures()["settings"][0]["model"]
        chat = {"messages": [], "logprobs": True}
        self.assertEqual(checks.check_settings(model, {**chat, "top_logprobs": 2**63 - 1}), [])
        self.assertEqual(checks.check_settings(model, {**chat, "top_logprobs": 2**63})[0]["code"], "out_of_range")
        self.assertEqual(
            checks.check_settings(model, {"input": "secret", "top_logprobs": 21.0})[0]["code"], "invalid_type"
        )

    def test_responses_logprob_corrections_preserve_other_include_items(self):
        model = load_fixtures()["settings"][0]["model"]
        item = "message.output_text.logprobs"
        other = "file_search_call.results"
        body = {"reasoning": {"effort": "high"}, "include": [item, other, item], "top_logprobs": "2"}
        original = copy.deepcopy(body)
        self.assertEqual([d["code"] for d in checks.check_settings(model, body)], ["invalid_type"])
        self.assertEqual(body, original)
        typed = {**body, "top_logprobs": 2}
        self.assertEqual([d["code"] for d in checks.check_settings(model, typed)], ["requires_none_effort"])
        self.assertEqual(checks.check_settings(model, {**typed, "reasoning": {"effort": "none"}}), [])
        self.assertEqual(checks.check_settings(model, {**body, "include": [other], "top_logprobs": 0}), [])

    def test_responses_include_scan_is_bounded(self):
        model = load_fixtures()["settings"][0]["model"]
        body = {"reasoning": {"effort": "high"}, "include": ["secret"] * 16_385}
        result = checks.check_settings(model, body)
        self.assertEqual([d["code"] for d in result], ["include_budget"])
        result = checks.check_settings(model, {**body, "top_logprobs": 21})
        self.assertEqual([d["code"] for d in result], ["include_budget", "out_of_range"])
        self.assertIn("remove every message.output_text.logprobs entry", result[1]["allowed"][0])
        self.assertNotIn("secret", json.dumps(result))

    def test_image_data_url_requires_one_subtype_token(self):
        for subtype in ("png/extra", "png?query", "png#fragment", "png@host"):
            warnings = checks.check_image_url(f"data:image/{subtype};base64,YQ==")
            self.assertEqual([w["code"] for w in warnings], ["image_url_syntax"])
        self.assertEqual(checks.check_image_url("data:image/x-example+png;base64,YQ=="), [])

    def test_image_url_hosts_and_prefixes(self):
        for value in (
            "https://1.2.3.4.5/image.png",
            "https://0x100000000/image.png",
            "https://example.09/image.png",
            "https://example%EF%BC%8F.test/image.png",
            "https://%C2%AD/image.png",
            "https://%EF%BF%BD/image.png",
            "https://\ue000.test/image.png",
            "https://a.\u0301test/image.png",
            "https://a\u200cb.test/image.png",
            "https://a\u200db.test/image.png",
            "data:\u0130mage/png;base64,YQ==",
            "http\u017f://example.test/image.png",
        ):
            self.assertEqual([w["code"] for w in checks.check_image_url(value)], ["image_url_syntax"])
        for value in (
            "http://127.1/image.png",
            "http://0x/image.png",
            "https://e\u0301.test/image.png",
            "https://क्\ufe0f\u200dष.test/image.png",
            "https://ب\u200cت.test/image.png",
        ):
            self.assertEqual(checks.check_image_url(value), [])

    def test_image_check_releases_full_url(self):
        class ImageURL(str):
            pass

        url = ImageURL("https://example.test/private/path?token=synthetic")
        reference = weakref.ref(url)
        self.assertEqual(checks.check_image_url(url), [])
        del url
        gc.collect()
        self.assertIsNone(reference())

    def test_image_content_budget_counts_parts_and_limits_warnings(self):
        class TrackedList(list):
            highest_index = -1

            def __getitem__(self, index):
                self.highest_index = max(self.highest_index, index)
                return super().__getitem__(index)

        bad = {"type": "input_image", "image_url": "file:///private"}
        good = {"type": "input_image", "image_url": "https://example.test/private"}
        content = [{"type": "input_text", "text": "private"}, good] * 1500
        content[-1] = bad
        result = checks.check_image_content(content)
        self.assertEqual([r["path"] for r in result], ["/content/2999/image_url"])
        parts = TrackedList([bad] * 20000)
        result = checks.check_image_content(parts)
        self.assertEqual(parts.highest_index, 2999)
        self.assertEqual(len(result), 3001)
        self.assertEqual(result[-1]["code"], "image_content_budget")
        self.assertEqual(result[-1]["path"], "/content")
        self.assertNotIn("private", json.dumps(result))

    def test_responses_prompt_advisory_is_independent_private_and_nonmutating(self):
        for prompt in [{}, "", False, 0, {"id": "synthetic-private", "variables": {"private": "value"}}]:
            body = {"model": "future-private-model", "prompt": prompt, "temperature": 0, "input": "private-input"}
            before = copy.deepcopy(body)
            result = checks.check_responses_request(body)
            self.assertEqual(
                result,
                [
                    checks.diagnostic(
                        "saved_prompts_deprecated",
                        "/prompt",
                        ["inline model, instructions, and input"],
                        "https://developers.openai.com/api/docs/guides/prompting/migrate-from-prompt-object",
                    )
                ],
            )
            self.assertEqual(body, before)
            self.assertNotIn("private", json.dumps(result))
            self.assertEqual(checks.check_settings(body["model"], body)[0]["code"], "unknown_model_settings")

    def test_responses_prompt_only_checks_top_level_dictionary_entries(self):
        class WithPromptAttribute(dict):
            prompt = "synthetic-private"

        for body in [
            None,
            [],
            "private",
            0,
            {},
            {"prompt": None},
            {"input": {"prompt": "private"}},
            WithPromptAttribute(),
        ]:
            self.assertEqual(checks.check_responses_request(body), [])
        corrected = {
            "model": "future-private-model",
            "instructions": "Private instructions",
            "input": "Private input",
            "temperature": 0,
        }
        before = copy.deepcopy(corrected)
        self.assertEqual(checks.check_responses_request(corrected), [])
        self.assertEqual(corrected, before)

    def test_shapes_null_and_unknown_settings(self):
        for value in [None, [], "synthetic", 12]:
            self.assertEqual(checks.check_settings("gpt-5.4", value)[0]["code"], "invalid_settings_shape")
            self.assertEqual(checks.check_settings(value, {})[0]["code"], "unknown_model_settings")
            warning = checks.lint_schema(value)[0]
            self.assertEqual((warning["code"], warning["path"]), ("schema_object", "/schema"))
        settings = {
            "reasoning": {"effort": "high"},
            "temperature": None,
            "top_p": None,
            "future": True,
        }
        self.assertEqual(checks.check_settings("gpt-5.4", settings), [])
        self.assertEqual(settings["reasoning"], {"effort": "high"})
        self.assertEqual(checks.check_settings("gpt-5.4", {"reasoning": []})[0]["code"], "invalid_reasoning_shape")

    def test_chat_settings_without_none_effort(self):
        model = next(
            name
            for name, rule in checks.METADATA["settings"].items()
            if rule.get("chat_effort") and "none" not in rule["efforts"]
        )
        for value, code in ((0, "unsupported_parameter"), (0.5, "unsupported_parameter"), (2, "out_of_range")):
            result = checks.check_settings(model, {"messages": [], "top_p": value})
            self.assertEqual([(d["code"], d["path"], d["allowed"]) for d in result], [(code, "/top_p", ["omit field"])])
        for settings, code, path in (
            ({"logprobs": True}, "unsupported_parameter", "/logprobs"),
            ({"top_logprobs": 0}, "unsupported_parameter", "/top_logprobs"),
            ({"top_logprobs": 2, "logprobs": False}, "unsupported_parameter", "/top_logprobs"),
            ({"top_logprobs": -1}, "out_of_range", "/top_logprobs"),
            ({"logprobs": "true"}, "invalid_type", "/logprobs"),
        ):
            result = checks.check_settings(model, {"messages": [], **settings})
            omit = "omit logprobs and top_logprobs" if "top_logprobs" in settings else "omit field"
            self.assertEqual([(d["code"], d["path"], d["allowed"]) for d in result], [(code, path, [omit])])
        self.assertEqual(checks.check_settings(model, {"messages": [], "logprobs": False}), [])
        self.assertEqual(checks.check_settings(model, {"messages": [], "top_p": 1}), [])
        self.assertEqual(checks.check_settings(model, {"messages": []}), [])

    def test_non_string_tool_type(self):
        class NumericType(int):
            def __eq__(self, other: object) -> bool:
                raise AssertionError("Tool type compared to a non-string")

        model = next(
            name for name, rule in checks.METADATA["settings"].items() if rule.get("chat_function_tools_require_none")
        )
        settings = {"tools": [{"type": NumericType(1)}], "reasoning_effort": "medium"}
        self.assertEqual(checks.check_settings(model, settings), [])

    def test_chat_tool_iterators(self):
        function = {"name": "example"}
        tool = {"type": "function", "function": function}
        for model, rule in checks.METADATA["settings"].items():
            if not rule.get("chat_function_tools_require_none"):
                continue
            allowed = ["none"] if "none" in rule["efforts"] else []
            for field, declaration in (("tools", tool), ("functions", function)):
                with self.subTest(model=model, field=field):
                    items = iter([declaration])
                    settings = {"messages": [{"role": "user", "content": "Hello"}], field: items}
                    warnings = checks.check_settings(model, {**settings, "reasoning_effort": "medium"})
                    self.assertEqual([(w["code"], w["path"]) for w in warnings], [("unverified_tools", "/" + field)])
                    self.assertIn("same list", warnings[0]["allowed"][0])

                    warnings = checks.check_settings(model, {**settings, "reasoning_effort": "typo"})
                    self.assertEqual([w["code"] for w in warnings], ["unsupported_effort", "unverified_tools"])
                    self.assertEqual(warnings[0]["allowed"], allowed)
                    self.assertEqual(list(items), [declaration])

    def test_unchecked_tools_preserve_other_diagnostics(self):
        model = next(
            name
            for name, rule in checks.METADATA["settings"].items()
            if rule.get("chat_function_tools_require_none") and "none" not in rule["efforts"]
        )
        function = {"name": "example"}
        tool = {"type": "function", "function": function}
        tools = iter([tool])
        functions = iter([function])
        messages = [{"role": "user", "content": "Hello"}]
        settings = {"messages": messages, "reasoning_effort": None, "tools": tools, "functions": functions}
        warnings = checks.check_settings(model, settings)
        self.assertEqual([w["code"] for w in warnings], ["unverified_tools", "omit_null_field"])
        for field, declarations in (("tools", [tool]), ("functions", (function,))):
            warnings = checks.check_settings(model, {**settings, field: declarations})
            self.assertEqual((warnings[0]["code"], warnings[0]["path"]), ("unsupported_parameter", "/" + field))
            self.assertEqual([w["code"] for w in warnings[1:]], ["unverified_tools", "omit_null_field"])
        self.assertEqual(list(tools), [tool])
        self.assertEqual(list(functions), [function])

        response_tool = {"type": "function", "name": "example"}
        items = iter([response_tool])
        self.assertEqual(checks.check_settings(model, {"input": "Hello", "tools": items}), [])
        self.assertEqual(list(items), [response_tool])

    def test_root_composition_warning_order(self):
        warnings = checks.lint_schema({"allOf": [], "anyOf": []})
        self.assertEqual([w["code"] for w in warnings], ["schema_all_of", "schema_root_type", "schema_root_union"])

    def test_missing_definition_requires_a_complete_scan(self):
        definitions = {str(i): {"type": "string"} for i in range(998)}
        schema = {
            "type": "object",
            "properties": {"item": {"$ref": "#/$defs/secret"}},
            "required": ["item"],
            "additionalProperties": False,
            "$defs": definitions,
        }
        self.assertEqual([d["code"] for d in checks.lint_schema(schema)], ["schema_missing_definition"])
        definitions["secret"] = {"type": "string"}
        self.assertEqual([d["code"] for d in checks.lint_schema(schema)], ["schema_lint_budget"])

    def test_nullable_definitions_and_private_paths(self):
        schema = {
            "type": "object",
            "additionalProperties": False,
            "properties": {},
            "$defs": {
                "synthetic-private": {
                    "type": ["object", "null"],
                    "properties": {"synthetic-name": {"type": "string"}},
                    "required": [],
                }
            },
        }
        result = checks.lint_schema(schema)
        self.assertEqual([d["code"] for d in result], ["schema_additional_properties", "schema_required"])
        self.assertEqual(result[0]["path"], "/schema/$defs/@0/additionalProperties")
        output = json.dumps(result)
        self.assertNotIn("synthetic-private", output)
        self.assertNotIn("synthetic-name", output)
        self.assertEqual(set(result[0]), {"code", "path", "allowed", "source", "metadata_version"})
        self.assertEqual(result[0]["metadata_version"], checks.METADATA["version"])

    def test_required_and_extra_properties(self):
        for required in [["extra"], [1], None]:
            schema = {"type": "object", "properties": {}, "required": required, "additionalProperties": False}
            self.assertEqual([d["code"] for d in checks.lint_schema(schema)], ["schema_required"])

    def test_schema_compositions_skip_unknown_keywords_and_preserve_ordinal_paths(self):
        cases = {
            "secret": {"const": "value", "future": True},
            "oneOf": {"type": "string"},
            "not": {"type": "null"},
            "value": {"type": "object", "enum": [{}]},
        }
        schema = {"type": "object", "properties": cases, "required": list(cases), "additionalProperties": False}
        result = checks.lint_schema(schema)
        self.assertEqual([(d["code"], d["path"]) for d in result], [("schema_literal", "/schema/properties/@3/enum")])
        self.assertNotIn("secret", json.dumps(result))

    def test_shared_schema_inherits_each_parent(self):
        shared = {"type": "object", "additionalProperties": False}
        inherited = {}
        props = {
            "direct": shared,
            "choice": {"anyOf": [shared]},
            "list": {"type": "array", "anyOf": [inherited]},
            "text": {"type": "string", "anyOf": [inherited]},
        }
        schema = {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
        result = checks.lint_schema(schema)
        self.assertEqual(result, checks.lint_schema(json.loads(json.dumps(schema))))
        self.assertEqual(
            [d["path"] for d in result], ["/schema/properties/@2/anyOf/0/items", "/schema/properties/@0/properties"]
        )

    def test_cycle_is_bounded(self):
        schema = {"type": "object", "properties": {}, "additionalProperties": False}
        schema["properties"]["synthetic"] = schema
        schema["required"] = ["synthetic"]
        self.assertEqual(checks.lint_schema(schema), [])


class SchemaBudgetTests(unittest.TestCase):
    def test_wide_primitive_array_reads_at_most_remaining_slots(self):
        class TrackedList(list):
            reads = 0

            def __getitem__(self, key):
                self.reads += 1
                return super().__getitem__(key)

        values = TrackedList([False] * 20000)
        result = checks.lint_schema(
            {"type": "object", "properties": {}, "required": [], "additionalProperties": False, "allOf": values}
        )
        self.assertEqual([d["code"] for d in result], ["schema_all_of", "schema_lint_budget"])
        self.assertLessEqual(values.reads, 999)

    def test_wide_properties_do_not_read_or_copy_all_values(self):
        class TrackedDict(dict):
            reads = 0

            def __getitem__(self, key):
                self.reads += 1
                return super().__getitem__(key)

            def values(self):
                raise AssertionError("must not materialize property values")

        props = TrackedDict((str(i), False) for i in range(20000))
        result = checks.lint_schema(
            {"type": "object", "properties": props, "required": [], "additionalProperties": False}
        )
        self.assertEqual([d["code"] for d in result], ["schema_lint_budget"])
        self.assertLessEqual(props.reads, 999)
