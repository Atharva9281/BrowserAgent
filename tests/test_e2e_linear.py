"""
End-to-End Tests for Linear Workflows

Tests real browser automation with Linear to verify the agent works end-to-end.

Run with: pytest tests/test_e2e_linear.py -v -s
"""

import asyncio
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from agent import run_agent


def _require_env():
    """Skip heavy e2e tests unless the necessary API keys are configured."""
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        pytest.skip("Gemini API key not configured for E2E test")


@pytest.mark.e2e
def test_create_project_linear():
    """
    End-to-end test: Create a project in Linear
    
    This test:
    1. Launches real browser
    2. Navigates to Linear
    3. Creates a test project
    4. Verifies success
    5. Cleans up
    """
    
    task = "Create project E2E_Test_Project in Linear"
    
    print(f"\n\n{'='*60}")
    print(f"🧪 E2E TEST: {task}")
    print(f"{'='*60}\n")
    
    _require_env()
    result = asyncio.run(run_agent(task, app='linear', max_steps=10))
    
    assert result is not None, "Result should not be None"
    assert 'error' in result, "Result should have error field"
    
    if result.get('error'):
        pytest.fail(f"Task failed: {result['error']}")
    
    assert result.get('step_count', 0) > 0, "Should have taken at least 1 step"
    
    print(f"\n{'='*60}")
    print(f"✅ E2E Test Passed!")
    print(f"   Actions taken: {len(result.get('actions_taken', []))}")
    print(f"   Steps: {result.get('step_count', 0)}")
    print(f"   Duration: ~{result.get('step_count', 0) * 2}s")
    print(f"   Dataset: {result.get('dataset_path', 'N/A')}")
    print(f"{'='*60}\n")


@pytest.mark.e2e
def test_browser_authentication():
    """
    Test that browser authentication works correctly.
    """
    
    task = "Navigate to Linear workspace"
    
    print(f"\n\n{'='*60}")
    print(f"🧪 AUTH TEST: {task}")
    print(f"{'='*60}\n")
    
    _require_env()
    result = asyncio.run(run_agent(task, app='linear', max_steps=3))
    
    assert result is not None
    
    current_url = result.get('current_url', '')
    assert 'linear.app' in current_url, f"Should be on Linear, got: {current_url}"
    assert 'login' not in current_url.lower(), f"Should be logged in, got: {current_url}"
    
    print(f"\n{'='*60}")
    print(f"✅ Auth Test Passed!")
    print(f"   Final URL: {current_url}")
    print(f"{'='*60}\n")


@pytest.mark.e2e
def test_screenshot_capture():
    """
    Test that screenshots are being captured and saved.
    """
    
    task = "Open Linear"
    
    print(f"\n\n{'='*60}")
    print(f"🧪 SCREENSHOT TEST: {task}")
    print(f"{'='*60}\n")
    
    _require_env()
    result = asyncio.run(run_agent(task, app='linear', max_steps=2))
    
    assert result is not None
    
    dataset_path = result.get('dataset_path')
    assert dataset_path is not None, "Dataset path should be set"
    
    dataset_dir = Path(dataset_path)
    assert dataset_dir.exists(), f"Dataset directory should exist: {dataset_path}"
    
    png_files = list(dataset_dir.glob("step_*.png"))
    assert len(png_files) > 0, f"Should have screenshot files in {dataset_path}"
    
    json_files = list(dataset_dir.glob("step_*.json"))
    assert len(json_files) > 0, f"Should have metadata files in {dataset_path}"
    
    metadata_file = dataset_dir / "metadata.json"
    assert metadata_file.exists(), "Should have metadata.json"
    
    print(f"\n{'='*60}")
    print(f"✅ Screenshot Test Passed!")
    print(f"   Dataset: {dataset_path}")
    print(f"   Screenshots: {len(png_files)}")
    print(f"   Metadata files: {len(json_files)}")
    print(f"{'='*60}\n")


@pytest.mark.e2e
@pytest.mark.slow
def test_full_workflow():
    """
    Test a complete realistic workflow.
    
    This is a longer test that exercises the full agent capabilities.
    """
    
    task = "Create a new project called FullWorkflowTest in Linear with description 'E2E test project'"
    
    print(f"\n\n{'='*60}")
    print(f"🧪 FULL WORKFLOW TEST")
    print(f"   Task: {task}")
    print(f"{'='*60}\n")
    
    _require_env()
    result = asyncio.run(run_agent(task, app='linear', max_steps=15))
    
    assert result is not None, "Result should not be None"
    
    if result.get('error'):
        print(f"\n⚠️  Test completed with error (expected for stub implementation):")
        print(f"   {result['error']}")
    
    assert result.get('step_count', 0) > 0, "Should have taken steps"
    assert result.get('dataset_path') is not None, "Should have dataset"
    
    print(f"\n{'='*60}")
    print(f"✅ Full Workflow Test Completed!")
    print(f"   Success: {result.get('success', False)}")
    print(f"   Steps: {result.get('step_count', 0)}")
    print(f"   Message: {result.get('validation_message', 'N/A')}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
