from application.providers.anthropic.anthropic_mapping import (
    echo_filter,
    from_anthropic_content,
    normalize_stop_reason,
    to_anthropic_messages,
    to_anthropic_tool,
)
from core.adapters.ai_types import (
    AIContextBlock,
    AIMessage,
    AINoticeBlock,
    AITextBlock,
    AIThinkingBlock,
    AIToolCallBlock,
    AIToolResultBlock,
    AIToolSpec,
)

SIGNED_THINKING = {"type": "thinking", "thinking": "plan", "signature": "sig-1"}
TOOL_USE = {"type": "tool_use", "id": "toolu_1", "name": "graphql_query", "input": {"query": "{ x }"}}


def test_own_assistant_turn_is_replayed_exactly():
    provider_content = [SIGNED_THINKING, {"type": "text", "text": "Looking"}, TOOL_USE]
    messages = [
        AIMessage(role="user", content=[AIContextBlock(text="ctx"), AITextBlock(text="list resources")]),
        AIMessage(
            role="assistant",
            content=[AIThinkingBlock(text="different summary"), AIToolCallBlock(id="toolu_1", name="graphql_query")],
            provider="anthropic",
            provider_content=provider_content,
        ),
        AIMessage(role="tool", content=[AIToolResultBlock(tool_call_id="toolu_1", content="{}", is_error=False)]),
        AIMessage(role="user", content=[AITextBlock(text="thanks")]),
    ]

    result = to_anthropic_messages(messages)

    assert result[0] == {
        "role": "user",
        "content": [{"type": "text", "text": "ctx"}, {"type": "text", "text": "list resources"}],
    }
    assert result[1] == {"role": "assistant", "content": provider_content}
    # tool results and the next user text merge into one user turn, results first
    assert result[2]["role"] == "user"
    assert result[2]["content"][0] == {
        "type": "tool_result",
        "tool_use_id": "toolu_1",
        "content": "{}",
        "is_error": False,
    }
    assert result[2]["content"][1] == {"type": "text", "text": "thanks"}
    assert len(result) == 3


def test_other_provider_turn_is_rebuilt_without_reasoning():
    message = AIMessage(
        role="assistant",
        content=[
            AIThinkingBlock(text="secret"),
            AITextBlock(text="hi"),
            AIToolCallBlock(id="c1", name="resource_tree", input={"resource_id": "r"}),
        ],
        provider="openai",
        provider_content=[{"anything": True}],
    )
    result = to_anthropic_messages([AIMessage(role="user", content=[AITextBlock(text="q")]), message])
    assert result[1]["content"] == [
        {"type": "text", "text": "hi"},
        {"type": "tool_use", "id": "c1", "name": "resource_tree", "input": {"resource_id": "r"}},
    ]


def test_empty_messages_are_skipped():
    messages = [
        AIMessage(role="user", content=[AITextBlock(text="q1")]),
        # a refusal is stored as a notice only and is not sent back
        AIMessage(role="assistant", content=[AINoticeBlock(text="declined")]),
        AIMessage(role="user", content=[AITextBlock(text="q2")]),
    ]
    result = to_anthropic_messages(messages)
    assert result == [{"role": "user", "content": [{"type": "text", "text": "q1"}, {"type": "text", "text": "q2"}]}]


def test_echo_filter_drops_declined_model_internals_before_fallback():
    blocks = [
        SIGNED_THINKING,
        {"type": "text", "text": "partial"},
        {"type": "tool_use", "id": "old", "name": "x", "input": {}},
        {"type": "server_tool_use", "id": "srv_unpaired", "name": "web_search", "input": {}},
        {"type": "fallback", "from": {"model": "a"}, "to": {"model": "b"}},
        {"type": "thinking", "thinking": "new", "signature": "sig-2"},
        TOOL_USE,
    ]
    assert echo_filter(blocks) == [
        {"type": "text", "text": "partial"},
        {"type": "fallback", "from": {"model": "a"}, "to": {"model": "b"}},
        {"type": "thinking", "thinking": "new", "signature": "sig-2"},
        TOOL_USE,
    ]


def test_echo_filter_without_fallback_is_identity():
    blocks = [SIGNED_THINKING, TOOL_USE]
    assert echo_filter(blocks) == blocks


def test_only_tool_calls_after_fallback_are_executable():
    blocks = [
        {"type": "tool_use", "id": "old", "name": "x", "input": {}},
        {"type": "fallback", "from": {"model": "claude-a"}, "to": {"model": "claude-b"}},
        SIGNED_THINKING,
        {"type": "text", "text": "done"},
        TOOL_USE,
    ]
    content = from_anthropic_content(blocks)
    calls = [block for block in content if isinstance(block, AIToolCallBlock)]
    assert [call.id for call in calls] == ["toolu_1"]
    assert calls[0].input == {"query": "{ x }"}
    assert any(isinstance(block, AINoticeBlock) and "claude-b" in block.text for block in content)
    assert any(isinstance(block, AIThinkingBlock) and block.text == "plan" for block in content)


def test_non_object_tool_input_is_flagged():
    content = from_anthropic_content([{"type": "tool_use", "id": "t", "name": "x", "input": "not json"}])
    call = content[0]
    assert isinstance(call, AIToolCallBlock)
    assert "__invalid_input__" in call.input


def test_normalize_stop_reason():
    assert normalize_stop_reason("tool_use") == "tool_use"
    assert normalize_stop_reason("stop_sequence") == "end_turn"
    assert normalize_stop_reason("model_context_window_exceeded") == "max_tokens"
    assert normalize_stop_reason("something_new") == "other"
    assert normalize_stop_reason(None) == "other"


def test_tool_definition_streams_input():
    spec = AIToolSpec(name="t", description="d", input_schema={"type": "object"})
    assert to_anthropic_tool(spec) == {
        "name": "t",
        "description": "d",
        "input_schema": {"type": "object"},
        "eager_input_streaming": True,
    }
