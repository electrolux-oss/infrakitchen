from application.providers.anthropic.anthropic_mapping import (
    from_anthropic_content,
    to_anthropic_messages,
)
from core.adapters.ai_types import (
    AIContextBlock,
    AIMessage,
    AITextBlock,
    AIThinkingBlock,
    AIToolCallBlock,
    AIToolResultBlock,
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


def test_non_object_tool_input_is_wrapped_on_replay():
    """The API only takes an object as `input`; a stored invalid one would fail every later request."""
    blocks = [{"type": "tool_use", "id": "t", "name": "x", "input": '{"a": '}]
    message = AIMessage(
        role="assistant", content=from_anthropic_content(blocks), provider="anthropic", provider_content=blocks
    )

    replayed = to_anthropic_messages([AIMessage(role="user", content=[AITextBlock(text="hi")]), message])

    assert replayed[1]["content"][0]["input"] == {"INVALID_JSON": '{"a": '}
    # the stored blocks are left as they were
    assert blocks[0]["input"] == '{"a": '
