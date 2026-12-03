from types import SimpleNamespace

from application.providers.gemini.gemini_mapping import (
    GENERATED_CALL_ID_PREFIX,
    SKIP_SIGNATURE,
    PartAccumulator,
    from_gemini_parts,
    normalize_finish_reason,
    to_gemini_contents,
    to_gemini_function,
    to_usage,
)
from core.adapters.ai_types import (
    AIContextBlock,
    AIMessage,
    AITextBlock,
    AIThinkingBlock,
    AIToolCallBlock,
    AIToolResultBlock,
    AIToolSpec,
)


def test_own_model_turn_is_replayed_exactly():
    stored = [
        {"text": "plan", "thought": True, "thought_signature": "c2ln"},
        {"function_call": {"name": "graphql_query", "args": {"query": "{ a }"}}, "thought_signature": "c2lnMg=="},
    ]
    message = AIMessage(role="assistant", content=[], provider="gemini", provider_content=stored)
    contents = to_gemini_contents([message])
    assert contents == [{"role": "model", "parts": stored}]
    # a copy, so the request never changes the stored history
    assert contents[0]["parts"][0] is not stored[0]


def test_foreign_model_turn_is_rebuilt_without_reasoning():
    message = AIMessage(
        role="assistant",
        provider="anthropic",
        provider_content=[{"type": "thinking", "thinking": "x", "signature": "s"}],
        content=[
            AIThinkingBlock(text="hidden"),
            AITextBlock(text="Looking"),
            AIToolCallBlock(id="toolu_1", name="resource_tree", input={"id": "r1"}),
            AIToolCallBlock(id=f"{GENERATED_CALL_ID_PREFIX}abc", name="list_docs", input={}),
        ],
    )
    [content] = to_gemini_contents([message])
    assert content["role"] == "model"
    assert content["parts"] == [
        {"text": "Looking"},
        {
            "function_call": {"name": "resource_tree", "args": {"id": "r1"}, "id": "toolu_1"},
            "thought_signature": SKIP_SIGNATURE,
        },
        {"function_call": {"name": "list_docs", "args": {}}, "thought_signature": SKIP_SIGNATURE},
    ]


def test_tool_results_and_user_text_merge_into_one_user_turn():
    tool = AIMessage(
        role="tool",
        content=[
            AIToolResultBlock(tool_call_id="call-1", tool_name="graphql_query", content='{"data": 1}'),
            AIToolResultBlock(
                tool_call_id=f"{GENERATED_CALL_ID_PREFIX}x", tool_name="list_docs", content="boom", is_error=True
            ),
        ],
    )
    user = AIMessage(role="user", content=[AIContextBlock(text="date"), AITextBlock(text="thanks")])
    assert to_gemini_contents([tool, user]) == [
        {
            "role": "user",
            "parts": [
                {"function_response": {"name": "graphql_query", "response": {"result": '{"data": 1}'}, "id": "call-1"}},
                {"function_response": {"name": "list_docs", "response": {"error": "boom"}}},
                {"text": "date"},
                {"text": "thanks"},
            ],
        }
    ]


def test_tool_spec_uses_raw_json_schema():
    schema = {"type": "object", "properties": {"q": {"type": "string"}}, "$defs": {}}
    assert to_gemini_function(AIToolSpec(name="t", description="d", input_schema=schema)) == {
        "name": "t",
        "description": "d",
        "parameters_json_schema": schema,
    }


def test_accumulator_joins_text_until_a_signature_closes_the_run():
    acc = PartAccumulator()
    assert acc.add({"text": "Th", "thought": True}) == ("thinking", 0, "Th")
    assert acc.add({"text": "ink", "thought": True}) == ("thinking", 0, "ink")
    # a part of another kind starts a new part
    assert acc.add({"text": "Hel"}) == ("text", 1, "Hel")
    assert acc.add({"text": "lo", "thought_signature": "c2ln"}) == ("text", 1, "lo")
    # after a signature the next text is a new part
    assert acc.add({"text": "!"}) == ("text", 2, "!")
    assert acc.parts == [
        {"text": "Think", "thought": True},
        {"text": "Hello", "thought_signature": "c2ln"},
        {"text": "!"},
    ]


def test_accumulator_attaches_a_lone_signature_to_the_previous_part():
    acc = PartAccumulator()
    acc.add({"function_call": {"name": "a", "args": {}}})
    assert acc.add({"text": "", "thought_signature": "c2ln"}) is None
    assert acc.parts == [{"function_call": {"name": "a", "args": {}}, "thought_signature": "c2ln"}]


def test_accumulator_gives_function_calls_ids():
    acc = PartAccumulator()
    kind, index, text = acc.add({"function_call": {"name": "a", "args": {"x": 1}, "id": "given"}}) or ("", 0, "")
    assert (kind, index, text) == ("tool_call", 0, '{"x": 1}')
    acc.add({"function_call": {"name": "b"}})
    assert acc.call_ids[0] == "given"
    assert acc.call_ids[1].startswith(GENERATED_CALL_ID_PREFIX)
    # the made-up id is not stored with the part
    assert "id" not in acc.parts[1]["function_call"]

    content = from_gemini_parts(acc.parts, acc.call_ids)
    assert [(b.id, b.name, b.input) for b in content if isinstance(b, AIToolCallBlock)] == [
        ("given", "a", {"x": 1}),
        (acc.call_ids[1], "b", {}),
    ]


def test_from_parts_maps_text_and_thoughts():
    content = from_gemini_parts([{"text": "why", "thought": True}, {"text": ""}, {"text": "answer"}], [])
    assert content == [AIThinkingBlock(text="why"), AITextBlock(text="answer")]


def test_finish_reasons():
    assert normalize_finish_reason("STOP", False) == "end_turn"
    assert normalize_finish_reason("STOP", True) == "tool_use"
    assert normalize_finish_reason(None, False) == "end_turn"
    assert normalize_finish_reason("MAX_TOKENS", True) == "max_tokens"
    assert normalize_finish_reason("SAFETY", False) == "refusal"
    assert normalize_finish_reason("PROHIBITED_CONTENT", False) == "refusal"
    assert normalize_finish_reason("OTHER", False) == "other"


def test_usage_separates_cached_tokens():
    usage = SimpleNamespace(
        prompt_token_count=100,
        tool_use_prompt_token_count=0,
        cached_content_token_count=60,
        candidates_token_count=10,
        thoughts_token_count=5,
    )
    result = to_usage(usage)
    assert (result.input_tokens, result.cache_read_input_tokens, result.output_tokens) == (40, 60, 15)
    assert to_usage(None).input_tokens == 0
