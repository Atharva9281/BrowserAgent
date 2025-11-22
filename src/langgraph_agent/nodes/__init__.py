"""
LangGraph Agent Nodes - Individual processing units

Each node is an async function that:
- Takes AgentState as input
- Returns dict with state updates
- Handles errors gracefully
- Logs progress for observability

Available Nodes:
- browser_setup_node: Launch browser and authenticate
- extract_page_state_node: Capture current page state
- browser_teardown_node: Clean up browser resources
"""

from .browser_nodes import (
    browser_setup_node,
    extract_page_state_node,
    browser_teardown_node,
    get_browser_controller,
    is_browser_ready,
)

__all__ = [
    "browser_setup_node",
    "extract_page_state_node",
    "browser_teardown_node",
    "get_browser_controller",
    "is_browser_ready",
]
