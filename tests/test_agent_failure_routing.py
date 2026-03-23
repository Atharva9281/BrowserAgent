import pytest

from src.langgraph_agent.graph import execute_action_node
from src.langgraph_agent.nodes.validator_node import validate_action_node


@pytest.mark.asyncio
async def test_execute_action_sets_error_on_failure():
    state = {
        "task": "test task",
        "goal": "test goal",
        "app": "linear",
        "sub_goals": ["step one"],
        "current_goal_index": 0,
        "next_action": {"action": "unknown"},
        "scratchpad": "",
        "actions_taken": [],
        "interactive_elements": [],
        "page_text": "",
        "modal_open": False,
        "forms_visible": False,
        "forms_count": 0,
        "dropdown_open": False,
        "dropdown_options": [],
    }
    
    result = await execute_action_node(state)  # type: ignore[arg-type]
    
    assert result["error"], "Execution failures should surface an error"
    assert result["should_continue"] is False, "Failures should halt the loop for recovery"


@pytest.mark.asyncio
async def test_validation_failure_sets_error_when_browser_missing():
    state = {
        "task": "test task",
        "goal": "test goal",
        "app": "linear",
        "actions_taken": [{"action": "click"}],
        "before_action_state": {},
        "current_url": "",
        "page_title": "",
        "interactive_elements": [],
        "page_text": "",
        "modal_open": False,
        "forms_visible": False,
        "forms_count": 0,
        "dropdown_open": False,
        "dropdown_options": [],
    }
    
    result = await validate_action_node(state)  # type: ignore[arg-type]
    
    assert result["validation_passed"] is False
    assert result["error"], "Validation failures should surface an error"
    assert result["should_continue"] is False
