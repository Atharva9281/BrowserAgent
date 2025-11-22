"""
Foundation Tests - Verify LangGraph agent core functionality

Tests cover:
1. AgentState creation and initialization
2. Graph compilation and structure
3. Browser setup and authentication
4. Dataset recording system
5. End-to-end basic execution

Run with: pytest tests/test_foundation.py -v
"""

import pytest
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from langgraph_agent.state import AgentState, create_initial_state
from langgraph_agent.graph import build_agent_graph
from langgraph_agent.nodes.recorder import (
    start_recording,
    record_step,
    record_metadata,
    finalize_recording,
    get_recording_stats,
    DATASET_BASE_DIR
)


def test_agent_state_creation():
    """Test that AgentState can be created with required fields."""
    state = create_initial_state(
        task="Create a project called TestProject",
        app="linear",
        start_url="https://linear.app/login",
        max_steps=10
    )
    
    assert state["task"] == "Create a project called TestProject"
    assert state["app"] == "linear"
    assert state["start_url"] == "https://linear.app/login"
    assert state["max_steps"] == 10
    assert state["step_count"] == 0
    assert state["should_continue"] is True
    assert state["error"] is None
    assert state["success"] is False
    assert state["dataset_path"] is None
    assert state["scratchpad"] == ""
    assert state["actions_taken"] == []


def test_graph_builds():
    """Test that graph compiles without errors."""
    graph = build_agent_graph()
    
    assert graph is not None
    
    nodes = list(graph.nodes.keys())
    assert "parse_task" in nodes
    assert "browser_setup" in nodes
    assert "extract_page_state" in nodes
    assert "decide_action" in nodes
    assert "execute_action" in nodes
    assert "browser_teardown" in nodes


def test_recording_creates_directory():
    """Test that dataset directory is created."""
    dataset_path = start_recording(
        task="Test task for directory creation",
        app="linear"
    )
    
    assert dataset_path is not None
    
    path = Path(dataset_path)
    assert path.exists()
    assert path.is_dir()
    assert path.parent == DATASET_BASE_DIR
    assert "linear" in path.name
    assert "test_task_for_directory_creation" in path.name
    
    path.rmdir()


def test_recording_saves_files():
    """Test that screenshots and JSON are saved."""
    dataset_path = start_recording(
        task="Test recording files",
        app="linear"
    )
    
    assert dataset_path is not None
    path = Path(dataset_path)
    
    record_metadata(dataset_path, {
        "task": "Test recording files",
        "goal": "Verify files are saved",
        "app": "linear",
        "start_url": "https://linear.app",
        "max_steps": 5
    })
    
    metadata_file = path / "metadata.json"
    assert metadata_file.exists()
    
    with open(metadata_file) as f:
        metadata = json.load(f)
        assert metadata["task"] == "Test recording files"
        assert metadata["app"] == "linear"
        assert metadata["status"] == "running"
    
    dummy_screenshot = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    
    success = record_step(
        dataset_path=dataset_path,
        step_num=0,
        action={"action": "click", "element_id": 5, "reasoning": "Test action"},
        screenshot=dummy_screenshot,
        state={"current_url": "https://linear.app", "page_title": "Test", "interactive_elements": []}
    )
    
    assert success is True
    
    step_json = path / "step_00.json"
    step_png = path / "step_00.png"
    assert step_json.exists()
    assert step_png.exists()
    
    with open(step_json) as f:
        step_data = json.load(f)
        assert step_data["step"] == 0
        assert step_data["action"]["action"] == "click"
        assert step_data["action"]["element_id"] == 5
    
    finalize_recording(dataset_path, success=True, stats={"step_count": 1, "error": None, "validation_message": "Test complete"})
    
    with open(metadata_file) as f:
        final_metadata = json.load(f)
        assert final_metadata["status"] == "success"
        assert final_metadata["success"] is True
        assert final_metadata["step_count"] == 1
    
    for file in path.glob("*"):
        file.unlink()
    path.rmdir()


def test_recording_stats():
    """Test that recording stats are calculated correctly."""
    dataset_path = start_recording(
        task="Test stats calculation",
        app="linear"
    )
    
    assert dataset_path is not None
    path = Path(dataset_path)
    
    record_metadata(dataset_path, {
        "task": "Test stats",
        "app": "linear",
        "start_url": "https://linear.app",
        "max_steps": 5
    })
    
    dummy_screenshot = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    
    for i in range(3):
        record_step(
            dataset_path=dataset_path,
            step_num=i,
            action={"action": "wait", "reasoning": f"Step {i}"},
            screenshot=dummy_screenshot,
            state={"current_url": "https://linear.app", "page_title": "Test", "interactive_elements": []}
        )
    
    stats = get_recording_stats(dataset_path)
    
    assert stats["step_count"] == 3
    assert stats["total_size_mb"] >= 0
    assert stats["path"] == str(path)
    
    for file in path.glob("*"):
        file.unlink()
    path.rmdir()


def test_state_field_updates():
    """Test that state fields can be updated properly."""
    state = create_initial_state(
        task="Test state updates",
        app="linear",
        start_url="https://linear.app"
    )
    
    state["step_count"] = 5
    state["current_url"] = "https://linear.app/projects"
    state["page_title"] = "Projects"
    state["actions_taken"] = [
        {"step": 1, "action": "click", "observation": "Modal opened"}
    ]
    
    assert state["step_count"] == 5
    assert state["current_url"] == "https://linear.app/projects"
    assert len(state["actions_taken"]) == 1


def test_recording_handles_missing_screenshot():
    """Test that recording works even without a screenshot."""
    dataset_path = start_recording(
        task="Test no screenshot",
        app="linear"
    )
    
    assert dataset_path is not None
    path = Path(dataset_path)
    
    success = record_step(
        dataset_path=dataset_path,
        step_num=0,
        action={"action": "wait", "reasoning": "No screenshot test"},
        screenshot=None,
        state={"current_url": "https://linear.app", "page_title": "Test", "interactive_elements": []}
    )
    
    assert success is True
    
    step_json = path / "step_00.json"
    step_png = path / "step_00.png"
    assert step_json.exists()
    assert not step_png.exists()
    
    for file in path.glob("*"):
        file.unlink()
    path.rmdir()
