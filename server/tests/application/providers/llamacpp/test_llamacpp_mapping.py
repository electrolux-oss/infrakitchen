import json

from application.providers.llamacpp.llamacpp_mapping import (
    DeltaAccumulator,
    normalize_finish_reason,
    to_chat_messages,
    to_chat_tool,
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


def test_history_to_chat_messages():
    stored = {
        "role": "assistant",
        "content": "",
        "reasoning_content": "think",
        "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "q", "arguments": '{"a": 1}'}}],
    }
    messages = [
        AIMessage(role="user", content=[AIContextBlock(text="date"), AITextBlock(text="hi")]),
        AIMessage(role="assistant", provider="llamacpp", provider_content=[stored], content=[]),
        AIMessage(
            role="tool",
            content=[
                AIToolResultBlock(tool_call_id="c1", tool_name="q", content="ok"),
                AIToolResultBlock(tool_call_id="c2", tool_name="q", content="boom", is_error=True),
            ],
        ),
        AIMessage(role="user", content=[AITextBlock(text="next")]),
        AIMessage(role="user", content=[AITextBlock(text="and more")]),
    ]
    result = to_chat_messages("system prompt", messages)
    assert result == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "date\n\nhi"},
        stored,
        {"role": "tool", "tool_call_id": "c1", "content": "ok"},
        {"role": "tool", "tool_call_id": "c2", "content": "Error: boom"},
        {"role": "user", "content": "next\n\nand more"},
    ]
    # a copy, so the request never changes the stored history
    assert result[2] is not stored


def test_foreign_assistant_turn_is_rebuilt_without_reasoning():
    message = AIMessage(
        role="assistant",
        provider="anthropic",
        provider_content=[{"type": "thinking", "thinking": "x", "signature": "s"}],
        content=[
            AIThinkingBlock(text="hidden"),
            AITextBlock(text="Looking"),
            AIToolCallBlock(id="toolu_1", name="resource_tree", input={"id": "r1"}),
        ],
    )
    assert to_chat_messages("", [message]) == [
        {
            "role": "assistant",
            "content": "Looking",
            "tool_calls": [
                {
                    "id": "toolu_1",
                    "type": "function",
                    "function": {"name": "resource_tree", "arguments": '{"id": "r1"}'},
                }
            ],
        }
    ]


def test_tool_spec():
    schema = {"type": "object", "properties": {"q": {"type": "string"}}}
    assert to_chat_tool(AIToolSpec(name="t", description="d", input_schema=schema)) == {
        "type": "function",
        "function": {"name": "t", "description": "d", "parameters": schema},
    }


def test_accumulator_orders_blocks_and_streams_tool_arguments():
    acc = DeltaAccumulator()
    shown = []
    for delta in [
        {"role": "assistant", "content": None},
        {"reasoning_content": "Let me"},
        {"reasoning_content": " look"},
        {"content": "Checking"},
        {"tool_calls": [{"index": 0, "id": "call_a", "type": "function", "function": {"name": "q", "arguments": ""}}]},
        {"tool_calls": [{"index": 0, "function": {"arguments": '{"a":'}}]},
        {"tool_calls": [{"index": 0, "function": {"arguments": " 1}"}}]},
        {"tool_calls": [{"index": 1, "function": {"name": "r", "arguments": "{}"}}]},
    ]:
        shown.extend(acc.add(delta))

    assert [(event, index, text) for event, index, text, _ in shown] == [
        ("start_thinking", 0, ""),
        ("thinking", 0, "Let me"),
        ("thinking", 0, " look"),
        ("start_text", 1, ""),
        ("text", 1, "Checking"),
        ("start_tool_call", 2, ""),
        ("tool_input", 2, '{"a":'),
        ("tool_input", 2, " 1}"),
        ("start_tool_call", 3, ""),
        ("tool_input", 3, "{}"),
    ]
    assert acc.invalid_call() is None
    message = acc.message()
    assert message["reasoning_content"] == "Let me look"
    assert message["content"] == "Checking"
    assert [call["id"] for call in message["tool_calls"]][0] == "call_a"
    # a call the server sent without an id gets one
    assert message["tool_calls"][1]["id"].startswith("call_")
    assert acc.content() == [
        AIThinkingBlock(text="Let me look"),
        AITextBlock(text="Checking"),
        AIToolCallBlock(id="call_a", name="q", input={"a": 1}),
        AIToolCallBlock(id=message["tool_calls"][1]["id"], name="r", input={}),
    ]
    # stable: the stored message and the blocks agree on ids
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"a": 1}


def test_accumulator_reports_invalid_arguments():
    acc = DeltaAccumulator()
    acc.add({"tool_calls": [{"index": 0, "id": "x", "function": {"name": "q", "arguments": '{"a": '}}]})
    assert acc.invalid_call() == "q"


def test_finish_reasons():
    assert normalize_finish_reason("stop", False) == "end_turn"
    assert normalize_finish_reason("stop", True) == "tool_use"
    assert normalize_finish_reason("tool_calls", True) == "tool_use"
    assert normalize_finish_reason("length", True) == "max_tokens"
    assert normalize_finish_reason(None, False) == "end_turn"
    assert normalize_finish_reason("weird", False) == "other"


def test_usage_prefers_timings():
    timings = {"cache_n": 236, "prompt_n": 10, "predicted_n": 35}
    usage = {"prompt_tokens": 246, "completion_tokens": 35, "prompt_tokens_details": {"cached_tokens": 236}}
    result = to_usage(usage, timings)
    assert (result.input_tokens, result.cache_read_input_tokens, result.output_tokens) == (10, 236, 35)
    result = to_usage(usage, None)
    assert (result.input_tokens, result.cache_read_input_tokens, result.output_tokens) == (10, 236, 35)
    assert to_usage(None, None).input_tokens == 0
