"""
Data models for LangGraph agent structured outputs
"""
from enum import Enum
from typing import List
from pydantic import BaseModel, Field


class ValidationResult(Enum):
    """Validation result enum"""
    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILURE = "failure"
    UNCERTAIN = "uncertain"


class SubGoalDecomposition(BaseModel):
    """Sub-goal decomposition from LLM"""
    sub_goals: List[str] = Field(description="List of sequential sub-goals")
    reasoning: str = Field(description="Reasoning for the decomposition")
    complexity: str = Field(default="medium", description="Task complexity: simple, medium, or complex")
    estimated_steps: int = Field(default=5, description="Estimated number of steps to complete")


class ActionDecision(BaseModel):
    """Action decision from LLM"""
    thought: str = Field(description="Reasoning about current state and what to do next")
    action: str = Field(description="Action type: click, type, scroll, navigate, or task_complete")
    target: str = Field(default="", description="Target element or input field")
    value: str = Field(default="", description="Value to type or enter")
    reasoning: str = Field(description="Reasoning for this action")
    validation_check: str = Field(default="", description="What to verify after this action")
    confidence: float = Field(default=0.8, description="Confidence in this action 0.0-1.0")


class ElementMatch(BaseModel):
    """Element match result from LLM"""
    element_id: int = Field(description="ID of the matched element")
    confidence: float = Field(description="Confidence score 0.0-1.0")
    reasoning: str = Field(description="Why this element matches")
