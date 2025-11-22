"""
LangGraph Agent - Core state machine and orchestration

This module provides the LangGraph state machine implementation for
web automation with ReAct reasoning, multi-step planning, and full observability.

Main Components:
- AgentState: TypedDict defining shared state structure
- Graph: LangGraph state machine with nodes for each step
- Nodes: Individual processing units (parse, capture, reason, execute, validate)
- Prompts: ReAct pattern prompts for AI reasoning

Usage:
    from langgraph_agent import build_graph, create_initial_state
    
    # Create initial state
    state = create_initial_state(
        task="Navigate to linear.app",
        app="linear", 
        start_url="https://linear.app/login"
    )
    
    # Build and execute graph
    graph = build_graph()
    result = graph.invoke(state)
    
    # Check results
    print(f"Success: {result['success']}")
    print(f"Steps taken: {result['step_count']}")
"""

from .state import (
    AgentState,
    create_initial_state,
    get_current_goal,
    mark_goal_complete,
    append_to_scratchpad,
)

__all__ = [
    "AgentState",
    "create_initial_state", 
    "get_current_goal",
    "mark_goal_complete",
    "append_to_scratchpad",
]
