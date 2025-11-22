"""
SoftLight V2 - Production-grade AI Web Automation Agent

Built with LangGraph for improved reliability, observability, and error recovery.

Key Features:
- LangGraph state machine for structured execution
- ReAct reasoning pattern for better decision making
- Multi-step goal decomposition and tracking
- Full LangSmith observability
- Error recovery and retry mechanisms
- Accessibility tree integration for robust element detection

Architecture:
    User Task → Parse & Plan → Execute Loop → Validate → Result
                     ↓              ↓
               Sub-goals    Capture → Reason → Act
                              ↑_________________|

Usage:
    from src.langgraph_agent import build_graph, create_initial_state
    
    state = create_initial_state(
        task="Create a project called Test",
        app="linear",
        start_url="https://linear.app/login"
    )
    
    graph = build_graph()
    result = graph.invoke(state)
"""

__version__ = "2.0.0-alpha"
__author__ = "SoftLight Team"
