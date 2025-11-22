"""
Dataset Recorder - Save execution data for review and training

This module handles recording task executions to local filesystem:
- Creates timestamped directories for each task
- Saves screenshots (PNG)
- Saves metadata (JSON) for each step
- Handles errors gracefully (doesn't crash agent)
- Compresses large screenshots

Directory Structure:
    dataset/
    ├── linear_create_project_20250112_143022/
    │   ├── metadata.json          # Task configuration
    │   ├── step_00.json           # First action metadata
    │   ├── step_00.png            # Screenshot before action
    │   ├── step_01.json           # Second action metadata
    │   ├── step_01.png            # Screenshot after action
    │   └── ...
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
import io
from PIL import Image


# Base directory for all datasets
DATASET_BASE_DIR = Path("dataset")


def start_recording(task: str, app: str) -> str | None:
    """
    Start recording a new task execution.
    
    Creates a timestamped directory for this task execution.
    
    Args:
        task: Task description
        app: Target application (linear, notion, etc.)
        
    Returns:
        Path to dataset directory as string, or None if failed
        
    Example:
        >>> path = start_recording("Create a project", "linear")
        >>> print(path)
        "dataset/linear_create_project_20250112_143022"
    """
    try:
        # Create safe task name (remove special chars)
        safe_task = task.lower().replace(" ", "_")[:50]
        safe_task = "".join(c for c in safe_task if c.isalnum() or c == "_")
        
        # Create timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Build directory name
        dir_name = f"{app}_{safe_task}_{timestamp}"
        dataset_path = DATASET_BASE_DIR / dir_name
        
        # Create directory
        dataset_path.mkdir(parents=True, exist_ok=True)
        
        print(f"\n📁 Recording dataset to: {dataset_path}")
        
        return str(dataset_path)
        
    except Exception as e:
        print(f"⚠️  Failed to start recording: {e}")
        return None


def record_step(
    dataset_path: str,
    step_num: int,
    action: dict[str, Any],
    screenshot: Optional[bytes],
    state: dict[str, Any]
) -> bool:
    """
    Record a single step execution.
    
    Saves:
    - step_{XX}.json with action metadata
    - step_{XX}.png with screenshot
    
    Args:
        dataset_path: Path to dataset directory
        step_num: Step number (0-indexed)
        action: Action dict with type, element_id, reasoning
        screenshot: Screenshot bytes (raw PNG)
        state: Current agent state for context
        
    Returns:
        True if successful, False if failed
    """
    if not dataset_path:
        return False
        
    try:
        path = Path(dataset_path)
        if not path.exists():
            print(f"⚠️  Dataset path doesn't exist: {dataset_path}")
            return False
        
        # Save step metadata
        step_file = path / f"step_{step_num:02d}.json"
        error_message = state.get("error")
        validation_passed = state.get("validation_passed")
        step_data = {
            "step": step_num,
            "timestamp": datetime.now().isoformat(),
            "action": action,
            "url": state.get("current_url", ""),
            "page_title": state.get("page_title", ""),
            "elements_count": len(state.get("interactive_elements", [])),
        }

        step_data["result"] = {
            "status": "success" if not error_message else "failure",
            "action_completed": error_message is None,
            "validation_passed": validation_passed,
            "errors": error_message if error_message else None
        }

        sub_goals = state.get("sub_goals", []) or []
        current_goal_idx = state.get("current_goal_index", 0)
        if sub_goals:
            safe_idx = min(max(current_goal_idx, 0), len(sub_goals) - 1)
            step_data["internal_state"] = {
                "current_sub_goal": sub_goals[safe_idx],
                "progress": f"{safe_idx + 1}/{len(sub_goals)}"
            }
        
        with open(step_file, "w") as f:
            json.dump(step_data, f, indent=2)
        
        # Save screenshot if available
        if screenshot:
            screenshot_file = path / f"step_{step_num:02d}.png"
            
            # Compress if needed
            screenshot_bytes = _compress_screenshot_if_needed(screenshot)
            
            with open(screenshot_file, "wb") as f:
                f.write(screenshot_bytes)
        
        return True
        
    except Exception as e:
        print(f"⚠️  Failed to record step {step_num}: {e}")
        return False


def record_metadata(
    dataset_path: str,
    task_config: dict[str, Any]
) -> bool:
    """
    Record task metadata at the start.
    
    Args:
        dataset_path: Path to dataset directory
        task_config: Task configuration with task, goal, app, etc.
        
    Returns:
        True if successful, False if failed
    """
    if not dataset_path:
        return False
        
    try:
        path = Path(dataset_path)
        metadata_file = path / "metadata.json"
        
        metadata = {
            "task": task_config.get("task", ""),
            "goal": task_config.get("goal", ""),
            "app": task_config.get("app", ""),
            "start_url": task_config.get("start_url", ""),
            "max_steps": task_config.get("max_steps", 15),
            "started_at": datetime.now().isoformat(),
            "status": "running",
        }
        
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)
        
        return True
        
    except Exception as e:
        print(f"⚠️  Failed to record metadata: {e}")
        return False


def finalize_recording(
    dataset_path: str,
    success: bool,
    stats: Optional[dict[str, Any]] = None
) -> bool:
    """
    Finalize recording by updating metadata with results.
    
    Args:
        dataset_path: Path to dataset directory
        success: Whether task completed successfully
        stats: Execution statistics (step_count, errors, etc.)
        
    Returns:
        True if successful, False if failed
    """
    if not dataset_path:
        return False
        
    try:
        path = Path(dataset_path)
        metadata_file = path / "metadata.json"
        
        # Read existing metadata
        if metadata_file.exists():
            with open(metadata_file, "r") as f:
                metadata = json.load(f)
        else:
            metadata = {}
        
        completed_at = datetime.now()
        completed_iso = completed_at.isoformat()

        stats = stats or {}
        
        # Update with final results
        metadata.update({
            "completed_at": completed_iso,
            "status": "success" if success else "failed",
            "success": success,
            "step_count": stats.get("step_count", metadata.get("step_count", 0)),
            "error": stats.get("error", metadata.get("error")),
            "validation_message": stats.get("validation_message", metadata.get("validation_message", "")),
            "goal": stats.get("goal", metadata.get("goal", "")),
            "task": stats.get("task", metadata.get("task", "")),
            "current_url": stats.get("current_url", metadata.get("current_url", "")),
            "page_text": stats.get("page_text", metadata.get("page_text", "")),
            "sub_goals": stats.get("sub_goals", metadata.get("sub_goals", [])),
        })

        # Derive task result + verification summary
        started_at = metadata.get("started_at")
        duration_seconds = None
        if started_at:
            try:
                start_dt = datetime.fromisoformat(started_at)
                duration_seconds = (completed_at - start_dt).total_seconds()
            except ValueError:
                duration_seconds = None

        project_name = (
            stats.get("project_name")
            or _extract_project_name(stats.get("goal"))
            or _extract_project_name(stats.get("task"))
        )
        expected_slug = _slugify(project_name) if project_name else ""
        verification = {
            "project_created": check_project_exists(project_name, stats.get("page_text")) if project_name else False,
            "final_url": stats.get("current_url", ""),
            "expected_in_url": expected_slug
        }

        metadata["task_result"] = {
            "status": "success" if success else "failed",
            "completed_at": completed_iso,
            "duration_seconds": duration_seconds,
            "verification": verification
        }
        
        # Include flattened steps for RAG selector / analytics
        steps = _load_step_history(path)
        if steps:
            metadata["steps"] = steps
            metadata["step_count"] = len(steps)
        
        # Save updated metadata
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)
        
        print(f"\n📊 Recording finalized: {dataset_path}")
        print(f"   Status: {'✅ Success' if success else '❌ Failed'}")
        print(f"   Steps: {stats.get('step_count', 0)}")
        
        return True
        
    except Exception as e:
        print(f"⚠️  Failed to finalize recording: {e}")
        return False


def check_project_exists(project_name: Optional[str], page_text: Optional[str] = None) -> bool:
    """Lightweight verification that the project name appears on the page."""
    if not project_name or not page_text:
        return False
    return project_name.lower().strip() in page_text.lower()


def _extract_project_name(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    patterns = [
        r"project\s+(?:named|called)\s+\"?([^\",.;\n]+?)\"?(?=(?:\s+(?:and|with|to|that|which)\b)|[\.,;]|$)",
        r"\"([^\"]+)\"\s+project",
    ]
    normalized = text.replace("\n", " ")
    for pattern in patterns:
        match = re.search(pattern, normalized, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip(" '\"")
    return None


def _slugify(value: Optional[str]) -> str:
    if not value:
        return ""
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower())
    return slug.strip("-")


def _load_step_history(dataset_dir: Path) -> list[dict[str, Any]]:
    """
    Aggregate recorded step files into a single list for metadata/RAG consumers.
    """
    steps: list[dict[str, Any]] = []
    
    try:
        for step_file in sorted(dataset_dir.glob("step_*.json")):
            try:
                with open(step_file, "r") as f:
                    step_data = json.load(f)
                    steps.append({
                        "step": step_data.get("step"),
                        "action": step_data.get("action"),
                        "url": step_data.get("url"),
                        "page_title": step_data.get("page_title"),
                        "timestamp": step_data.get("timestamp"),
                        "result": step_data.get("result"),
                    })
            except Exception as e:
                print(f"⚠️  Could not load {step_file.name}: {e}")
    except Exception as e:
        print(f"⚠️  Failed to aggregate steps: {e}")
    
    return steps


def _compress_screenshot_if_needed(screenshot: bytes, max_size_mb: float = 1.0) -> bytes:
    """
    Compress screenshot if it exceeds max_size_mb.
    
    Args:
        screenshot: Raw PNG bytes
        max_size_mb: Maximum size in MB before compression
        
    Returns:
        Compressed or original screenshot bytes
    """
    try:
        size_mb = len(screenshot) / (1024 * 1024)
        
        # If under limit, return as-is
        if size_mb <= max_size_mb:
            return screenshot
        
        # Compress using PIL
        img = Image.open(io.BytesIO(screenshot))
        
        # Convert to RGB if needed (PNG might be RGBA)
        if img.mode == "RGBA":
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        
        # Save with compression
        output = io.BytesIO()
        img.save(output, format="PNG", optimize=True, quality=85)
        compressed = output.getvalue()
        
        compressed_mb = len(compressed) / (1024 * 1024)
        print(f"   📦 Compressed screenshot: {size_mb:.2f}MB → {compressed_mb:.2f}MB")
        
        return compressed
        
    except Exception as e:
        print(f"⚠️  Screenshot compression failed: {e}")
        return screenshot  # Return original on error


def get_recording_stats(dataset_path: str) -> dict[str, Any]:
    """
    Get statistics about a recording.
    
    Args:
        dataset_path: Path to dataset directory
        
    Returns:
        Dict with stats: step_count, total_size_mb, etc.
    """
    try:
        path = Path(dataset_path)
        if not path.exists():
            return {}
        
        # Count steps
        step_files = list(path.glob("step_*.json"))
        step_count = len(step_files)
        
        # Calculate total size
        total_bytes = sum(f.stat().st_size for f in path.glob("*") if f.is_file())
        total_mb = total_bytes / (1024 * 1024)
        
        return {
            "step_count": step_count,
            "total_size_mb": round(total_mb, 2),
            "path": str(path),
        }
        
    except Exception as e:
        print(f"⚠️  Failed to get recording stats: {e}")
        return {}


# Convenience function for nodes
def record_action_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    LangGraph node that records the current action.
    
    This node:
    1. Reads dataset_path from state
    2. Records current action and screenshot
    3. Increments step counter
    4. Returns updated state
    
    Args:
        state: Current AgentState
        
    Returns:
        Dict with updated step_counter
    """
    try:
        dataset_path = state.get("dataset_path")
        if not dataset_path:
            # Recording not started, skip silently
            return {}
        
        step_num = state.get("step_count", 0)
        action = state.get("next_action", {})
        screenshot = state.get("screenshot")
        
        # Record this step
        success = record_step(
            dataset_path=dataset_path,
            step_num=step_num,
            action=action,
            screenshot=screenshot,
            state=state
        )
        
        if success:
            print(f"   💾 Recorded step {step_num}")
        
        # Return empty dict (state already has step_count)
        return {}
        
    except Exception as e:
        print(f"⚠️  Record node error: {e}")
        return {}  # Don't crash agent on recording failure
