"""
LangSmith Observability Helper

Simple utilities for enhanced LangSmith tracing without over-engineering.
"""

from langsmith import Client
import os
from typing import Optional, List, Dict, Any


class LangSmithHelper:
    """Helper for LangSmith tracing and feedback."""
    
    def __init__(self):
        self.client = Client()
        self.project = os.getenv('LANGCHAIN_PROJECT', 'softlight-production')
        self.enabled = os.getenv('LANGCHAIN_TRACING_V2') == 'true'
    
    def log_success(self, run_id: str, steps: int, duration: float) -> None:
        """Log successful task completion."""
        if not self.enabled or not run_id:
            return
        
        try:
            self.client.create_feedback(
                run_id=run_id,
                key="success",
                score=1.0,
                comment=f"{steps} steps in {duration:.1f}s"
            )
        except Exception as e:
            print(f"⚠️  Failed to log success feedback: {e}")
    
    def log_failure(self, run_id: str, error: str) -> None:
        """Log task failure."""
        if not self.enabled or not run_id:
            return
        
        try:
            self.client.create_feedback(
                run_id=run_id,
                key="success",
                score=0.0,
                comment=f"Failed: {error}"
            )
        except Exception as e:
            print(f"⚠️  Failed to log failure feedback: {e}")
    
    def log_step_feedback(self, run_id: str, step_num: int, action_type: str, success: bool) -> None:
        """Log feedback for individual step."""
        if not self.enabled or not run_id:
            return
        
        try:
            self.client.create_feedback(
                run_id=run_id,
                key=f"step_{step_num}_{action_type}",
                score=1.0 if success else 0.0,
                comment=f"Step {step_num}: {action_type}"
            )
        except Exception as e:
            print(f"⚠️  Failed to log step feedback: {e}")
    
    def get_recent_runs(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent runs for analysis."""
        if not self.enabled:
            return []
        
        try:
            runs = self.client.list_runs(
                project_name=self.project,
                limit=limit
            )
            return list(runs)
        except Exception as e:
            print(f"⚠️  Failed to get recent runs: {e}")
            return []
    
    def get_project_url(self) -> str:
        """Get LangSmith project URL."""
        return f"https://smith.langchain.com/o/default/projects/p/{self.project}"
    
    def print_trace_info(self, task: str, run_id: Optional[str] = None) -> None:
        """Print helpful trace information."""
        if not self.enabled:
            print("\n⚠️  LangSmith tracing not enabled")
            return
        
        print(f"\n📊 LangSmith Trace:")
        print(f"   Project: {self.project}")
        print(f"   URL: {self.get_project_url()}")
        if run_id:
            print(f"   Run ID: {run_id}")
        print(f"   Filter by: '{task[:50]}'")
