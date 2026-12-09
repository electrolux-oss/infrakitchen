from application.ai_assist.prompts import DEFAULT_INSTRUCTIONS, system_prompt
from mcp_server.instructions import TOOL_INSTRUCTIONS


def test_the_built_in_instructions_limit_the_assistant_to_infrakitchen():
    prompt = system_prompt(None)

    assert prompt.startswith(DEFAULT_INSTRUCTIONS)
    assert "\nScope\n- You help only with InfraKitchen and the infrastructure and services it manages" in prompt
    assert prompt.endswith(TOOL_INSTRUCTIONS)


def test_admin_instructions_replace_the_built_in_ones_and_keep_the_tool_part():
    prompt = system_prompt("Only answer questions about storages.")

    assert prompt.startswith("Only answer questions about storages.\n\nAbout InfraKitchen and its tools:\n")
    assert "Scope" not in prompt
    assert prompt.endswith(TOOL_INSTRUCTIONS)
