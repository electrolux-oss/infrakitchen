import strawberry

from application.ai_assist.prompts import DEFAULT_INSTRUCTIONS
from application.general_settings.model import AiAssistSettingsDTO


@strawberry.type
class AiAssistSettingsType:
    """How AI assist responses run, and the instructions the model gets."""

    # the instructions in use: the admin's, or the built-in ones
    instructions: str
    instructions_customized: bool
    default_instructions: str
    max_tool_iterations: int
    turn_timeout_seconds: int
    tool_timeout_seconds: int
    max_tool_result_chars: int
    max_tokens: int
    max_parallel_tool_calls: int
    max_active_turns_per_user: int
    max_input_chars: int
    turn_lease_seconds: int
    heartbeat_seconds: int
    stream_flush_ms: int
    max_json_retries: int

    @classmethod
    def from_settings(cls, settings: AiAssistSettingsDTO) -> "AiAssistSettingsType":
        values = settings.model_dump(exclude={"instructions"})
        return cls(
            instructions=settings.instructions or DEFAULT_INSTRUCTIONS,
            instructions_customized=settings.instructions is not None,
            default_instructions=DEFAULT_INSTRUCTIONS,
            **values,
        )


@strawberry.input
class AiAssistSettingsInput:
    """Every setting; instructions null (or the built-in text) uses the built-in instructions."""

    instructions: str | None = None
    max_tool_iterations: int
    turn_timeout_seconds: int
    tool_timeout_seconds: int
    max_tool_result_chars: int
    max_tokens: int
    max_parallel_tool_calls: int
    max_active_turns_per_user: int
    max_input_chars: int
    turn_lease_seconds: int
    heartbeat_seconds: int
    stream_flush_ms: int
    max_json_retries: int
