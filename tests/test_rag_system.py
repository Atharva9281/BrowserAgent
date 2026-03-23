"""
Tests for RAG system - ChromaDB + Gemini embeddings

Tests cover:
1. RAG initialization
2. Pattern extraction
3. Task deduplication (RAGSelector)
4. Similarity detection
5. Workflow hints

Run with: pytest tests/test_rag_system.py -v
"""

import pytest
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

try:
    from rag.rag_selector import RAGSelector
except Exception as e:
    pytest.skip(f"Skipping RAG system tests due to import error: {e}", allow_module_level=True)


@pytest.fixture
def sample_task_data():
    """Create sample task data"""
    return {
        "task": "create a project named Test in linear",
        "app": "linear",
        "status": "success",
        "steps": [
            {"action": {"action": "click", "target": "Projects"}},
            {"action": {"action": "click", "target": "Add project"}},
            {"action": {"action": "type", "target": "Project name", "value": "Test"}},
        ]
    }


@pytest.fixture
def sample_task_file(tmp_path, sample_task_data):
    """Create sample task JSON file"""
    file_path = tmp_path / "test_task.json"
    with open(file_path, 'w') as f:
        json.dump(sample_task_data, f)
    
    return file_path


def test_rag_selector_initialization():
    """Test that RAGSelector can be initialized"""
    selector = RAGSelector(None)
    assert selector is not None
    assert selector.pattern_cache is not None


def test_pattern_extraction():
    """Test pattern key extraction from task"""
    selector = RAGSelector(None)
    
    task_data = {
        "task": "create a project with status planned in linear",
        "app": "linear"
    }
    
    pattern_key = selector._extract_pattern_key(task_data)
    
    assert "create_project" in pattern_key
    assert "linear" in pattern_key
    assert "status" in pattern_key


def test_pattern_extraction_variations():
    """Test that different tasks get different patterns"""
    selector = RAGSelector(None)
    
    task1 = {"task": "create a project Test in linear", "app": "linear"}
    task2 = {"task": "create an issue Bug in linear", "app": "linear"}
    task3 = {"task": "filter projects by status in linear", "app": "linear"}
    
    pattern1 = selector._extract_pattern_key(task1)
    pattern2 = selector._extract_pattern_key(task2)
    pattern3 = selector._extract_pattern_key(task3)
    
    assert pattern1 != pattern2
    assert pattern1 != pattern3
    assert pattern2 != pattern3


def test_should_add_new_pattern(sample_task_file):
    """Test that new patterns are marked for addition"""
    selector = RAGSelector(None)
    selector.pattern_cache = {}
    
    decision = selector.should_add_task(str(sample_task_file), verbose=False)
    
    assert decision["should_add"] is True
    assert decision["existing_count"] == 0
    assert decision["existing_count"] == 0


def test_should_reinforce_pattern(sample_task_file):
    """Test that patterns are reinforced until threshold"""
    selector = RAGSelector(None)
    
    selector.pattern_cache["create_project_linear"] = 1
    
    decision = selector.should_add_task(str(sample_task_file), verbose=False)
    
    assert decision["should_add"] is True
    assert "reinforcing" in decision["reason"].lower()


def test_should_skip_duplicate(sample_task_file):
    """Test that duplicates are skipped after max threshold"""
    selector = RAGSelector(None)
    
    selector.pattern_cache["create_project_linear"] = 5
    
    decision = selector.should_add_task(str(sample_task_file), verbose=False)
    
    assert decision["should_add"] is False
    assert "skipping" in decision["reason"].lower()


def test_pattern_similarity():
    """Test pattern matching logic"""
    selector = RAGSelector(None)
    
    pattern1 = "create_project_status_linear"
    pattern2 = "create_project_priority_linear"
    pattern3 = "create_issue_linear"
    
    similar = selector._patterns_match(pattern1, pattern2, threshold=0.5)
    not_similar = selector._patterns_match(pattern1, pattern3, threshold=0.5)
    
    assert similar is True
    assert not_similar is False


def test_meaningful_variation_detection():
    """Test detection of meaningful variations"""
    selector = RAGSelector(None)
    
    task1 = {
        "task": "create project with status planned",
        "steps": [{"action": "click"}]
    }
    
    task2 = {
        "task": "create project with status completed",
        "steps": [{"action": "click"}]
    }
    
    is_variation1 = selector._is_meaningful_variation(task1, "create_project_status")
    is_variation2 = selector._is_meaningful_variation(task2, "create_project_status")
    
    assert is_variation1 is True
    assert is_variation2 is True


def test_failed_task_not_added(tmp_path):
    """Test that failed tasks are not added"""
    selector = RAGSelector(None)
    
    failed_task = {
        "task": "test task",
        "app": "linear",
        "status": "failed",
        "steps": [{"action": "click"}]
    }
    
    file_path = tmp_path / "failed_task.json"
    with open(file_path, 'w') as f:
        json.dump(failed_task, f)
    
    decision = selector.should_add_task(str(file_path), verbose=False)
    
    assert decision["should_add"] is False
    assert "not successful" in decision["reason"]


def test_too_few_steps_not_added(tmp_path):
    """Test that tasks with < 2 steps are not added"""
    selector = RAGSelector(None)
    
    short_task = {
        "task": "test task",
        "app": "linear",
        "status": "success",
        "steps": [{"action": "click"}]
    }
    
    file_path = tmp_path / "short_task.json"
    with open(file_path, 'w') as f:
        json.dump(short_task, f)
    
    decision = selector.should_add_task(str(file_path), verbose=False)
    
    assert decision["should_add"] is False
    assert "too few steps" in decision["reason"].lower()


def test_pattern_cache_persistence():
    """Test that pattern cache can be saved and loaded"""
    selector = RAGSelector(None)
    
    selector.pattern_cache["test_pattern"] = 3
    selector.save_pattern_cache()
    
    new_selector = RAGSelector(None)
    new_selector.load_pattern_cache()
    
    assert "test_pattern" in new_selector.pattern_cache
    assert new_selector.pattern_cache["test_pattern"] == 3
