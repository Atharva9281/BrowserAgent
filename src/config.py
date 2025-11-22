"""Centralized configuration for SoftLight agent

Single source of truth for all configurations.
All timeouts, thresholds, and settings are defined here.
"""

from typing import Dict, List
from dataclasses import dataclass


# API Configuration
GEMINI_MODEL = "gemini-2.0-flash-exp"
EMBEDDING_MODEL = "models/text-embedding-004"


@dataclass
class BrowserConfig:
    """Browser behavior settings"""
    # Timeouts (milliseconds)
    default_timeout: int = 30000
    navigation_timeout: int = 60000
    action_timeout: int = 10000
    
    # Wait times (seconds)
    post_action_wait: float = 0.5
    post_click_wait: float = 1.0
    post_type_wait: float = 1.2
    page_load_wait: float = 2.0
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 1.0
    
    # Element detection
    max_elements: int = 100
    element_timeout: int = 5000
    
    # Default resolution
    default_width: int = 1512
    default_height: int = 982


@dataclass
class AgentConfig:
    """Agent behavior settings"""
    # Step limits
    default_max_steps: int = 15
    extended_max_steps: int = 25
    max_sub_goals: int = 10
    
    # Confidence thresholds
    min_confidence: float = 0.5
    medium_confidence: float = 0.7
    high_confidence: float = 0.8
    very_high_confidence: float = 0.95
    
    # Loop detection
    exact_repeat_threshold: int = 3
    no_progress_threshold: int = 3
    cycle_detection_enabled: bool = True
    loop_history_size: int = 10
    
    # Recovery
    max_recovery_attempts: int = 3
    
    # LLM settings
    decision_temperature: float = 0.0
    creative_temperature: float = 0.3
    loop_breaking_temperature: float = 0.5


@dataclass
class RAGConfig:
    """RAG system settings"""
    # Directories
    dataset_dir: str = "dataset"
    chroma_dir: str = "rag_data/chroma"
    pattern_cache_file: str = "rag_data/pattern_cache.json"
    
    # Pattern deduplication
    min_pattern_count: int = 0
    max_pattern_count: int = 3
    reinforce_until: int = 5
    pattern_similarity_threshold: float = 0.7
    
    # Query settings
    top_k: int = 3
    chunk_size: int = 1500
    chunk_overlap: int = 200
    
    # Task filtering
    min_steps_to_add: int = 2
    max_steps_to_record: int = 50


@dataclass
class AppConfig:
    """Configuration for a supported app"""
    name: str
    display_name: str
    start_url: str
    auth_file: str


APPS: Dict[str, AppConfig] = {
    "linear": AppConfig(
        name="linear",
        display_name="Linear",
        start_url="https://linear.app/login",
        auth_file="auth/linear_session.json"
    ),
    "notion": AppConfig(
        name="notion",
        display_name="Notion",
        start_url="https://notion.so",
        auth_file="auth/notion_session.json"
    ),
}


# Initialize global config instances
browser_config = BrowserConfig()
agent_config = AgentConfig()
rag_config = RAGConfig()

def get_app_config(app_name: str) -> AppConfig:
    """Get config for app, raise if unsupported"""
    if app_name not in APPS:
        raise ValueError(
            f"Unsupported app: {app_name}. "
            f"Supported apps: {', '.join(APPS.keys())}"
        )
    return APPS[app_name]

def get_supported_apps() -> List[str]:
    """Get list of supported app names"""
    return list(APPS.keys())

def get_start_url(app_name: str) -> str:
    """Get start URL for app"""
    return get_app_config(app_name).start_url

def get_auth_file(app_name: str) -> str:
    """Get auth file path for app"""
    return get_app_config(app_name).auth_file

def get_session_file(app: str) -> str:
    """Legacy method for compatibility"""
    return get_auth_file(app)
